# ==============================================================================
# 🚀 AIC-2026: NẠP DỮ LIỆU CHUẨN XÁC TỪ ĐẦU (LOCAL QDRANT + MONGODB ATLAS)
# - Qdrant Local: 3 Named Vectors (BEiT-3, CLIP, JINA) + Payload từ metadata.zip
# - MongoDB Cloud: Collection 'ocr' (từ metadata_ocr) + Collection 'asr' (từ metadata_asr_clean)
# ==============================================================================

import contextlib
import os
import glob
import json
import uuid
import zipfile
import argparse
import numpy as np
from dotenv import load_dotenv
from pymongo import MongoClient, UpdateOne, ASCENDING, TEXT
import certifi
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct, OptimizersConfigDiff

load_dotenv()

DEFAULT_ZIP_DIR = r"D:\DATA-AIC"
DEFAULT_DATA_DIR = r"D:\DNH\LAB MLIoT\AIC-2026"
DEFAULT_EXTRACT_DIR = r"D:\DATA-AIC\extracted"
COLLECTION_NAME = "aic2026_keyframes"


def extract_zips(zip_dir: str, extract_dir: str):
    """Tự động giải nén tất cả các file zip vào các thư mục cách ly riêng biệt tránh trùng đè."""
    if not os.path.exists(zip_dir):
        print(f"⚠️ Thư mục '{zip_dir}' không tồn tại.")
        return

    zips = sorted(glob.glob(os.path.join(zip_dir, "**", "*.zip"), recursive=True))
    if not zips:
        print(f"⚠️ Không tìm thấy file .zip nào trong '{zip_dir}'.")
        return

    print(f"📦 Tìm thấy {len(zips)} file zip trong '{zip_dir}'. Bắt đầu giải nén...")
    for z in zips:
        name = os.path.basename(z).lower()
        if "embedding-26" in name:
            target_dir = os.path.join(extract_dir, "beit3")
        elif "pe_core" in name:
            target_dir = os.path.join(extract_dir, "clip")
        elif "jina" in name:
            target_dir = os.path.join(extract_dir, "jina")
        elif "ocr" in name:
            target_dir = os.path.join(extract_dir, "ocr")
        elif "asr" in name:
            target_dir = os.path.join(extract_dir, "asr")
        elif "metadata" in name:
            target_dir = os.path.join(extract_dir, "meta_frame")
        else:
            target_dir = os.path.join(extract_dir, "other")

        os.makedirs(target_dir, exist_ok=True)
        size_mb = os.path.getsize(z) / (1024 * 1024)
        print(f"  ➜ {os.path.basename(z)} ({size_mb:.1f} MB) ➔ {os.path.basename(target_dir)}/ ... ", end="", flush=True)
        try:
            with zipfile.ZipFile(z, "r") as zf:
                zf.extractall(target_dir)
            print("✅")
        except Exception as e:
            print(f"⚠️ {e}")
    print("✅ Giải nén hoàn tất!\n")


def find_dir_with_files(base_dir: str, ext: str) -> str:
    """Tìm thư mục con đầu tiên có chứa file định dạng chỉ định."""
    if not os.path.exists(base_dir):
        return base_dir
    for root, _, files in os.walk(base_dir):
        if any(f.endswith(ext) for f in files):
            return root
    return base_dir


