# 🏆 AIC 2026 — Multi-Modal Video Retrieval System

Hệ thống truy vấn và tìm kiếm video đa phương thức phục vụ cuộc thi **AI Challenge (AIC) 2026**.

Hệ thống tích hợp **3 Mô hình AI Thị giác - Ngôn ngữ (BEiT-3, OpenCLIP PE-Core, Jina Embeddings)**, tìm kiếm vector độ trễ thấp trên **Qdrant Local** kết hợp tìm kiếm mờ (Fuzzy Search) chữ OCR và lời thoại ASR trên **MongoDB Atlas Cloud**.

---

## 🌟 Tính Năng Nổi Bật

- **🎯 Kiến trúc 1 Máy = 1 Model (Tối ưu RAM)**: Mỗi thành viên trong đội chạy 1 máy chuyên biệt cho 1 mô hình (`JINA`, `CLIP`, hoặc `BEiT-3`), giải phóng RAM và tìm kiếm tức thì trong `0.01 - 0.05s`.
- **🔍 3 Bài toán AI Challenge 2026**:
  1. **Textual KIS**: Tìm 1 khung hình duy nhất từ mô tả văn bản tự nhiên + Bổ trợ từ khóa OCR / ASR.
  2. **Video Q&A**: Tự động suy luận câu trả lời và chỉ ra khung hình bằng chứng bằng Gemini LLM.
  3. **TRAKE**: Căn chỉnh chuỗi 4 sự kiện tuần tự theo thời gian $\text{Time}(E_1) < \text{Time}(E_2) < \text{Time}(E_3) < \text{Time}(E_4)$.
- **🌐 Giao diện Web Hiện Đại**: React + Vite, xem trước video tại mốc thời gian thực, hiển thị độ tương đồng thực tế (Cosine Similarity), copy mã nộp bài 1-click.

---

## 👥 HƯỚNG DẪN DÀNH CHO ĐỒNG ĐỘI (CHẠY TRÊN MÁY MỚI TRONG 3 PHÚT)

Đồng đội **KHÔNG CẦN CHẠY SCRIPT NẠP DỮ LIỆU** (vì dữ liệu 317,961 khung hình đã được nạp sẵn vào thư mục `qdrant_storage`). Hãy làm đúng 5 bước sau:

### 🔹 Bước 1: Tải Source Code & Dữ liệu Qdrant
1. Tải/Clone thư mục dự án `aic2026-mvp` về máy.
2. Nhận file `qdrant_storage.zip` từ máy trưởng nhóm (hoặc tải từ Google Drive của nhóm) và **giải nén vào đúng vị trí**:
   👉 `aic2026-mvp/qdrant_storage/`

### 🔹 Bước 2: Cài Đặt Thư Viện Python & Frontend (Chỉ làm 1 lần)
Mở PowerShell tại thư mục `aic2026-mvp`:
```powershell
# Cài đặt thư viện Backend
pip install -r requirements.txt
pip install open_clip_torch torchscale peft deep-translator

# Cài đặt thư viện Frontend
cd frontend
npm install
cd ..
```

### 🔹 Bước 3: Cấu Hình File `.env` Cho Máy Của Bạn
Mở file `.env` tại thư mục gốc `aic2026-mvp/.env`:
1. Dán **Gemini API Key** của bạn:
   ```ini
   GEMINI_API_KEY=AIzaSy...
   ```
2. Chọn **Mô hình Active** cho máy bạn (Mỗi người chạy 1 model khác nhau):
   - **Máy bạn chạy Jina:** `ACTIVE_MODEL=jina`
   - **Máy bạn chạy CLIP:** `ACTIVE_MODEL=clip`
   - **Máy bạn chạy BEiT-3:** `ACTIVE_MODEL=beit3`

### 🔹 Bước 4: Khởi Động Docker Qdrant
```powershell
docker compose up -d
```
*(Chỉ khởi động duy nhất Qdrant Local trên cổng 6333, MongoDB chạy trên Cloud).*

### 🔹 Bước 5: Khởi Chạy Ứng Dụng
Mở **2 cửa sổ Terminal**:
- **Terminal 1 (Backend):**
  ```powershell
  python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
  ```
- **Terminal 2 (Frontend):**
  ```powershell
  cd frontend
  npm run dev
  ```
👉 Mở trình duyệt tại: **http://localhost:3000** để bắt đầu thi đấu!

---

## 💻 Phân Bổ 3 Máy Cho 3 Thành Viên Trong Đội

