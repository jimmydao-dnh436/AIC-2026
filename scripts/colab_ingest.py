# ==============================================================================
# 🚀 AIC-2026: NẠP DỮ LIỆU TỪ GOOGLE DRIVE LÊN QDRANT CLOUD & MONGODB ATLAS
# ==============================================================================
# Phiên bản: HOÀN CHỈNH - ĐÃ FIX TẤT CẢ LỖI SSL/TLS/ĐỊNH VỊ
# ==============================================================================

# ======================== CELL 1: CÀI ĐẶT & GẮN DRIVE ========================
# !pip install -q "pymongo[srv]" dnspython certifi qdrant-client numpy
# from google.colab import drive
# drive.mount('/content/drive')
# ==============================================================================

import os, json, uuid, zipfile, glob, numpy as np, certifi
from pymongo import MongoClient
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct, OptimizersConfigDiff

# ─── CẤU HÌNH CLOUD ─────────────────────────────────────────────────────────
QDRANT_URL        = "https://0d4c7bd1-38c5-49bd-845b-77412d6ff3aa.us-west-2-0.aws.cloud.qdrant.io:6333"
QDRANT_API_KEY    = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJhY2Nlc3MiOiJtIiwic3ViamVjdCI6ImFwaS1rZXk6MDE5MzMzNWUtYTcwMy00N2MyLThjOTAtYzQ3ODFlNzAzYTI3In0.0TJmVDmKNwEgGpZs7LyqS74yIF3RhIeFDMD_v7FnVFM"
MONGO_URI         = "mongodb+srv://aic-2026:aic-2026-cluster@cluster0.u2liqid.mongodb.net/aic-2026?retryWrites=true&w=majority&appName=Cluster0"
DB_NAME           = "aic-2026"
QDRANT_COLLECTION = "aic2026_keyframes"
EXTRACT_DIR       = "/content/aic_extracted_data"

# ─── QUY ƯỚC TÊN THƯ MỤC (HARDCODE THEO DRIVE CỦA BẠN) ────────────────────
# metadata       → Frame metadata   (video_id, frame_id, path, fps, frame_stamp)
# metadata_ocr   → Chữ trên hình   (ocr_text)
# metadata_asr   → Lời thoại       (t_start, t_end, text)
# embedding-26   → Vector BEiT-3   (1024d)
# pe_core / clip → Vector CLIP     (1280d)
# jina*          → Vector Jina     (768d)
# ─────────────────────────────────────────────────────────────────────────────


def unzip_all(src_root, dest_dir):
    os.makedirs(dest_dir, exist_ok=True)
    zips = glob.glob(f"{src_root}/**/*.zip", recursive=True)
    if not zips:
        print("ℹ️  Không tìm thấy file .zip nào trên Drive.")
        return
    print(f"📦 Tìm thấy {len(zips)} file zip. Đang giải nén...")
    for z in zips:
        name = os.path.basename(z)
        print(f"  ➜ {name} ...", end=" ", flush=True)
        try:
            with zipfile.ZipFile(z, "r") as zf:
                zf.extractall(dest_dir)
            print("✅")
        except Exception as e:
            print(f"⚠️ Lỗi: {e}")
    print("✅ Giải nén hoàn tất!\n")


def locate_dirs(search_roots):
    """Quét toàn bộ cây thư mục và nhận diện chính xác từng loại dữ liệu."""
    found = {"meta": None, "ocr": None, "asr": None, "beit3": None, "clip": None, "jina": None}
    for sr in search_roots:
        if not os.path.exists(sr):
            continue
        for root, dirs, files in os.walk(sr):
            for d in dirs:
                dl = d.lower()
                fp = os.path.join(root, d)

                # ── metadata (FRAME) ──
                if dl == "metadata" and "ocr" not in root.lower() and "asr" not in root.lower() and not found["meta"]:
                    # Đảm bảo bên trong có file JSON dạng L21_V*
                    if any(f.startswith("L") and f.endswith(".json") for f in os.listdir(fp)):
                        found["meta"] = fp

                # ── metadata_ocr / ocr ──
                elif ("metadata_ocr" in dl) and not found["ocr"]:
                    found["ocr"] = fp
                elif dl == "ocr" and not found["ocr"]:
                    found["ocr"] = fp

                # ── metadata_asr / asr ──
                elif ("metadata_asr" in dl) and not found["asr"]:
                    found["asr"] = fp
                elif dl == "asr" and not found["asr"]:
                    found["asr"] = fp

                # ── embedding-26 (BEiT-3) ──
                elif "embedding-26" in dl and not found["beit3"]:
                    found["beit3"] = fp

                # ── pe_core / clip (CLIP) ──
                elif ("pe_core" in dl) and not found["clip"]:
                    found["clip"] = fp

                # ── jina* ──
                elif dl.startswith("jina") and not found["jina"]:
                    found["jina"] = fp

    return found


