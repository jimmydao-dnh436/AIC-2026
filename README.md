# 🏆 AIC 2026 — Multi-Modal Video Retrieval System

Hệ thống truy vấn và tìm kiếm video đa phương thức phục vụ cuộc thi **AI Challenge (AIC) 2026**.

Hệ thống tích hợp **3 Mô hình AI Thị giác - Ngôn ngữ (BEiT-3, OpenCLIP PE-Core, Jina Embeddings)**, tìm kiếm vector độ trễ thấp trên **Qdrant Local** kết hợp tìm kiếm mờ (Fuzzy Search) chữ OCR và lời thoại ASR trên **MongoDB Atlas Cloud**.

---

## 🌟 Tính Năng Nổi Bật

- **🎯 Kiến trúc 1 Máy = 1 Model (Tối ưu RAM)**: Mỗi thành viên trong đội chạy 1 máy chuyên biệt cho 1 mô hình (`JINA`, `CLIP`, hoặc `BEiT-3`), giải phóng RAM và tìm kiếm tức thì trong `0.01 - 0.05s`.
- **🔍 3 Bài toán AI Challenge 2026**:
  1. **Textual KIS**: Tìm 1 khung hình duy nhất từ mô tả văn bản tự nhiên + Bổ trợ từ khóa OCR / ASR.
  2. **Video Q&A**: Tự động trả lời câu hỏi và chỉ ra khung hình bằng chứng bằng Gemini LLM.
  3. **TRAKE**: Căn chỉnh chuỗi 4 sự kiện tuần tự theo thời gian $\text{Time}(E_1) < \text{Time}(E_2) < \text{Time}(E_3) < \text{Time}(E_4)$.
- **🌐 Giao diện Web Hiện Đại**: React + Vite, xem trước video tại mốc thời gian thực, hiển thị độ tương đồng thực tế (Cosine Similarity), copy mã nộp bài 1-click.

---

## 📁 Cấu Trúc Dự Án

```text
aic2026-mvp/
├── app/                             # BACKEND (FastAPI - Clean Architecture)
│   ├── domain/                      # Entities, Enums (TaskType), Ports
│   ├── application/                 # Services (Vector, Hybrid, QA, TRAKE, OCR, ASR)
│   ├── infrastructure/
│   │   ├── qdrant/                  # Qdrant Vector Store (3 Named Vectors)
│   │   ├── mongodb/                 # MongoDB Atlas Repository (OCR + ASR)
│   │   └── embedding/               # Encoders (Jina v5, OpenCLIP PE-Core, BEiT-3)
│   ├── handler/                     # API Routers (/search, /qa/answer, /trake/align...)
│   ├── container.py                 # Dependency Injection Container
│   └── engine.py                    # FastAPI App & Model Lifespan Warmup
│
├── frontend/                        # FRONTEND (React + Vite + Ant Design)
│   ├── src/
│   │   ├── Jobs.jsx                 # Giao diện chính điều khiển 3 bài toán
│   │   ├── api.js                   # Client kết nối Backend & Server chấm thi
│   │   ├── YoutubePlayer.jsx        # Player phát video theo giây chính xác
│   │   ├── AnsboxKIS.jsx            # Modal nộp bài KIS
│   │   ├── AnsboxQA.jsx             # Modal nộp bài Video Q&A
│   │   └── AnsboxTRAKE.jsx          # Modal nộp bài TRAKE
│   └── package.json
│
├── scripts/
│   └── local_ingest.py              # Script nạp toàn bộ dữ liệu vào Qdrant & MongoDB
│
├── docker-compose.yml               # Cấu hình Docker Local Qdrant
├── .env                             # File cấu hình biến môi trường & Active Model
└── requirements.txt                 # Danh sách thư viện Python
```

---

## ⚙️ 1. Cấu Hình Môi Trường (.env)

Tạo hoặc chỉnh sửa file `.env` ở thư mục gốc của dự án:

```ini
# --- 1. Qdrant Local Configuration ---
QDRANT_URL=http://localhost:6333
QDRANT_API_KEY=

# --- 2. MongoDB Atlas Cloud Configuration ---
MONGODB_URI=mongodb+srv://aic-2026:aic-2026-cluster@cluster0.u2liqid.mongodb.net/aic-2026?retryWrites=true&w=majority&appName=Cluster0
MONGODB_DB=aic-2026

# --- 3. Gemini API Key (Dùng cho Video Q&A và Augmentation) ---
GEMINI_API_KEY=AIzaSyAGJ52LJvwSlZqleiAB3Xioz6vjS-Xm6Mc

# --- 4. Active Model (1 Máy = 1 Model) ---
# Chọn 1 trong 3 giá trị: "jina" | "clip" | "beit3"
ACTIVE_MODEL=jina
```

### 💻 Phân Bổ 3 Máy Cho 3 Thành Viên:
| Thành viên | Cấu hình `.env` | Checkpoint mô hình | Kích thước Vector | RAM khuyến nghị |
| :--- | :--- | :--- | :--- | :--- |
| **Máy 1 (Jina AI)** | `ACTIVE_MODEL=jina` | `jinaai/jina-embeddings-v5-omni-small` | 1024d | ~3.5 GB |
| **Máy 2 (OpenCLIP)** | `ACTIVE_MODEL=clip` | `hf-hub:timm/PE-Core-bigG-14-448` | 1280d | ~10 GB |
| **Máy 3 (BEiT-3)** | `ACTIVE_MODEL=beit3` | `weights/beit3_large_itc_patch16_224.pth` | 1024d | ~4.5 GB |

