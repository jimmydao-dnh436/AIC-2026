import os
import sys
import json
import uuid
import argparse
import numpy as np
from dotenv import load_dotenv
from pymongo import MongoClient, UpdateOne, ReplaceOne
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct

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

QDRANT_URL = os.getenv("QDRANT_LOCAL_URL", "http://localhost:6333")
QDRANT_API_KEY = None
MONGO_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("MONGODB_DB", "aic-2026")
QDRANT_COLLECTION = "aic2026_keyframes"


def generate_uuid(frame_idx: int) -> str:
    """Tạo UUID duy nhất cho từng frame dựa trên chỉ số frame_idx."""
    namespace = uuid.NAMESPACE_DNS
    return str(uuid.uuid5(namespace, f"frame_{frame_idx}"))


def update_ocr_data(args, qdrant_client, mongo_db, batch_filter=None, video_filter=None):
    """Cập nhật dữ liệu OCR text lên MongoDB và Qdrant Payload (siêu tốc, không cần đọc vector npy)."""
    print("\n=======================================================")
    print("🚀 BẮT ĐẦU CẬP NHẬT DỮ LIỆU OCR (MONGODB & QDRANT PAYLOAD)")
    print("=======================================================")

    if not os.path.exists(OCR_DIR):
        print(f"❌ Không tìm thấy thư mục OCR: {OCR_DIR}")
        return 0

    ocr_files = [f for f in os.listdir(OCR_DIR) if f.endswith(".json")]
    if batch_filter:
        ocr_files = [f for f in ocr_files if f.startswith(f"{batch_filter}_")]
    if video_filter:
        ocr_files = [f for f in ocr_files if f == f"{video_filter}.json" or f == video_filter]

    ocr_files.sort()
    print(f"Tìm thấy {len(ocr_files)} file OCR cần đồng bộ...")

    total_updated = 0

    for meta_file in ocr_files:
        video_id = meta_file.replace(".json", "")
        ocr_path = os.path.join(OCR_DIR, meta_file)

        with open(ocr_path, "r", encoding="utf-8") as f:
            try:
                ocr_list = json.load(f)
            except Exception as e:
                print(f"Lỗi đọc file {ocr_path}: {e}")
                continue

        if not ocr_list:
            continue

        print(f"🔄 Đang cập nhật OCR cho [{video_id}] ({len(ocr_list)} frames)... ", end="", flush=True)

        # 1. Cập nhật MongoDB qua Bulk Write
        if mongo_db is not None:
            bulk_ops = []
            for item in ocr_list:
                idx = item.get("idx")
                ocr_text = item.get("ocr_text", "")
                if idx is not None:
                    bulk_ops.append(
                        UpdateOne({"idx": idx}, {"$set": {"ocr_text": ocr_text}}, upsert=False)
                    )
            if bulk_ops:
                mongo_db.frames.bulk_write(bulk_ops, ordered=False)

        # 2. Cập nhật Qdrant Payload qua set_payload theo batch
        if qdrant_client is not None:
            batch_size = 200
            for i in range(0, len(ocr_list), batch_size):
                chunk = ocr_list[i : i + batch_size]
                for item in chunk:
                    idx = item.get("idx")
                    ocr_text = item.get("ocr_text", "")
                    if idx is not None:
                        pt_id = generate_uuid(idx)
                        try:
                            qdrant_client.set_payload(
                                collection_name=QDRANT_COLLECTION,
                                payload={"ocr_text": ocr_text},
                                points=[pt_id]
                            )
                        except Exception:
                            pass

        total_updated += len(ocr_list)
        print("✅", flush=True)

    print(f"\n🎉 Hoàn tất cập nhật OCR: {total_updated} frames đã được đồng bộ!")
    return total_updated


def update_asr_data(args, mongo_db, batch_filter=None, video_filter=None):
    """Cập nhật dữ liệu ASR (Lời thoại) vào MongoDB."""
    print("\n=======================================================")
    print("🎙️ BẮT ĐẦU CẬP NHẬT DỮ LIỆU ASR (LỜI THOẠI MONGODB)")
    print("=======================================================")

    if not os.path.exists(ASR_DIR):
        print(f"❌ Không tìm thấy thư mục ASR: {ASR_DIR}")
        return 0

    asr_files = [f for f in os.listdir(ASR_DIR) if f.endswith(".json")]
    if batch_filter:
        asr_files = [f for f in asr_files if f.startswith(f"{batch_filter}_")]
    if video_filter:
        asr_files = [f for f in asr_files if f == f"{video_filter}.json" or f == video_filter]

    asr_files.sort()
    print(f"Tìm thấy {len(asr_files)} file ASR cần đồng bộ...")

    total_asr = 0

    for asr_file in asr_files:
        video_id = asr_file.replace(".json", "")
        asr_path = os.path.join(ASR_DIR, asr_file)

        with open(asr_path, "r", encoding="utf-8") as f:
            try:
                asr_data = json.load(f)
            except Exception as e:
                print(f"Lỗi đọc file {asr_path}: {e}")
                continue

        if not asr_data:
            continue

        print(f"🔄 Đang cập nhật ASR cho [{video_id}] ({len(asr_data)} segments)... ", end="", flush=True)

        if mongo_db is not None:
            # Xóa các segment cũ của video này và chèn lại
            mongo_db.asr.delete_many({"video_id": video_id})
            mongo_db.asr.insert_many(asr_data)
            total_asr += len(asr_data)

        print("✅", flush=True)

    print(f"\n🎉 Hoàn tất cập nhật ASR: {total_asr} đoạn lời thoại đã được đồng bộ!")
    return total_asr