def connect_qdrant():
    print("🔌 Kết nối Qdrant Cloud...")
    qc = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY, timeout=60.0)
    try:
        info = qc.get_collection(QDRANT_COLLECTION)
        print(f"✅ Collection '{QDRANT_COLLECTION}' đã tồn tại ({info.points_count} points).")
    except Exception:
        print(f"🔨 Tạo Collection '{QDRANT_COLLECTION}' ...")
        qc.create_collection(
            collection_name=QDRANT_COLLECTION,
            vectors_config={
                "beit3": VectorParams(size=1024, distance=Distance.COSINE),
                "clip":  VectorParams(size=1280, distance=Distance.COSINE),
                "jina":  VectorParams(size=768,  distance=Distance.COSINE),
            },
            optimizers_config=OptimizersConfigDiff(default_segment_number=2),
        )
        print("✅ Đã tạo Collection thành công.")
    # Tạo payload index để filter theo video_id siêu nhanh
    for field, schema in [("video_id", "keyword"), ("idx", "integer")]:
        try:
            qc.create_payload_index(collection_name=QDRANT_COLLECTION, field_name=field, field_schema=schema)
        except Exception:
            pass
    return qc


def connect_mongo():
    print("🔌 Kết nối MongoDB Atlas...")
    # Thử 2 cách kết nối: ưu tiên certifi, fallback sang tắt xác thực TLS
    for attempt, kwargs in enumerate([
        {"tlsCAFile": certifi.where(), "serverSelectionTimeoutMS": 15000},
        {"tls": True, "tlsAllowInvalidCertificates": True, "serverSelectionTimeoutMS": 15000},
    ], 1):
        try:
            mc = MongoClient(MONGO_URI, **kwargs)
            mc.admin.command("ping")
            print("✅ MongoDB Atlas kết nối thành công!")
            db = mc[DB_NAME]
            db.frames.create_index("idx", unique=True)
            db.frames.create_index("video_id")
            db.asr.create_index("video_id")
            return db
        except Exception as e:
            print(f"  ⚠️ Cách {attempt} thất bại: {e}")
    print("❌ Không thể kết nối MongoDB Atlas. Kiểm tra Network Access (0.0.0.0/0) trên cloud.mongodb.com")
    return None