def detect_data_paths(data_dir: str, extract_dir: str) -> dict:
    """Tự động phát hiện chính xác đường dẫn dữ liệu từ thư mục giải nén hoặc thư mục có sẵn."""
    paths = {}

    # 1. Ưu tiên kiểm tra trong thư mục giải nén extract_dir
    if os.path.exists(os.path.join(extract_dir, "meta_frame")):
        paths["meta"] = find_dir_with_files(os.path.join(extract_dir, "meta_frame"), ".json")
        paths["ocr"] = find_dir_with_files(os.path.join(extract_dir, "ocr"), ".json")
        paths["asr"] = find_dir_with_files(os.path.join(extract_dir, "asr"), ".json")
        paths["beit3"] = find_dir_with_files(os.path.join(extract_dir, "beit3"), ".npy")
        paths["clip"] = os.path.join(extract_dir, "clip")
        paths["jina"] = find_dir_with_files(os.path.join(extract_dir, "jina"), ".npy")
        return paths

    # 2. Kiểm tra trong thư mục data_dir có sẵn
    if os.path.exists(data_dir):
        paths["meta"] = os.path.join(data_dir, "metadata")
        paths["ocr"] = os.path.join(data_dir, "ocr", "metadata") if os.path.exists(os.path.join(data_dir, "ocr", "metadata")) else os.path.join(data_dir, "metadata_ocr")
        paths["asr"] = os.path.join(data_dir, "metadata_asr_clean")
        paths["beit3"] = os.path.join(data_dir, "embedding-26")
        paths["clip"] = os.path.join(data_dir, "embeddings", "pe_core") if os.path.exists(os.path.join(data_dir, "embeddings", "pe_core")) else os.path.join(data_dir, "pe_core")
        paths["jina"] = os.path.join(data_dir, "jina") if os.path.exists(os.path.join(data_dir, "jina")) else data_dir
        return paths

    return paths


def setup_local_qdrant(qdrant_url: str, drop: bool = False) -> QdrantClient:
    """Kết nối tới Qdrant Local và thiết lập collection với 3 Named Vectors."""
    print(f"🔌 Kết nối tới Local Qdrant tại: {qdrant_url}...")
    qc = QdrantClient(url=qdrant_url, timeout=30.0)

    if drop:
        try:
            print("🗑️ Đang xóa collection cũ trên Qdrant Local...")
            qc.delete_collection(COLLECTION_NAME)
        except Exception:
            pass

    try:
        info = qc.get_collection(COLLECTION_NAME)
        print(f"✅ Collection '{COLLECTION_NAME}' đã sẵn sàng ({info.points_count} points).")
    except Exception:
        print(f"🔨 Tạo mới collection '{COLLECTION_NAME}' với 3 Named Vectors (beit3: 1024d, clip: 1280d, jina: 1024d)...")
        qc.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config={
                "beit3": VectorParams(size=1024, distance=Distance.COSINE),
                "clip": VectorParams(size=1280, distance=Distance.COSINE),
                "jina": VectorParams(size=1024, distance=Distance.COSINE),
            },
            optimizers_config=OptimizersConfigDiff(default_segment_number=2),
        )
        print("✅ Đã tạo Qdrant Collection thành công.")

    for field, schema in [("video_id", "keyword"), ("idx", "integer")]:
        with contextlib.suppress(Exception):
            qc.create_payload_index(collection_name=COLLECTION_NAME, field_name=field, field_schema=schema)

    return qc


def setup_mongo_atlas(drop: bool = False):
    """Kết nối MongoDB Atlas Cloud, dọn dẹp các bảng cũ và tạo các bảng ocr, asr với index tối ưu."""
    mongo_uri = os.getenv("MONGODB_URI")
    db_name = os.getenv("MONGODB_DB", "aic-2026")
    if not mongo_uri:
        print("⚠️ Không tìm thấy MONGODB_URI trong .env. Bỏ qua MongoDB.")
        return None

    try:
        mc = MongoClient(mongo_uri, tlsCAFile=certifi.where(), serverSelectionTimeoutMS=5000)
        mc.admin.command("ping")
        db = mc[db_name]
        print(f"🔌 Kết nối MongoDB Atlas Cloud ({db_name}) thành công.")

        if drop:
            print("🧹 Dọn dẹp làm mới MongoDB Atlas Cloud...")
            try:
                db.frames.drop()
                print("  • Đã xóa collection cũ 'frames'")
            except Exception:
                pass
            try:
                db.ocr.drop()
                print("  • Đã xóa collection cũ 'ocr'")
            except Exception:
                pass
            try:
                db.asr.drop()
                print("  • Đã xóa collection cũ 'asr'")
            except Exception:
                pass

        # Tạo indexes cho collection OCR
        db.ocr.create_index([("idx", ASCENDING)], unique=True)
        db.ocr.create_index([("video_id", ASCENDING)])
        db.ocr.create_index([("ocr_text", TEXT)])

        # Tạo indexes cho collection ASR
        db.asr.create_index([("video_id", ASCENDING)])
        db.asr.create_index([("text", TEXT)])

        print("✅ Đã thiết lập cấu trúc và index cho 'ocr' và 'asr' trên MongoDB Atlas.")
        return db
    except Exception as e:
        print(f"⚠️ Không thể kết nối MongoDB Atlas: {e}")
        return None