def update_metadata_and_vectors(args, qdrant_client, mongo_db, batch_filter=None, video_filter=None):
    """Nạp mới hoặc cập nhật toàn diện (Metadata + Vector + Payload) với cơ chế Upsert an toàn."""
    print("\n=======================================================")
    print("📦 BẮT ĐẦU CẬP NHẬT TOÀN DIỆN (METADATA + VECTORS + PAYLOAD)")
    print("=======================================================")

    batches = [f"L{i}" for i in range(21, 31)]
    if batch_filter:
        batches = [batch_filter]

    total_points = 0

    for batch_id in batches:
        beit3_path = os.path.join(BEIT3_DIR, f"{batch_id}.npy")
        beit3_all = np.load(beit3_path) if os.path.exists(beit3_path) else None

        jina_path = os.path.join(JINA_DIR, f"{batch_id}.npy")
        jina_all = np.load(jina_path) if os.path.exists(jina_path) else None

        meta_files = [f for f in os.listdir(META_DIR) if f.startswith(f"{batch_id}_") and f.endswith(".json")]
        if video_filter:
            meta_files = [f for f in meta_files if f == f"{video_filter}.json" or f == video_filter]
        meta_files.sort()

        beit3_offset = 0

        for meta_file in meta_files:
            video_id = meta_file.replace(".json", "")
            meta_path = os.path.join(META_DIR, meta_file)

            with open(meta_path, "r", encoding="utf-8") as f:
                metadata = json.load(f)

            num_frames = len(metadata)
            print(f"[{batch_id}] Upserting {video_id} ({num_frames} frames)... ", end="", flush=True)

            # Đọc OCR đính kèm nếu có
            ocr_path = os.path.join(OCR_DIR, meta_file)
            ocr_data = {}
            if os.path.exists(ocr_path):
                with open(ocr_path, "r", encoding="utf-8") as f:
                    ocr_list = json.load(f)
                    ocr_data = {item['idx']: item.get('ocr_text', '') for item in ocr_list}

            for item in metadata:
                idx = item['idx']
                if idx in ocr_data:
                    item['ocr_text'] = ocr_data[idx]

            # Upsert vào MongoDB
            if mongo_db is not None and len(metadata) > 0:
                bulk_ops = [
                    ReplaceOne({"idx": item["idx"]}, item, upsert=True)
                    for item in metadata
                ]
                mongo_db.frames.bulk_write(bulk_ops, ordered=False)

            # Upsert vào Qdrant
            if qdrant_client is not None:
                clip_path = os.path.join(CLIP_DIR, batch_id, f"{video_id}.npy")
                if not os.path.exists(clip_path):
                    clip_path = os.path.join(CLIP_DIR, f"{video_id}.npy")
                clip_vecs = np.load(clip_path) if os.path.exists(clip_path) else None

                beit3_vecs = beit3_all[beit3_offset : beit3_offset + num_frames] if beit3_all is not None else None
                jina_vecs = jina_all[beit3_offset : beit3_offset + num_frames] if jina_all is not None else None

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

                    points.append(PointStruct(id=point_id, vector=vec_dict, payload=payload))

                batch_size = 200
                for i in range(0, len(points), batch_size):
                    qdrant_client.upsert(
                        collection_name=QDRANT_COLLECTION,
                        points=points[i:i + batch_size]
                    )
                total_points += len(points)

            beit3_offset += num_frames
            print("✅", flush=True)

    print(f"\n🎉 Hoàn tất Upsert: {total_points} frames đã được nạp/cập nhật thành công!")
    return total_points


def main():
    """CLI Tool chuyên dụng để cập nhật/đồng bộ dữ liệu OCR, ASR, Metadata và Qdrant."""
    parser = argparse.ArgumentParser(description="Script Cập nhật và Đồng bộ Dữ liệu AIC-2026 (OCR, ASR, Qdrant Payload, Vectors)")
    parser.add_argument("--ocr", action="store_true", help="Chỉ cập nhật dữ liệu OCR text lên MongoDB và Qdrant Payload")
    parser.add_argument("--asr", action="store_true", help="Chỉ cập nhật dữ liệu ASR (Lời thoại) vào MongoDB")
    parser.add_argument("--full", action="store_true", help="Cập nhật toàn diện (Metadata + Vector + Payload)")
    parser.add_argument("--batch", type=str, help="Chỉ cập nhật cho 1 batch cụ thể (ví dụ: --batch L25)")
    parser.add_argument("--video", type=str, help="Chỉ cập nhật cho 1 video cụ thể (ví dụ: --video L25_V067)")
    args = parser.parse_args()

    qdrant_client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)
    mongo_client = MongoClient(MONGO_URI)
    mongo_db = mongo_client[DB_NAME]

    if not args.ocr and not args.asr and not args.full:
        print("💡 Vui lòng chỉ định chế độ cập nhật: --ocr, --asr, hoặc --full")
        print("Ví dụ:")
        print("  python scripts/update_data.py --ocr               # Cập nhật OCR cho toàn bộ kho dữ liệu")
        print("  python scripts/update_data.py --ocr --batch L25   # Chỉ cập nhật OCR cho batch L25")
        print("  python scripts/update_data.py --asr               # Cập nhật ASR cho toàn bộ kho dữ liệu")
        print("  python scripts/update_data.py --full --batch L31  # Nạp toàn diện batch L31 mới")
        return

    if args.ocr:
        update_ocr_data(args, qdrant_client, mongo_db, batch_filter=args.batch, video_filter=args.video)

    if args.asr:
        update_asr_data(args, mongo_db, batch_filter=args.batch, video_filter=args.video)

    if args.full:
        update_metadata_and_vectors(args, qdrant_client, mongo_db, batch_filter=args.batch, video_filter=args.video)


if __name__ == "__main__":
    main()