---

## 🚀 2. Hướng Dẫn Cài Đặt & Khởi Động

### Bước 1: Khởi động Qdrant Local (Docker)
```powershell
docker compose up -d qdrant
```
- Truy cập Dashboard Qdrant: 👉 [http://localhost:6333/dashboard](http://localhost:6333/dashboard)

### Bước 2: Cài đặt thư viện Backend
```powershell
pip install -r requirements.txt
pip install open_clip_torch torchscale peft deep-translator
```

### Bước 3: Cài đặt thư viện Frontend
```powershell
cd frontend
npm install
cd ..
```

---

## 🏃 3. Khởi Chạy Ứng Dụng Web

Mở **2 cửa sổ Terminal** tại thư mục dự án `aic2026-mvp`:

### 🔹 Terminal 1: Khởi động Backend FastAPI
```powershell
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
*(Khi khởi động, hệ thống sẽ tự động warm-up mô hình được chỉ định trong `ACTIVE_MODEL` lên RAM).*

### 🔹 Terminal 2: Khởi động Frontend React
```powershell
cd frontend
npm run dev
```

Mở trình duyệt truy cập: 👉 **[http://localhost:3000](http://localhost:3000)** (hoặc `http://localhost:5173`)

---

## 🧪 4. Hướng Dẫn Sử Dụng Chi Tiết 3 Bài Toán

### 🟢 1. Bài toán Textual KIS (Khung hình đơn lẻ)
1. Chọn tab **`1. Textual KIS`**.
2. Nhập mô tả sự kiện (Ví dụ: *"Tìm video về một chiếc xe ô tô màu đỏ chạy trên đường phố"*).
3. *(Tùy chọn)* Bấm **`▶ Thêm thông tin bổ trợ`**:
   - Nhập **Từ khóa OCR** (Chữ xuất hiện trong video, ví dụ: *"CÔNG AN"*, *"HỌP BÁO"*).
   - Nhập **Từ khóa ASR** (Lời thoại người nói, ví dụ: *"sụt lún"*, *"triều cường"*).
4. Bấm **🔎 TÌM KIẾM** $\rightarrow$ Xem kết quả với độ tương đồng Cosine thực tế và xem video tại mốc thời gian chuẩn xác.
5. Bấm nút **`📋 Copy`** hoặc **`📤 Nộp KIS`** để lấy mã nộp bài.

---

### 🟢 2. Bài toán Video Q&A (Hỏi - Đáp Video)
1. Chọn tab **`2. Q&A`**.
2. Nhập câu hỏi (Ví dụ: *"Người phát biểu mặc áo màu gì?"* hoặc *"Biển số xe là bao nhiêu?"*).
3. Bấm **TRẢ LỜI / TÌM KIẾM**:
   - Hệ thống tự động truy vấn Đa phương thức (Vector + OCR + ASR).
   - Gemini LLM trích xuất **câu trả lời ngắn nhất**.
   - Hiển thị **khung hình bằng chứng** và sinh mã nộp: `QA-<answer>-<video_id>-<timestamp_ms>`.

---

### 🟢 3. Bài toán TRAKE (Căn chỉnh chuỗi sự kiện tuần tự)
1. Chọn tab **`3. TRAKE`**.
2. Nhập chuỗi 4 sự kiện của 1 câu chuyện theo thứ tự:
   - **Event 1**: *"Người phụ nữ bước vào sảnh"*
   - **Event 2**: *"Người phụ nữ ngồi xuống bàn và nói chuyện"*
   - **Event 3**: *"Nhân viên mang tài liệu đến"*
   - **Event 4**: *"Mọi người bắt tay và đứng dậy rời đi"*
3. Bấm **CĂN CHỈNH & TÌM KIẾM**:
   - Tự động khóa đúng **1 Video duy nhất**.
   - Căn chỉnh 4 khung hình tăng dần về thời gian: $\text{Time}(E_1) < \text{Time}(E_2) < \text{Time}(E_3) < \text{Time}(E_4)$.
   - Sinh mã nộp bài: `TR-<video_id>-<f1>,<f2>,<f3>,<f4>`.

---

## 🗄️ 5. Quản Lý Dữ Liệu & Nạp Lại Khi Cần

Nếu muốn nạp lại dữ liệu từ đầu từ thư mục chứa các file ZIP:
```powershell
# Nạp toàn bộ kho dữ liệu (Drop collection cũ và nạp mới sạch sẽ)
python scripts/local_ingest.py --zip-dir "D:\DATA-AIC" --drop
```

---

## 📡 6. Bảng API Endpoints Chính

| Method | Endpoint | Mô tả |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Kiểm tra trạng thái Backend và Model Active |
| `GET` | `/api/videos` | Danh sách toàn bộ `video_id` trong cơ sở dữ liệu |
| `POST` | `/api/search` | Tìm kiếm Vector + Hybrid (OCR / ASR) cho KIS |
| `POST` | `/api/qa/answer` | Hỏi đáp Video Q&A với Gemini VQA |
| `POST` | `/api/trake/align` | Căn chỉnh chuỗi sự kiện TRAKE |
| `POST` | `/api/v2/submit/{team_id}` | Nộp bài trực tiếp lên Evaluation Server của BTC |

---

## 🎯 Chúc Đội Thi Đạt Thành Tích Cao Nhất Tại AI Challenge 2026! 🚀
