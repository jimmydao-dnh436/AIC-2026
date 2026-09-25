import os
import json
import argparse
import uuid
import numpy as np
from dotenv import load_dotenv
from pymongo import MongoClient
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct, OptimizersConfigDiff

load_dotenv()

DATA_SEARCH_DIRS = [
    r"D:\DNH\LAB MLIoT\AIC-2026",
    r"D:\DNH\AIC-2026",
    os.path.join(os.getcwd(), "data"),
]

DATA_DIR = r"D:\DNH\LAB MLIoT\AIC-2026"
for d in DATA_SEARCH_DIRS:
    if os.path.exists(d):
        DATA_DIR = d
        break

BEIT3_DIR = os.path.join(DATA_DIR, "embedding-26")
CLIP_DIR = os.path.join(DATA_DIR, "embeddings", "pe_core") if os.path.exists(os.path.join(DATA_DIR, "embeddings", "pe_core")) else os.path.join(DATA_DIR, "pe_core")
META_DIR = os.path.join(DATA_DIR, "metadata")
OCR_DIR = os.path.join(DATA_DIR, "ocr", "metadata") if os.path.exists(os.path.join(DATA_DIR, "ocr", "metadata")) else os.path.join(DATA_DIR, "metadata_ocr")
ASR_DIR = os.path.join(DATA_DIR, "metadata_asr_clean")
JINA_DIR = os.path.join(DATA_DIR, "jina") if os.path.exists(os.path.join(DATA_DIR, "jina")) else DATA_DIR

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY") or None
MONGO_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("MONGODB_DB", "aic-2026")
QDRANT_COLLECTION = "aic2026_keyframes"


def generate_uuid(frame_idx):
    """Tạo UUID duy nhất cho từng frame dựa trên chỉ số frame_idx."""
    namespace = uuid.NAMESPACE_DNS
    return str(uuid.uuid5(namespace, f"frame_{frame_idx}"))


def setup_db(args, qdrant_client, mongo_db):
    """Khởi tạo cấu trúc bảng và index cho MongoDB và Qdrant collection."""
    if args.drop:
        print("Xóa dữ liệu cũ...")
        if not args.skip_mongo and mongo_db is not None:
            mongo_db.ocr.drop()
            mongo_db.asr.drop()
        if not args.skip_qdrant and qdrant_client is not None:
            try:
                qdrant_client.delete_collection(QDRANT_COLLECTION)
            except Exception:
                pass

    if not args.skip_mongo and mongo_db is not None:
        # Ghi vào collection 'ocr' (KHÔNG phải 'frames') để khớp với quy ước mà
        # app/infrastructure/mongodb/mongo_repository.py thực sự đọc (ưu tiên
        # ocr_metadata > ocr > frames) và với migrate_atlas_to_local.py /
        # ingest_single_l25.py. Ghi vào 'frames' khiến dữ liệu vô hình với tìm kiếm
        # thật nếu collection 'ocr' đã tồn tại.
        mongo_db.ocr.create_index("idx", unique=True)
        mongo_db.ocr.create_index("video_id")
        mongo_db.ocr.create_index([("video_id", 1), ("frame_id", 1)])
        mongo_db.asr.create_index("video_id")

    if not args.skip_qdrant and qdrant_client is not None:
        try:
            qdrant_client.get_collection(QDRANT_COLLECTION)
        except Exception:
            print("Tạo collection Qdrant...")
            qdrant_client.create_collection(
                collection_name=QDRANT_COLLECTION,
                vectors_config={
                    "beit3": VectorParams(size=1024, distance=Distance.COSINE),
                    "clip": VectorParams(size=1280, distance=Distance.COSINE),
                    "jina": VectorParams(size=1024, distance=Distance.COSINE),
                },
                optimizers_config=OptimizersConfigDiff(default_segment_number=2)
            )