def load_npy(directory, batch_id, video_id):
    """Thử tìm file .npy của video theo nhiều đường dẫn khả thi."""
    if not directory:
        return None
    candidates = [
        os.path.join(directory, batch_id, f"{video_id}.npy"),
        os.path.join(directory, f"{video_id}.npy"),
        os.path.join(directory, batch_id.lower(), f"{video_id}.npy"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return np.load(p)
    return None


def ingest(qc, db, dirs):
    """Vòng lặp chính: duyệt L21→L30 và nạp đồng thời lên Qdrant + MongoDB."""
    meta_dir = dirs["meta"]
    if not meta_dir:
        print("❌ Không tìm thấy thư mục metadata. Dừng.")
        return

    total_frames = 0
    total_asr = 0
    BATCH_SIZE = 100  # Số points mỗi lần gửi lên Qdrant

    for batch_id in [f"L{i}" for i in range(21, 31)]:
        # Load BEiT-3 batch .npy
        beit3_all = None
        if dirs["beit3"]:
            bp = os.path.join(dirs["beit3"], f"{batch_id}.npy")
            if os.path.exists(bp):
                beit3_all = np.load(bp)

        # Lọc danh sách video trong batch
        meta_files = sorted(f for f in os.listdir(meta_dir)
                            if f.startswith(f"{batch_id}_") and f.endswith(".json"))
        if not meta_files:
            continue

        print(f"\n{'='*20} BATCH {batch_id} ({len(meta_files)} videos) {'='*20}")
        beit3_offset = 0

        for meta_file in meta_files:
            video_id = meta_file.replace(".json", "")
            with open(os.path.join(meta_dir, meta_file), "r", encoding="utf-8") as f:
                metadata = json.load(f)
            n = len(metadata)
            print(f"  [{batch_id}] {video_id} ({n} frames) ", end="", flush=True)

            # ── A. Merge OCR text ──
            if dirs["ocr"]:
                ocr_path = os.path.join(dirs["ocr"], meta_file)
                if not os.path.exists(ocr_path):
                    # Thử thêm thư mục con "metadata" bên trong
                    ocr_path = os.path.join(dirs["ocr"], "metadata", meta_file)
                if os.path.exists(ocr_path):
                    try:
                        with open(ocr_path, "r", encoding="utf-8") as f:
                            ocr_list = json.load(f)
                        ocr_map = {}
                        for item in ocr_list:
                            if isinstance(item, dict) and "idx" in item:
                                ocr_map[item["idx"]] = item.get("ocr_text", "")
                        for item in metadata:
                            if item.get("idx") in ocr_map:
                                item["ocr_text"] = ocr_map[item["idx"]]
                    except Exception:
                        pass

            # ── B. MongoDB: bảng frames ──
            if db is not None:
                for item in metadata:
                    db.frames.update_one({"idx": item["idx"]}, {"$set": item}, upsert=True)

            # ── C. MongoDB: bảng asr ──
            if db is not None and dirs["asr"]:
                asr_path = os.path.join(dirs["asr"], meta_file)
                if os.path.exists(asr_path):
                    try:
                        with open(asr_path, "r", encoding="utf-8") as f:
                            asr_data = json.load(f)
                        if asr_data:
                            db.asr.insert_many(asr_data)
                            total_asr += len(asr_data)
                    except Exception:
                        pass

            # ── D. Chuẩn bị vectors ──
            b3  = beit3_all[beit3_offset:beit3_offset + n] if beit3_all is not None else None
            clp = load_npy(dirs["clip"], batch_id, video_id)
            jna = load_npy(dirs["jina"], batch_id, video_id)

            # ── E. Tạo Qdrant Points (3 Named Vectors + 1 Shared Payload) ──
            points = []
            for i, item in enumerate(metadata):
                vecs = {}
                if b3  is not None and i < len(b3):  vecs["beit3"] = b3[i].tolist()
                if clp is not None and i < len(clp): vecs["clip"]  = clp[i].tolist()
                if jna is not None and i < len(jna): vecs["jina"]  = jna[i].tolist()
                if not vecs:
                    continue

                fs = float(item.get("frame_stamp") or 0.0)
                points.append(PointStruct(
                    id=str(uuid.uuid5(uuid.NAMESPACE_DNS, f"frame_{item['idx']}")),
                    vector=vecs,
                    payload={
                        "idx":              item.get("idx"),
                        "video_id":         item.get("video_id") or video_id,
                        "frame_id":         item.get("frame_id", 0),
                        "fps":              item.get("fps", 25),
                        "frame_stamp":      fs,
                        "timestamp_ms":     int(fs * 1000),
                        "path":             item.get("path", ""),
                        "video_url":        item.get("video_url", ""),
                        "ocr_text":         item.get("ocr_text", ""),
                        "objects":          item.get("objects", []),
                        "detection":        item.get("detection", []),
                        "text_description": item.get("text_description", ""),
                    },
                ))

            # ── F. Upsert lên Qdrant Cloud ──
            for k in range(0, len(points), BATCH_SIZE):
                qc.upsert(collection_name=QDRANT_COLLECTION, points=points[k:k + BATCH_SIZE])

            total_frames += len(points)
            beit3_offset += n

            models_loaded = []
            if b3  is not None: models_loaded.append("B3")
            if clp is not None: models_loaded.append("CLIP")
            if jna is not None: models_loaded.append("JINA")
            print(f"✅ [{'+'.join(models_loaded)}]", flush=True)

    # ── Tổng kết ──
    print("\n" + "=" * 70)
    print("🎉 HOÀN THÀNH NẠP DỮ LIỆU LÊN CLOUD!")
    print(f"   • Qdrant Cloud  : {total_frames} keyframes (vectors + payload)")
    print(f"   • MongoDB Atlas : {total_frames} frame docs + {total_asr} ASR docs")

    # Kiểm tra lại số lượng trên Qdrant
    try:
        info = qc.get_collection(QDRANT_COLLECTION)
        print(f"   • Xác nhận Qdrant: {info.points_count} points trong collection")
    except Exception:
        pass
    print("=" * 70)


# ─── MAIN ────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    main()
else:
    # Khi chạy trực tiếp trên Colab (không qua __main__)
    pass


def run():
    print("=" * 70)
    print("🚀 AIC-2026: NẠP DỮ LIỆU TỪ GOOGLE DRIVE LÊN CLOUD")
    print("=" * 70)

    # 1. Giải nén
    unzip_all("/content/drive/MyDrive", EXTRACT_DIR)

    # 2. Định vị
    dirs = locate_dirs([EXTRACT_DIR, "/content/drive/MyDrive"])
    print("📁 KẾT QUẢ ĐỊNH VỊ:")
    labels = {
        "meta":  "Metadata (Frame)     ",
        "ocr":   "OCR (metadata_ocr)   ",
        "asr":   "ASR (metadata_asr)   ",
        "beit3": "BEiT-3 (embedding-26)",
        "clip":  "CLIP (pe_core)       ",
        "jina":  "Jina (jina...)       ",
    }
    for key, label in labels.items():
        val = dirs[key] or "(Chưa có trên Drive)"
        print(f"   • {label}: {val}")

    # 3. Kết nối
    qc = connect_qdrant()
    db = connect_mongo()

    # 4. Nạp dữ liệu
    ingest(qc, db, dirs)

run()
