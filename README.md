# AIC 2026 — Video Retrieval System (Clean Architecture)

Hệ thống truy vấn và tìm kiếm video phục vụ cuộc thi **AI Challenge (AIC) 2026**.
Bao gồm:
- **Backend (FastAPI - Clean Architecture)**: Hỗ trợ tìm kiếm đa phương thức (Textual KIS, Q&A VQA, TRAKE DP Alignment), RRF Fusion đa leg trong Qdrant Vector DB, tích hợp OCR và ASR transcript segments.
- **Frontend (React + Vite)**: Giao diện trực quan, hỗ trợ 4 chế độ tìm kiếm, phát video YouTube theo mốc thời gian và form nộp bài thi AIC (KIS, QA, TRAKE).

---

## Cấu trúc thư mục

```text
aic2026-mvp/
├── app/                             # BACKEND (FastAPI - Clean Architecture)
│   ├── domain/                      # Entities, Enums (TaskType), Ports
│   ├── application/                 # Services (Vector, OCR, ASR, Similar, Hybrid, Reranking), DTOs
│   ├── infrastructure/              # Qdrant Vector Store, MongoDB, Encoders
│   ├── handler/                     # API Routers (/search/text, /search/ocr, /search/asr, /submit...)
│   └── container.py                 # Dependency Injection Container
│
├── frontend/                        # FRONTEND (React + Vite)
│   ├── src/
│   │   ├── api.js                   # Client gọi Backend FastAPI & Evaluation Server
│   │   ├── Jobs.jsx                 # Giao diện chính điều khiển tìm kiếm & duyệt kết quả
│   │   ├── YoutubePlayer.jsx        # Player phát video theo frame_stamp
│   │   ├── AnsboxKIS.jsx            # Form nộp bài thi KIS
│   │   ├── AnsboxQA.jsx             # Form nộp bài thi Q&A
│   │   └── AnsboxTRAKE.jsx          # Form nộp bài thi TRAKE
│   └── package.json
│
├── data/                            # Dữ liệu mẫu (Sample data)
│   ├── sample_keyframes_ocr.json    # Mẫu keyframes kèm OCR text
│   └── sample_asr.json              # Mẫu ASR transcript segments
│
├── scripts/                         # Scripts công cụ & nạp dữ liệu
│   ├── ingest_jina_keyframes.py     # Nạp Jina embeddings (Parquet / JSON) vào Qdrant
│   ├── ingest_asr_segments.py       # Nạp ASR audio segments vào Qdrant
│   ├── bulk_load.py                 # Script nạp tổng hợp
│   └── smoke_test.py                # Test luồng API backend
│
├── Dockerfile
└── docker-compose.yml
```

---

## 1. Định dạng Dữ liệu AIC 2026

Hệ thống hỗ trợ 3 nhánh dữ liệu chuẩn:

### 1.1 Jina Keyframe Embeddings (Image Tower)
- **Model**: `jinaai/jina-embeddings-v5-omni-small` (1024-dim, Cosine Distance, L2-normalized).
- **Định dạng**: Các shard `parts/part-*.parquet` gồm các trường:
  `id` (UUIDv5), `metadata_idx`, `video_id`, `frame_id`, `fps`, `frame_stamp`, `path`, `video_url`, `embedding` (`float32[1024]`).

### 1.2 Metadata Keyframe & OCR (`metadata_ocr`)
- **Định dạng**: File JSON mảng `metadata/<video_id>.json` với field `ocr_text` đã được làm sạch và sửa chính tả.
- **Trường dữ liệu**: `idx`, `video_id`, `frame_id`, `keyframe_order`, `fps`, `frame_stamp`, `path`, `video_url`, `ocr_text`.

### 1.3 ASR Audio Transcript Segments (`metadata_asr`)
- **Định dạng**: File JSON mảng `metadata_asr/<video_id>.json` theo từng đoạn âm thanh (20s/chunk):
- **Trường dữ liệu**: `id` (dải ID riêng), `video_id`, `t_start`, `t_end`, `frame_start`, `frame_end`, `text`.

---

## 2. Hướng dẫn Nạp Dữ liệu vào Database

### 2.1 Khởi động Database (Qdrant & MongoDB)
```bash
# Khởi chạy Qdrant và MongoDB bằng Docker Compose
docker compose up -d qdrant mongodb
```
- **Qdrant Dashboard**: http://localhost:6333/dashboard
- **MongoDB**: `mongodb://localhost:27017`

