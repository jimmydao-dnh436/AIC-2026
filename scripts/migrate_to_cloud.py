import os
import sys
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


def generate_uuid(frame_idx: int) -> str:
    """Tạo UUID5 duy nhất và bất biến cho từng khung hình theo idx."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"frame_{frame_idx}"))


def setup_cloud_db(args, qdrant_client, mongo_db):
    """Khởi tạo và cấu hình schema trên Cloud (Qdrant Cloud & MongoDB Atlas)."""
    if args.drop_cloud:
        print("[Cloud] Xóa dữ liệu cũ trên Cloud...")
        if mongo_db and not args.skip_mongo:
            try:
                mongo_db.frames.drop()
                mongo_db.asr.drop()
                print("  -> Đã xóa MongoDB Atlas collections 'frames', 'asr'")
            except Exception as e:
                print(f"  -> Lỗi xóa MongoDB: {e}")
        if qdrant_client and not args.skip_qdrant:
            try:
                qdrant_client.delete_collection(QDRANT_COLLECTION)
                print(f"  -> Đã xóa Qdrant Cloud collection '{QDRANT_COLLECTION}'")
            except Exception as e:
                print(f"  -> Lỗi xóa Qdrant: {e}")

    if mongo_db and not args.skip_mongo:
        try:
            mongo_db.frames.create_index("idx", unique=True)
            mongo_db.frames.create_index("video_id")
            mongo_db.asr.create_index("video_id")
            print("[Cloud] MongoDB Atlas Indexes sẵn sàng.")
        except Exception as e:
            print(f"[Cloud] Tạo MongoDB index: {e}")

    if qdrant_client and not args.skip_qdrant:
        try:
            qdrant_client.get_collection(QDRANT_COLLECTION)
            print(f"[Cloud] Qdrant Cloud collection '{QDRANT_COLLECTION}' đã tồn tại.")
        except Exception:
            print(f"[Cloud] Đang tạo Qdrant Cloud collection '{QDRANT_COLLECTION}' với 3 Named Vectors...")
            qdrant_client.create_collection(
                collection_name=QDRANT_COLLECTION,
                vectors_config={
                    "beit3": VectorParams(size=1024, distance=Distance.COSINE),
                    "clip": VectorParams(size=1280, distance=Distance.COSINE),
                    "jina": VectorParams(size=768, distance=Distance.COSINE),
                },
                optimizers_config=OptimizersConfigDiff(default_segment_number=2)
            )
            print("[Cloud] Qdrant Cloud collection đã tạo thành công.")


def process_batch(batch_id: str, args, qdrant_client, mongo_db):
    """Nạp dữ liệu của 1 batch (ví dụ: L21) lên Qdrant Cloud và MongoDB Atlas."""
    print(f"\n==================== BẮT ĐẦU BATCH {batch_id} ====================")

    beit3_path = os.path.join(BEIT3_DIR, f"{batch_id}.npy")
    beit3_all = None
    if not args.skip_qdrant and qdrant_client:
        if os.path.exists(beit3_path):
            beit3_all = np.load(beit3_path)
            print(f"[{batch_id}] Nạp file BEiT-3 ma trận: {beit3_all.shape}")
        else:
            print(f"[{batch_id}] ⚠️ Không tìm thấy file BEiT-3: {beit3_path}")
            return 0, 0, 0

    meta_files = [f for f in os.listdir(META_DIR) if f.startswith(f"{batch_id}_") and f.endswith(".json")]
    meta_files.sort()

    if not meta_files:
        print(f"[{batch_id}] ⚠️ Không có metadata cho batch {batch_id}")
        return 0, 0, 0

    beit3_offset = 0
    total_frames_pushed = 0
    total_mongo_pushed = 0
    total_asr_pushed = 0

    for meta_file in meta_files:
        video_id = meta_file.replace(".json", "")
        print(f"[{batch_id}] Đẩy video {video_id} ", end="", flush=True)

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

        if mongo_db and not args.skip_mongo and len(metadata) > 0:
            try:
                for item in metadata:
                    mongo_db.frames.update_one({"idx": item["idx"]}, {"$set": item}, upsert=True)
                total_mongo_pushed += len(metadata)
            except Exception as e:
                print(f"[Mongo Error: {e}] ", end="", flush=True)

        asr_path = os.path.join(ASR_DIR, meta_file)
        if mongo_db and not args.skip_mongo and os.path.exists(asr_path):
            with open(asr_path, 'r', encoding='utf-8') as f:
                asr_data = json.load(f)
                if len(asr_data) > 0:
                    try:
                        mongo_db.asr.insert_many(asr_data)
                        total_asr_pushed += len(asr_data)
                    except Exception:
                        pass

        if qdrant_client and not args.skip_qdrant:
            clip_path = os.path.join(CLIP_DIR, batch_id, f"{video_id}.npy")
            if not os.path.exists(clip_path):
                print("❌ Thiếu file CLIP .npy", flush=True)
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
                    "fps": item.get('fps', 25),
                    "frame_stamp": item.get('frame_stamp'),
                    "path": item.get('path'),
                    "video_url": item.get('video_url', ''),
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

            batch_size = 150
            for i in range(0, len(points), batch_size):
                qdrant_client.upsert(
                    collection_name=QDRANT_COLLECTION,
                    points=points[i:i + batch_size]
                )

            total_frames_pushed += len(points)

        beit3_offset += num_frames
        print("✅ Thành công", flush=True)

    return total_frames_pushed, total_mongo_pushed, total_asr_pushed


def main():
    """Điểm nhập thực thi script di chuyển dữ liệu lên Cloud."""
    parser = argparse.ArgumentParser(description="Đẩy toàn bộ Vector và Metadata AIC-2026 lên Qdrant Cloud & MongoDB Atlas")
    parser.add_argument("--batch", type=str, help="Chỉ định 1 batch cụ thể (ví dụ: L21)")
    parser.add_argument("--all", action="store_true", help="Nạp toàn bộ tất cả các batches L21 -> L30")
    parser.add_argument("--skip-qdrant", action="store_true", help="Bỏ qua nạp Qdrant Cloud")
    parser.add_argument("--skip-mongo", action="store_true", help="Bỏ qua nạp MongoDB Atlas")
    parser.add_argument("--drop-cloud", action="store_true", help="Xóa dữ liệu cũ trên Cloud trước khi nạp mới")
    args = parser.parse_args()

    print("==================================================================")
    print("      AIC-2026: CLOUD MIGRATION (Qdrant Cloud + MongoDB Atlas)    ")
    print("==================================================================")
    print(f"• Qdrant URL   : {QDRANT_URL}")
    print(f"• Qdrant APIKey: {'Đã cấu hình' if QDRANT_API_KEY else 'Trống (Local)'}")
    print(f"• MongoDB URI  : {MONGO_URI}")
    print(f"• Database Name: {DB_NAME}")
    print("==================================================================\n")

    qdrant_client = None
    if not args.skip_qdrant:
        try:
            qdrant_client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY, timeout=15.0)
            qdrant_client.get_collections()
            print("[Qdrant] Kết nối thành công tới Qdrant Cloud / Server.")
        except Exception as e:
            print(f"[Qdrant] ❌ Không thể kết nối Qdrant ({e})")
            if not args.skip_mongo:
                print("Chuyển sang chỉ nạp MongoDB Atlas...")

    mongo_db = None
    if not args.skip_mongo:
        try:
            mongo_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
            mongo_client.admin.command('ping')
            mongo_db = mongo_client[DB_NAME]
            print("[MongoDB] Kết nối thành công tới MongoDB Atlas.")
        except Exception as e:
            print(f"[MongoDB] ❌ Không thể kết nối MongoDB Atlas ({e})")

    setup_cloud_db(args, qdrant_client, mongo_db)

    batches = [f"L{i}" for i in range(21, 31)]
    if args.batch:
        batches = [args.batch]

    total_q = 0
    total_m = 0
    total_a = 0

    for b in batches:
        q_cnt, m_cnt, a_cnt = process_batch(b, args, qdrant_client, mongo_db)
        total_q += q_cnt
        total_m += m_cnt
        total_a += a_cnt

    print("\n" + "="*60)
    print(f"🎉 TỔNG KẾT ĐẨY DỮ LIỆU LÊN CLOUD THÀNH CÔNG:")
    print(f"• Qdrant Cloud : {total_q} vector points ({QDRANT_COLLECTION})")
    print(f"• MongoDB Atlas: {total_m} frames metadata + {total_a} ASR segments")
    print("="*60)


if __name__ == "__main__":
    main()