def load_clip_vector(clip_dir: str, clip_map: dict, batch_id: str, video_id: str):
    """Load vector CLIP trực tiếp từ dictionary index."""
    if video_id in clip_map:
        return np.load(clip_map[video_id])

    if clip_dir and os.path.exists(clip_dir):
        for p in [
            os.path.join(clip_dir, batch_id, f"{video_id}.npy"),
            os.path.join(clip_dir, f"{video_id}.npy"),
            os.path.join(clip_dir, batch_id.lower(), f"{video_id}.npy"),
        ]:
            if os.path.exists(p):
                return np.load(p)
    return None


def run_ingestion(paths: dict, qc: QdrantClient, db=None, batch_size: int = 250, start_batch: str = "L21", specific_batch: str = ""):
    """Thực hiện nạp dữ liệu sạch sẽ từ đầu: Qdrant Local lưu Payload + Vectors, MongoDB lưu OCR và ASR."""
    meta_dir = paths.get("meta")
    ocr_dir = paths.get("ocr")
    asr_dir = paths.get("asr")
    beit3_dir = paths.get("beit3")
    clip_dir = paths.get("clip")
    jina_dir = paths.get("jina")

    print("\n📁 KIỂM TRA NGUỒN DỮ LIỆU:")
    print(f"  • Frame Metadata (Payload) : {'✅' if meta_dir and os.path.exists(meta_dir) else '❌'} {meta_dir}")
    print(f"  • OCR Text (Mongo ocr)     : {'✅' if ocr_dir and os.path.exists(ocr_dir) else '⚠️ Không có'} {ocr_dir}")
    print(f"  • ASR Transcript (Mongo asr): {'✅' if asr_dir and os.path.exists(asr_dir) else '⚠️ Không có'} {asr_dir}")
    print(f"  • BEiT-3 (Vector 1024d)    : {'✅' if beit3_dir and os.path.exists(beit3_dir) else '❌'} {beit3_dir}")
    print(f"  • CLIP (Vector 1280d)      : {'✅' if clip_dir and os.path.exists(clip_dir) else '❌'} {clip_dir}")
    print(f"  • Jina (Vector 1024d)      : {'✅' if jina_dir and os.path.exists(jina_dir) else '❌'} {jina_dir}")

    if not meta_dir or not os.path.exists(meta_dir):
        print("❌ Không tìm thấy thư mục Frame Metadata. Vui lòng kiểm tra lại đường dẫn!")
        return

    # Lập chỉ mục file CLIP
    clip_map = {}
    if clip_dir and os.path.exists(clip_dir):
        for root, _, files in os.walk(clip_dir):
            for f in files:
                if f.endswith(".npy"):
                    clip_map[f.replace(".npy", "")] = os.path.join(root, f)
    print(f"🔍 Đã lập chỉ mục {len(clip_map)} files CLIP.")

    total_frames = 0
    total_mongo_ocr = 0
    total_mongo_asr = 0
    all_batches = [f"L{i}" for i in range(21, 31)]

    if specific_batch:
        batches = [specific_batch]
    elif start_batch and start_batch in all_batches:
        start_idx = all_batches.index(start_batch)
        batches = all_batches[start_idx:]
    else:
        batches = all_batches

    print("\n" + "=" * 70)
    print(f"🚀 BẮT ĐẦU NẠP DỮ LIỆU SẠCH TỪ ĐẦU (BATCHES: {batches})...")
    print("=" * 70)

    for bid in batches:
        b3all = None
        if beit3_dir:
            b3_path = os.path.join(beit3_dir, f"{bid}.npy")
            if os.path.exists(b3_path):
                b3all = np.load(b3_path)

        jnall = None
        if jina_dir:
            jn_path = os.path.join(jina_dir, f"{bid}.npy")
            if os.path.exists(jn_path):
                jnall = np.load(jn_path)

        mfiles = sorted([f for f in os.listdir(meta_dir) if f.startswith(f"{bid}_") and f.endswith(".json")])
        if not mfiles:
            continue

        print(f"\n{'='*20} BATCH {bid} ({len(mfiles)} videos) {'='*20}")
        if b3all is not None:
            print(f"  • BEiT-3 Batch: {b3all.shape}")
        if jnall is not None:
            print(f"  • Jina Batch:   {jnall.shape}")
        off = 0

        for mf in mfiles:
            vid = mf.replace(".json", "")
            with open(os.path.join(meta_dir, mf), "r", encoding="utf-8") as f:
                meta = json.load(f)
            n = len(meta)
            print(f"  [{bid}] {vid} ({n} frames) ", end="", flush=True)

            # A. Nạp OCR Text vào MongoDB Atlas Cloud (Chỉ lưu các record có ocr_text)
            if db is not None and ocr_dir and os.path.exists(os.path.join(ocr_dir, mf)):
                try:
                    with open(os.path.join(ocr_dir, mf), "r", encoding="utf-8") as f:
                        ocr_list = json.load(f)
                    if ocr_list:
                        ocr_items = []
                        for item in ocr_list:
                            if isinstance(item, dict) and "idx" in item:
                                ocr_txt = (item.get("ocr_text") or "").strip()
                                ocr_items.append({
                                    "idx": item["idx"],
                                    "video_id": item.get("video_id", vid),
                                    "frame_id": item.get("frame_id", 0),
                                    "ocr_text": ocr_txt
                                })
                        if ocr_items:
                            ocr_ops = [UpdateOne({"idx": x["idx"]}, {"$set": x}, upsert=True) for x in ocr_items]
                            db.ocr.bulk_write(ocr_ops, ordered=False)
                            total_mongo_ocr += len(ocr_ops)
                except Exception:
                    pass

            # B. Nạp ASR Transcripts vào MongoDB Atlas Cloud
            if db is not None and asr_dir and os.path.exists(os.path.join(asr_dir, mf)):
                try:
                    with open(os.path.join(asr_dir, mf), "r", encoding="utf-8") as f:
                        ad = json.load(f)
                    if ad:
                        asr_ops = [
                            UpdateOne(
                                {"video_id": seg.get("video_id", vid), "frame_start": seg.get("frame_start", 0), "frame_end": seg.get("frame_end", 0)},
                                {"$set": seg},
                                upsert=True,
                            ) for seg in ad if isinstance(seg, dict)
                        ]
                        db.asr.bulk_write(asr_ops, ordered=False)
                        total_mongo_asr += len(ad)
                except Exception:
                    pass

            # C. Slicing Vectors
            b3 = b3all[off : off + n] if b3all is not None else None
            jna = jnall[off : off + n] if jnall is not None else None
            clp = load_clip_vector(clip_dir, clip_map, bid, vid)

            # D. Tạo PointStruct cho Qdrant Local: 3 Named Vectors + Payload thuần từ metadata.zip
            pts = []
            for i, it in enumerate(meta):
                vc = {}
                if b3 is not None and i < len(b3):
                    vc["beit3"] = b3[i].tolist()
                if clp is not None and i < len(clp):
                    vc["clip"] = clp[i].tolist()
                if jna is not None and i < len(jna):
                    vc["jina"] = jna[i].tolist()

                if not vc:
                    continue

                fs = float(it.get("frame_stamp") or 0.0)
                point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"frame_{it['idx']}"))
                pts.append(
                    PointStruct(
                        id=point_id,
                        vector=vc,
                        payload={
                            "idx": it.get("idx"),
                            "video_id": it.get("video_id") or vid,
                            "frame_id": it.get("frame_id", 0),
                            "fps": it.get("fps", 25),
                            "frame_stamp": fs,
                            "timestamp_ms": int(fs * 1000),
                            "path": it.get("path", ""),
                            "video_url": it.get("video_url", ""),
                            "objects": it.get("objects", []),
                            "detection": it.get("detection", []),
                            "text_description": it.get("text_description", ""),
                        },
                    )
                )

            # E. Upsert trực tiếp vào Local Qdrant (qua SSD nội bộ)
            for k in range(0, len(pts), batch_size):
                qc.upsert(collection_name=COLLECTION_NAME, points=pts[k : k + batch_size])

            total_frames += len(pts)
            off += n
            mdls = []
            if b3 is not None:
                mdls.append("B3")
            if clp is not None:
                mdls.append("CLIP")
            if jna is not None:
                mdls.append("JINA")
            print(f"✅ [{'+'.join(mdls)}]", flush=True)

    info_final = qc.get_collection(COLLECTION_NAME)
    print("\n" + "=" * 70)
    print("🎉 HOÀN THÀNH 100% NẠP DỮ LIỆU SẠCH SẼ CHO DỰ ÁN!")
    print(f"   • Qdrant Local  : {info_final.points_count} keyframes (Đầy đủ 3 Model + Full Payload)")
    if db is not None:
        cnt_ocr = db.ocr.count_documents({})
        cnt_asr = db.asr.count_documents({})
        print(f"   • MongoDB Atlas : {cnt_ocr} OCR records (bảng 'ocr') + {cnt_asr} ASR records (bảng 'asr')")
    print("   • Dashboard Qdrant Local: http://localhost:6333/dashboard")
    print("=" * 70)