---

### 2.2 Nạp Keyframes & Jina Embeddings vào Qdrant

#### Cách 1: Nạp từ thư mục Parquet Shards (Batch 1 đầy đủ 317.961 keyframes)
```bash
pip install pyarrow qdrant-client numpy
python scripts/ingest_jina_keyframes.py /path/to/embedding/jina/parts --batch-size 512
```

#### Cách 2: Nạp từ file JSON metadata OCR (hoặc dữ liệu mẫu)
```bash
# Nạp file mẫu kèm sẵn trong repo:
python scripts/ingest_jina_keyframes.py data/sample_keyframes_ocr.json
```

*Script sẽ tự động tạo collection `aic2026_keyframes_jina` (dim=1024, Cosine) và tạo các Payload Indexes: `video_id`, `frame_id`, `idx`, `ocr_text`.*

---

### 2.3 Nạp ASR Audio Segments vào Qdrant

```bash
# Nạp từ thư mục chứa tất cả các file metadata_asr/*.json
python scripts/ingest_asr_segments.py /path/to/metadata_asr/ --use-model

# Hoặc nạp file mẫu ASR:
python scripts/ingest_asr_segments.py data/sample_asr.json
```

*Script sẽ lưu vào collection riêng `aic2026_asr_segments` và tạo index `video_id`, `frame_start`, `frame_end`, `text` để phục vụ ánh xạ thời gian sang keyframe khi search.*

---

### 2.4 (Tuỳ chọn) Nạp vào PostgreSQL + pgvector hoặc Milvus
Nếu nhóm sử dụng PostgreSQL / Milvus, xem mẫu code ingestion chi tiết tại tài liệu [docs/api_reference.md](docs/api_reference.md).

---

## 3. Hướng dẫn Khởi chạy Ứng dụng Web

### Cách A: Chạy toàn bộ bằng Docker Compose (Khuyến nghị)

```bash
docker compose up -d --build
```
- **Frontend Web UI**: **http://localhost:3000**
- **FastAPI Swagger Docs**: **http://localhost:8000/docs**
- **Qdrant Dashboard**: **http://localhost:6333/dashboard**

---

### Cách B: Chạy thủ công từng phần (Development Mode)

#### Bước 1: Chạy Qdrant & MongoDB
```bash
docker compose up -d qdrant mongodb
```

#### Bước 2: Chạy Backend (FastAPI)
```bash
# Tạo môi trường ảo & cài đặt thư viện
python -m venv .venv
# Trên Windows:
.venv\Scripts\activate
# Trên Linux/macOS: source .venv/bin/activate

pip install -r requirements.txt

# Khởi chạy FastAPI Server
python -m app.main
# Hoặc: uvicorn app.engine:create_app --factory --host 0.0.0.0 --port 8000 --reload
```
API Backend sẽ chạy tại: **http://localhost:8000** (Kiểm tra Swagger UI tại: **http://localhost:8000/docs**).

#### Bước 3: Chạy Frontend (React + Vite)
Mở một terminal mới:
```bash
cd frontend
npm install

# Khởi chạy Vite Dev Server
npm run dev
```
Truy cập UI tại: **http://localhost:3000**.

---

## 4. Pipeline Tìm kiếm & Tính năng Chính

1. **Textual KIS**:
   - Query Augmentation (bọc template + song ngữ VI/EN + HyDE).
   - Truy vấn Vector Jina + Full-text OCR + ASR segments projection.
   - Hợp nhất bằng RRF (Reciprocal Rank Fusion) và nhóm theo `video_id`.
2. **Q&A (VQA)**:
   - Định vị khoảnh khắc qua Textual KIS.
   - Trích xuất chữ qua OCR hoặc sinh câu trả lời ngắn qua VQA.
3. **TRAKE (Sequence Event Alignment)**:
   - Tầng 1: Chọn video ứng viên qua thuật toán Dynamic Programming (DP) đơn điệu.
   - Tầng 2: Định vị chuỗi frame thỏa mãn thứ tự thời gian (`frame_id > prev`).
   - Tầng 3: Tinh chỉnh bắt cửa sổ < 10 frame gốc.

---

## 5. Chạy Smoke Test kiểm tra hệ thống

```bash
python scripts/smoke_test.py
```
