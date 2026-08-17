# Hướng dẫn chạy project AIC-2026 MVP

## 1. Yêu cầu hệ thống
- Python 3.11+
- Node.js 18+

---

## 2. Cài đặt Thư viện
```bash
pip install -r requirements.txt
cd frontend && npm install
cd ..
```

---

## 3. Cấu hình CSDL Cloud (Qdrant Cloud & MongoDB Atlas)

Mở file `.env` ở thư mục gốc và điền thông tin Cloud của bạn:

```env
# --- 1. Qdrant Cloud ---
# Đăng ký miễn phí tại: https://cloud.qdrant.io
QDRANT_URL=https://your-cluster-id.us-east-1-0.aws.cloud.qdrant.io:6333
QDRANT_API_KEY=your_qdrant_api_key_here

# --- 2. MongoDB Atlas Cloud ---
# Đăng ký miễn phí tại: https://cloud.mongodb.com
MONGODB_URI=mongodb+srv://username:password@cluster0.xxxx.mongodb.net/aic2026?retryWrites=true&w=majority
MONGODB_DB=aic2026

# --- 3. Gemini API Key ---
GEMINI_API_KEY=AIzaSyAGJ52LJvwSlZqleiAB3Xioz6vjS-Xm6Mc
```

*(Ghi chú: Nếu muốn chạy Docker Local thay vì Cloud, giữ nguyên `QDRANT_URL=http://localhost:6333` và `MONGODB_URI=mongodb://localhost:27017` rồi chạy `docker compose up -d mongo qdrant`)*

---

## 4. Nạp Dữ liệu lên Cloud

Sau khi cấu hình file `.env`, chạy script nạp tự động:

```bash
# Nạp toàn bộ dataset (L21 -> L30) lên Cloud:
python scripts/ingest_data.py

# Nạp thử nghiệm 1 batch (ví dụ: batch L21):
python scripts/ingest_data.py --batch L21

# Xóa dữ liệu cũ trên Cloud và nạp lại:
python scripts/ingest_data.py --drop
```

Script sẽ tự động:
1. Đọc dữ liệu từ `D:\DNH\LAB MLIoT\AIC-2026`.
2. Đẩy Vector Named `beit3` (1024d) và `clip` (1280d) lên **Qdrant Cloud**.
3. Đẩy Metadata frames và ASR transcripts lên **MongoDB Atlas Cloud**.

---

## 5. Khởi động Backend
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

---

## 6. Khởi động Frontend
```bash
cd frontend
npm run dev
```
Truy cập giao diện Web: [http://localhost:5173](http://localhost:5173)

---

## 7. Cấu trúc Dữ liệu Nguồn trên máy
- `D:\DNH\LAB MLIoT\AIC-2026\embedding-26/` (BEiT-3 vectors 1024d)
- `D:\DNH\LAB MLIoT\AIC-2026\embeddings\pe_core/` (CLIP vectors 1280d)
- `D:\DNH\LAB MLIoT\AIC-2026\metadata/` (frame metadata JSON)
- `D:\DNH\LAB MLIoT\AIC-2026\ocr\metadata/` (OCR text JSON)
- `D:\DNH\LAB MLIoT\AIC-2026\metadata_asr_clean/` (ASR transcripts JSON)

---

## 8. Danh sách API Endpoints
| Method | Path | Mô tả |
|---|---|---|
| GET | /api/health | Health check hệ thống |
| GET | /api/videos | Danh sách video IDs |
| POST | /api/search | Tìm kiếm chính (Textual KIS / Hybrid) |
| POST | /api/qa/answer | VQA Hỏi đáp tự động trích xuất câu trả lời |
| POST | /api/trake/align | Căn chỉnh chuỗi sự kiện TRAKE |

---

## 9. Xử lý Sự cố Thường gặp
- **Lỗi kết nối Qdrant Cloud**: Kiểm tra lại `QDRANT_URL` và `QDRANT_API_KEY` trong `.env`.
- **Lỗi kết nối MongoDB Atlas**: Kiểm tra xem IP hiện tại của bạn đã được whitelist (`0.0.0.0/0` trong Network Access) trên MongoDB Atlas chưa, và username/password có đúng không.