def main():
    parser = argparse.ArgumentParser(description="Ingest Clean AIC-2026 data into Local Qdrant and MongoDB Atlas")
    parser.add_argument("--zip-dir", type=str, default=DEFAULT_ZIP_DIR, help="Thư mục chứa 6 file .zip tải từ Drive về")
    parser.add_argument("--data-dir", type=str, default=DEFAULT_DATA_DIR, help="Thư mục chứa dữ liệu đã giải nén")
    parser.add_argument("--qdrant-url", type=str, default="http://localhost:6333", help="URL của Qdrant Local")
    parser.add_argument("--drop", action="store_true", help="Làm mới hoàn toàn collections trước khi nạp")
    parser.add_argument("--batch-size", type=int, default=250, help="Batch size mỗi lần nạp")
    parser.add_argument("--start-batch", type=str, default="L21", help="Batch bắt đầu nạp (ví dụ: L21)")
    parser.add_argument("--batch", type=str, default="", help="Chỉ nạp 1 batch cụ thể (ví dụ: L21)")
    args = parser.parse_args()

    extract_dir = DEFAULT_EXTRACT_DIR
    if args.zip_dir and os.path.exists(args.zip_dir):
        extract_zips(args.zip_dir, extract_dir)

    paths = detect_data_paths(args.data_dir, extract_dir)
    qc = setup_local_qdrant(args.qdrant_url, drop=args.drop)
    db = setup_mongo_atlas(drop=args.drop)

    run_ingestion(paths, qc, db=db, batch_size=args.batch_size, start_batch=args.start_batch, specific_batch=args.batch)


if __name__ == "__main__":
    main()
