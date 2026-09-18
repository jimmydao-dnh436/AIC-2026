# 🏆 AIC 2026 — Multi-Modal Video Retrieval System

Hệ thống truy vấn và tìm kiếm video đa phương thức phục vụ cuộc thi **AI Challenge (AIC) 2026**.

Hệ thống tích hợp **3 Mô hình AI Thị giác - Ngôn ngữ (Jina Embeddings v5, OpenCLIP PE-Core, Microsoft BEiT-3)**, tìm kiếm vector độ trễ thấp trên **Qdrant Vector Database** kết hợp tìm kiếm mờ toàn văn (Atlas Search / Fuzzy Full-Text Search) chữ OCR và lời thoại ASR trên **MongoDB Atlas Cloud**.

---

## 🌟 Tính Năng Nổi Bật

- **🎯 Kiến trúc 1 Máy = 1 Model (Tối ưu RAM)**: Mỗi thành viên trong đội chạy 1 máy chuyên biệt cho 1 mô hình (`JINA`, `CLIP`, hoặc `BEiT-3`), giải phóng RAM và phản hồi tìm kiếm trong `< 0.05s`.
- **💾 Lưu Cache Linh Hoạt Tùy Ý**: Tự do cấu hình lưu checkpoint model vào bất kỳ ổ đĩa nào (`D:\`, `E:\` hoặc để trống dùng mặc định hệ điều hành) để không bị đầy ổ C:.
- **⚡ Luồng OCR / ASR Siêu Tốc (Single Roundtrip)**: Tích hợp MongoDB Atlas Search (`ocr_search` & `asr_search`) với Fuzzy typo matching, giảm 50% thời gian chờ mạng.
- **🔍 3 Bài Toán AI Challenge 2026**:
  1. **Textual KIS**: Tìm 1 khung hình chính xác từ mô tả tự nhiên + Bổ trợ ô nhập độc lập OCR / ASR + Hợp nhất RRF Multimodal Fusion.
  2. **Video Q&A**: Truy xuất khung hình bằng chứng (Evidence Frames) + Timestamp $\pm 15$s lời thoại ASR để người dùng nhập đáp án và nộp chuẩn BTC.
  3. **TRAKE**: Căn chỉnh chuỗi sự kiện tuần tự theo thời gian $\text{Time}(E_1) < \text{Time}(E_2) < \dots < \text{Time}(E_N)$ + Trích xuất toàn cảnh dải keyframes $[-15 \dots +15]$ + Scoped OCR/ASR boosting.
- **🌐 Giao diện Web Hiện Đại**: React + Vite + Ant Design, xem video với đầy đủ Video ID, Frame ID, FPS, Timestamp và Quick Copy mã nộp.

---

## ⚙️ CẤU HÌNH BIẾN MÔI TRƯỜNG (`.env`)

Mỗi thành viên tạo file [`.env`](file:///d:/DNH/aic2026-mvp/.env) tại thư mục gốc (có thể copy từ [`.env.example`](file:///d:/DNH/aic2026-mvp/.env.example)) và tùy chỉnh:

```ini
# =============================================================================
# 1. CHỌN MÔ HÌNH CHẠY TRÊN MÁY NÀY (Mỗi máy chọn 1 trong 3):
# =============================================================================
# - "jina"  : Jina Embeddings v5 Omni Small (1024d) — Rất nhẹ (~600MB RAM), hỗ trợ Tiếng Việt trực tiếp.
# - "clip"  : OpenCLIP PE-Core-bigG-14-448 (1280d)  — Rất mạnh về chi tiết thị giác.
# - "beit3" : Microsoft BEiT-3 Large (1024d)        — Đa phương thức tổng quát.
ACTIVE_MODEL=jina

# =============================================================================
# 2. TÙY CHỈNH NƠI LƯU TRỌNG SỐ MODEL (Tùy chọn):
# =============================================================================
# - Nếu muốn lưu sang ổ khác để tránh đầy ổ C: (Ví dụ: D:\DNH\hf_cache hoặc E:\hf_cache)
# - Nếu ĐỂ TRỐNG: Hệ thống tự động lưu vào thư mục mặc định của OS (C:\Users\<Username>\.cache\huggingface)
HF_HOME=D:\DNH\hf_cache
TRANSFORMERS_CACHE=D:\DNH\hf_cache
TORCH_HOME=D:\DNH\torch_cache

# =============================================================================
# 3. CƠ SỞ DỮ LIỆU (DATABASE):
# =============================================================================
QDRANT_URL=http://localhost:6333
MONGODB_URI=mongodb+srv://aic-2026:aic-2026-cluster@cluster0.u2liqid.mongodb.net/aic-2026?retryWrites=true&w=majority&appName=Cluster0
MONGODB_DB=aic-2026

# =============================================================================
# 4. GOOGLE GEMINI API (Tùy chọn):
# =============================================================================
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.7-flash
```

---

## 💻 BẢNG PHÂN BỔ 3 MÁY TRONG ĐỘI HÌNH

| Thành viên | Cấu hình trong `.env` | Tên mô hình AI | Kích thước Vector | Dung lượng RAM khi chạy |
| :--- | :--- | :--- | :--- | :--- |
| **Máy 1 (Bạn An)** | `ACTIVE_MODEL=jina` | `jinaai/jina-embeddings-v5-omni-small` | 1024 chiều | **~600 MB** |
| **Máy 2 (Bạn Bình)** | `ACTIVE_MODEL=clip` | `hf-hub:timm/PE-Core-bigG-14-448` | 1280 chiều | **~1.5 GB** |
| **Máy 3 (Bạn Cường)** | `ACTIVE_MODEL=beit3` | `weights/beit3_large_itc_patch16_224.pth` | 1024 chiều | **~1.8 GB** |

---

## 🚀 HƯỚNG DẪN KHỞI CHẠY HỆ THỐNG ĐẦY ĐỦ TỪ A - Z (2 TERMINAL)

### 📦 Bước 1: Cài đặt thư viện (Chỉ cần làm 1 lần đầu)
Mở PowerShell tại thư mục dự án `D:\DNH\aic2026-mvp`:
```powershell
pip install -r requirements.txt
cd frontend
npm install
cd ..
```

---

### 🗄️ Bước 2: Bật Database Vector Qdrant
```powershell
docker compose up -d qdrant
```
*(Database Qdrant sẽ chạy ngầm và tải 300.000 keyframes vectors từ thư mục `qdrant_storage`)*.

---

### ⚙️ Bước 3: Bật Server Backend FastAPI (Cửa sổ Terminal 1)
Mở cửa sổ **Terminal 1** tại thư mục dự án:
```powershell
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
- Khi khởi động thành công, Backend sẽ hiển thị:
  `✅ Nạp Jina AI Encoder thành công!`
  `Uvicorn running on http://0.0.0.0:8000`
- Swagger API Docs: [http://localhost:8000/docs](http://localhost:8000/docs)

---

### 🌐 Bước 4: Bật Giao Diện Web React Frontend (Cửa sổ Terminal 2)
Mở cửa sổ **Terminal 2** tại thư mục dự án:
```powershell
cd frontend
npm run dev
```
👉 Mở trình duyệt Web (Chrome, Edge) và truy cập:
**[http://localhost:3000](http://localhost:3000)** (hoặc link cổng hiển thị trên Terminal 2).

---

## 🎮 HƯỚNG DẪN SỬ DỤNG 3 TÍNH NĂNG CHÍNH TRÊN WEB

### 🔍 1. Tab KIS (Tìm kiếm khung hình đơn)
1. Gõ mô tả bối cảnh / hành động vào ô tìm kiếm chính (ví dụ: *"tai nạn giao thông xe ô tô"*).
2. *(Tùy chọn)*: Gõ thêm chữ trên màn hình vào ô **OCR** hoặc lời thoại vào ô **ASR** để lọc kết quả.
3. Bấm **Search (🔍)** hoặc nhấn **Enter**.
4. Bấm vào bất kỳ khung hình nào để xem video và bấm nút **Copy KIS Code**.

### ❓ 2. Tab QA (Hỏi đáp video)
1. Nhập câu hỏi vào ô câu hỏi đề bài.
2. Bấm **Search Evidence (Tìm bằng chứng)**: Hệ thống sẽ tìm khung hình bằng chứng và hiển thị kèm **lời thoại ASR trước và sau $\pm 15$ giây**.
3. Nhập câu trả lời ngắn vào ô **Answer** $\rightarrow$ Bấm **Copy QA Code** chuẩn BTC: `QA-<answer>-<video_id>-<timestamp_ms>`.

### ⏱️ 3. Tab TRAKE (Chuỗi sự kiện tuần tự)
1. Nhập các sự kiện theo thứ tự: `E1`, `E2`, `E3`, `E4`...
2. Bấm **Align Events (Căn chỉnh)**: Hệ thống tự động tìm video phù hợp nhất, sắp xếp các frame theo thứ tự thời gian $T(E_1) < T(E_2) < T(E_3)$ và mở rộng timeline $[-15 \dots +15]$ frames để xem toàn cảnh.
3. Bấm **Copy TRAKE Code** để nộp bài.

---

## 🔍 TẠO ATLAS SEARCH INDEX TRÊN MONGODB (TÙY CHỌN NÂNG CAO)

Để kích hoạt tính năng tìm kiếm mờ siêu tốc ($< 10\text{ms}$) và tự sửa lỗi gõ sai chính tả:

Chỉ cần chạy **1 lệnh duy nhất**:
```powershell
python scripts/create_search_indexes.py
```

Hoặc tạo thủ công trên [MongoDB Atlas Console](https://cloud.mongodb.com) $\rightarrow$ **Atlas Search** $\rightarrow$ **Create Index**:
- **Index 1 (`ocr_search`)** trên collection `ocr` (trường `ocr_text`):
  ```json
  { "mappings": { "dynamic": false, "fields": { "ocr_text": { "type": "string" } } } }
  ```
- **Index 2 (`asr_search`)** trên collection `asr` (trường `text`):
  ```json
  { "mappings": { "dynamic": false, "fields": { "text": { "type": "string" } } } }
  ```

---

## 🌐 CHIA SẺ LINK CHO ĐỒNG ĐỘI (CLOUDFLARE TUNNEL)

Khi 1 máy trong nhóm làm Server và muốn chia sẻ link web cho cả đội cùng nộp bài trên laptop/điện thoại:

```powershell
.\cloudflared.exe tunnel --url http://localhost:3000
```
👉 Copy đường link `https://xxx.trycloudflare.com` gửi cho các thành viên trong nhóm để cùng truy cập!