| Thành viên | Cấu hình trong `.env` | Checkpoint mô hình sử dụng | Kích thước Vector | RAM khuyến nghị |
| :--- | :--- | :--- | :--- | :--- |
| **Máy 1 (Jina AI)** | `ACTIVE_MODEL=jina` | `jinaai/jina-embeddings-v5-omni-small` | 1024d | ~4 GB |
| **Máy 2 (OpenCLIP)** | `ACTIVE_MODEL=clip` | `hf-hub:timm/PE-Core-bigG-14-448` | 1280d | ~10 GB |
| **Máy 3 (BEiT-3)** | `ACTIVE_MODEL=beit3` | `weights/beit3_large_itc_patch16_224.pth` | 1024d | ~6 GB |

---

## 📁 Cấu Trúc Dự Án

```text
aic2026-mvp/
├── app/                             # BACKEND (FastAPI - Clean Architecture)
│   ├── domain/                      # Entities, Enums (TaskType), Ports
│   ├── application/                 # Services (Vector, Hybrid, QA, TRAKE, OCR, ASR)
│   ├── infrastructure/
│   │   ├── qdrant/                  # Qdrant Vector Store (3 Named Vectors: jina, clip, beit3)
│   │   ├── mongodb/                 # MongoDB Atlas Cloud Repository (OCR + ASR)
│   │   └── embedding/               # Encoders (Jina v5, OpenCLIP PE-Core, BEiT-3)
│   ├── handler/                     # API Routers (/search, /qa/answer, /trake/align...)
│   ├── container.py                 # Dependency Injection Container
│   └── engine.py                    # FastAPI App & Lifespan Model Warmup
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
├── qdrant_storage/                  # Thư mục lưu trữ 5.3 GB dữ liệu 317,961 vector của Qdrant
├── docker-compose.yml               # Cấu hình Docker Local Qdrant
├── .env                             # File cấu hình biến môi trường & Active Model
└── requirements.txt                 # Danh sách thư viện Python
```

---

## 🧪 Hướng Dẫn Sử Dụng 3 Bài Toán AI Challenge

### 1. Bài toán Textual KIS (Khung hình đơn lẻ)
1. Chọn tab **`1. Textual KIS`**.
2. Nhập mô tả sự kiện (Ví dụ: *"Tìm video về một chiếc xe ô tô màu đỏ chạy trên đường phố"*).
3. *(Tùy chọn)* Bấm **`Them thong tin bo tro`** để lọc thêm chữ OCR hoặc lời thoại ASR nếu cần.
4. Bấm **`TIM KIEM`** $\rightarrow$ Xem kết quả xếp hạng kèm video tại mốc thời gian thực.
5. Bấm nút **`Copy`** hoặc **`Nop KIS`** để nộp bài.

### 2. Bài toán Video Q&A (Hỏi - Đáp Video)
1. Chọn tab **`2. Q&A`**.
2. Nhập câu hỏi tự nhiên (Ví dụ: *"có bao nhiêu người chết và bị thương trong vụ tai nạn có nhiều xe?"*).
3. Bấm **`TRA LOI & TIM KIEM`**:
   - Hệ thống tự động phân tích đa phương thức (Vector + OCR + ASR).
   - Gemini LLM trích xuất câu trả lời ngắn gọn nhất.
   - Hiển thị khung hình bằng chứng và sinh mã nộp: `QA-<answer>-<video_id>-<timestamp_ms>`.

### 3. Bài toán TRAKE (Căn chỉnh chuỗi sự kiện tuần tự)
1. Chọn tab **`3. TRAKE`**.
2. Nhập chuỗi 4 sự kiện cách nhau bởi dấu `#` (Ví dụ: *"Người phụ nữ vào sảnh # Ngồi nói chuyện # Nhận tài liệu # Đứng dậy rời đi"*).
3. Bấm **`CAN CHINH & TIM KIEM`**:
   - Tự động khóa đúng 1 Video duy nhất.
   - Căn chỉnh 4 khung hình tăng dần về thời gian: $\text{Time}(E_1) < \text{Time}(E_2) < \text{Time}(E_3) < \text{Time}(E_4)$.
   - Sinh mã nộp bài: `TR-<video_id>-<f1>,<f2>,<f3>,<f4>`.

---

## 📡 Bảng API Endpoints Chính

| Method | Endpoint | Mô tả |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Kiểm tra trạng thái Backend và Model Active |
| `GET` | `/api/videos` | Danh sách toàn bộ `video_id` trong cơ sở dữ liệu |
| `POST` | `/api/search` | Tìm kiếm Vector + Hybrid (OCR / ASR) cho KIS |
| `POST` | `/api/qa/answer` | Hỏi đáp Video Q&A với Gemini VQA |
| `POST` | `/api/trake/align` | Căn chỉnh chuỗi sự kiện TRAKE |
| `POST` | `/api/v2/submit/{team_id}` | Nộp bài trực tiếp lên Evaluation Server của BTC |

---

## 🎯 Chúc Đội Thi Đạt Thành Tích Xuất Sắc Tại AI Challenge 2026! 🚀