def process_batch(batch_id, args, qdrant_client, mongo_db):
    """Đọc dữ liệu ma trận vector và metadata của một batch để nạp đồng thời vào Qdrant và MongoDB."""
    print(f"\nBắt đầu xử lý batch {batch_id}...")

    beit3_path = os.path.join(BEIT3_DIR, f"{batch_id}.npy")
    beit3_all = None
    if not args.skip_qdrant:
        if os.path.exists(beit3_path):
            beit3_all = np.load(beit3_path)
            print(f"Đã load BEiT-3: {beit3_all.shape}")
        else:
            print(f"Không tìm thấy BEiT-3 cho {batch_id}")
            return 0, 0, 0

    meta_files = [f for f in os.listdir(META_DIR) if f.startswith(f"{batch_id}_") and f.endswith(".json")]
    meta_files.sort()

    if not meta_files:
        print(f"Không có metadata cho batch {batch_id}")
        return 0, 0, 0

    beit3_offset = 0
    total_frames = 0
    total_mongo = 0
    total_asr = 0

    for meta_file in meta_files:
        video_id = meta_file.replace(".json", "")
        print(f"[{batch_id}] Ingesting {video_id} ", end="", flush=True)

        meta_path = os.path.join(META_DIR, meta_file)
        with open(meta_path, 'r', encoding='utf-8') as f:
            metadata = json.load(f)

        num_frames = len(metadata)
        print(f"({num_frames} frames)... ", end="", flush=True)

        ocr_path = os.path.join(OCR_DIR, meta_file)
        ocr_data = {}
        if os.path.exists(ocr_path):
            with open(ocr_path, 'r', encoding='utf-8') as f:
                ocr_list = json.load(f)
                ocr_data = {item['idx']: item.get('ocr_text', '') for item in ocr_list}

        for item in metadata:
            idx = item['idx']
            if idx in ocr_data:
                item['ocr_text'] = ocr_data[idx]

        if not args.skip_mongo and len(metadata) > 0:
            # Dùng upsert (ReplaceOne) thay vì insert_many để idempotent: chạy lại
            # batch đã có sẵn (vd batch đã từng nạp qua ingest_single_l25.py vào
            # 'ocr') sẽ không bị lỗi duplicate key trên unique index 'idx'.
            from pymongo import ReplaceOne
            bulk_ops = [ReplaceOne({"idx": item["idx"]}, item, upsert=True) for item in metadata]
            mongo_db.ocr.bulk_write(bulk_ops, ordered=False)
            total_mongo += len(metadata)

        asr_path = os.path.join(ASR_DIR, meta_file)
        if not args.skip_mongo and os.path.exists(asr_path):
            with open(asr_path, 'r', encoding='utf-8') as f:
                asr_data = json.load(f)
                if len(asr_data) > 0:
                    mongo_db.asr.insert_many(asr_data)
                    total_asr += len(asr_data)

        if not args.skip_qdrant:
            clip_path = os.path.join(CLIP_DIR, batch_id, f"{video_id}.npy")
            if not os.path.exists(clip_path):
                clip_path = os.path.join(CLIP_DIR, f"{video_id}.npy")

            clip_vecs = np.load(clip_path) if os.path.exists(clip_path) else None
            beit3_vecs = beit3_all[beit3_offset : beit3_offset + num_frames] if beit3_all is not None else None

            jina_path = os.path.join(JINA_DIR, f"{batch_id}.npy")
            jina_vecs = None
            if os.path.exists(jina_path):
                jn_all = np.load(jina_path)
                jina_vecs = jn_all[beit3_offset : beit3_offset + num_frames]

            points = []
            for i, item in enumerate(metadata):
                point_id = generate_uuid(item['idx'])

                vec_dict = {}
                if beit3_vecs is not None and i < len(beit3_vecs):
                    vec_dict["beit3"] = beit3_vecs[i].tolist()
                if clip_vecs is not None and i < len(clip_vecs):
                    vec_dict["clip"] = clip_vecs[i].tolist()
                if jina_vecs is not None and i < len(jina_vecs):
                    vec_dict["jina"] = jina_vecs[i].tolist()

                if not vec_dict:
                    continue

                fs = item.get('frame_stamp')
                payload = {
                    "idx": item.get('idx'),
                    "video_id": item.get('video_id'),
                    "frame_id": item.get('frame_id'),
                    "fps": item.get('fps'),
                    "frame_stamp": fs,
                    "timestamp_ms": int(float(fs) * 1000) if fs else None,
                    "path": item.get('path'),
                    "video_url": item.get('video_url', ''),
                    "ocr_text": item.get('ocr_text', ''),
                    "objects": item.get('objects', []),
                    "detection": item.get('detection', []),
                    "text_description": item.get('text_description', ''),
                }

                points.append(
                    PointStruct(
                        id=point_id,
                        vector=vec_dict,
                        payload=payload
                    )
                )

            batch_size = 200
            for i in range(0, len(points), batch_size):
                qdrant_client.upsert(
                    collection_name=QDRANT_COLLECTION,
                    points=points[i:i + batch_size]
                )

            total_frames += len(points)

        beit3_offset += num_frames
        print("✅", flush=True)

    return total_frames, total_mongo, total_asr


def main():
    """Hàm điều khiển chính phân tích tham số dòng lệnh và thực thi quá trình nạp dữ liệu."""
    parser = argparse.ArgumentParser(description="Ingest AIC-2026 data into Qdrant and MongoDB")
    parser.add_argument("--batch", type=str, help="Specific batch to ingest (e.g., L21)")
    parser.add_argument("--skip-qdrant", action="store_true", help="Skip Qdrant ingestion")
    parser.add_argument("--skip-mongo", action="store_true", help="Skip MongoDB ingestion")
    parser.add_argument("--drop", action="store_true", help="Drop existing collections before ingestion")
    args = parser.parse_args()

    qdrant_client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY) if not args.skip_qdrant else None
    mongo_client = MongoClient(MONGO_URI) if not args.skip_mongo else None
    mongo_db = mongo_client[DB_NAME] if mongo_client else None

    setup_db(args, qdrant_client, mongo_db)

    batches = [f"L{i}" for i in range(21, 31)]
    if args.batch:
        if args.batch not in batches:
            print(f"Warning: Batch {args.batch} may not be standard L21-L30")
        batches = [args.batch]

    total_qdrant = 0
    total_mongo = 0
    total_asr = 0

    for batch in batches:
        q_cnt, m_cnt, a_cnt = process_batch(batch, args, qdrant_client, mongo_db)
        total_qdrant += q_cnt
        total_mongo += m_cnt
        total_asr += a_cnt

    print("\n" + "="*50)
    print(f"Ingestion complete: {total_qdrant} frames → Qdrant, {total_mongo} records → MongoDB, {total_asr} ASR segments")
    print("="*50)


if __name__ == "__main__":
    main()
