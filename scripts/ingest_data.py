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

DATA_DIR = r"D:\DNH\LAB MLIoT\AIC-2026"
BEIT3_DIR = os.path.join(DATA_DIR, "embedding-26")
CLIP_DIR = os.path.join(DATA_DIR, "embeddings", "pe_core")
META_DIR = os.path.join(DATA_DIR, "metadata")
OCR_DIR = os.path.join(DATA_DIR, "ocr", "metadata")
ASR_DIR = os.path.join(DATA_DIR, "metadata_asr_clean")

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY", None)
MONGO_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("MONGODB_DB", "aic2026")
QDRANT_COLLECTION = "aic2026_keyframes"


def generate_uuid(frame_idx):
    """Tạo UUID duy nhất cho từng frame dựa trên chỉ số frame_idx."""
    namespace = uuid.NAMESPACE_DNS
    return str(uuid.uuid5(namespace, f"frame_{frame_idx}"))


def setup_db(args, qdrant_client, mongo_db):
    """Khởi tạo cấu trúc bảng và index cho MongoDB và Qdrant collection."""
    if args.drop:
        print("Xóa dữ liệu cũ...")
        if not args.skip_mongo:
            mongo_db.frames.drop()
            mongo_db.asr.drop()
        if not args.skip_qdrant:
            try:
                qdrant_client.delete_collection(QDRANT_COLLECTION)
            except Exception:
                pass

    if not args.skip_mongo:
        mongo_db.frames.create_index("idx", unique=True)
        mongo_db.frames.create_index("video_id")
        mongo_db.asr.create_index("video_id")

    if not args.skip_qdrant:
        try:
            qdrant_client.get_collection(QDRANT_COLLECTION)
        except Exception:
            print("Tạo collection Qdrant...")
            qdrant_client.create_collection(
                collection_name=QDRANT_COLLECTION,
                vectors_config={
                    "beit3": VectorParams(size=1024, distance=Distance.COSINE),
                    "clip": VectorParams(size=1280, distance=Distance.COSINE),
                    "jina": VectorParams(size=768, distance=Distance.COSINE),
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
            mongo_db.frames.insert_many(metadata)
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
                print("❌ Thiếu CLIP", flush=True)
                beit3_offset += num_frames
                continue

            clip_vecs = np.load(clip_path)
            beit3_vecs = beit3_all[beit3_offset : beit3_offset + num_frames]

            if len(clip_vecs) != num_frames or len(beit3_vecs) != num_frames:
                print("❌ Số lượng vector không khớp!", flush=True)
                beit3_offset += num_frames
                continue

            points = []
            for i, item in enumerate(metadata):
                point_id = generate_uuid(item['idx'])

                payload = {
                    "idx": item.get('idx'),
                    "video_id": item.get('video_id'),
                    "frame_id": item.get('frame_id'),
                    "fps": item.get('fps'),
                    "frame_stamp": item.get('frame_stamp'),
                    "path": item.get('path'),
                    "ocr_text": item.get('ocr_text', ''),
                    "objects": item.get('objects', [])
                }

                points.append(
                    PointStruct(
                        id=point_id,
                        vector={
                            "beit3": beit3_vecs[i].tolist(),
                            "clip": clip_vecs[i].tolist(),
                        },
                        payload=payload
                    )
                )

            batch_size = 100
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
