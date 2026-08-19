# Hướng Dẫn Sử Dụng Script Đồng Bộ & Cập Nhật Dữ Liệu AIC-2026

Script [`scripts/update_data.py`](file:///d:/DNH/aic2026-mvp/scripts/update_data.py) được xây dựng chuyên biệt để **cập nhật, bổ sung hoặc đồng bộ dữ liệu** (OCR, ASR, Payload Qdrant, Vectors mới) vào hệ thống mà không làm ảnh hưởng đến dữ liệu cũ.

---

## 1. Cập nhật Dữ liệu OCR (Chữ trên Video)
Dùng khi bạn chạy lại mô hình OCR, sửa đổi nội dung OCR hoặc thêm file OCR mới trong `ocr/metadata/`:
```bash
# Cập nhật OCR cho toàn bộ kho dữ liệu (L21 - L30)
python scripts/update_data.py --ocr

# Chỉ cập nhật OCR cho 1 batch cụ thể (ví dụ L25)
python scripts/update_data.py --ocr --batch L25

# Chỉ cập nhật OCR cho 1 video cụ thể (ví dụ L25_V067)
python scripts/update_data.py --ocr --video L25_V067
```
> **Ưu điểm:** Chạy siêu tốc trong vài chục giây vì chỉ cập nhật trường `ocr_text` trong MongoDB và Qdrant Payload, không cần load lại các file vector `.npy` nặng.

---

## 2. Cập nhật Dữ liệu ASR (Lời thoại Video)
Dùng khi có file Whisper ASR mới trong thư mục `metadata_asr_clean/`:
```bash
# Cập nhật toàn bộ lời thoại ASR
python scripts/update_data.py --asr

# Chỉ cập nhật ASR cho 1 batch (ví dụ L21)
python scripts/update_data.py --asr --batch L21

# Chỉ cập nhật ASR cho 1 video (ví dụ L21_V001)
python scripts/update_data.py --asr --video L21_V001
```

---

## 3. Cập nhật Toàn diện / Nạp Batch Mới (Metadata + Vectors + Payload)
Dùng khi có batch video mới (ví dụ BTC cung cấp thêm `L31`, `L32`) hoặc cập nhật lại toàn bộ thông tin:
```bash
# Cập nhật/Nạp toàn diện cho 1 batch mới (ví dụ L31)
python scripts/update_data.py --full --batch L31

# Cập nhật toàn bộ tất cả các batch (với cơ chế Upsert an toàn không lo lỗi trùng key)
python scripts/update_data.py --full
```

---

## 4. Tóm tắt Tham số Dòng Lệnh:
| Tham số | Ý nghĩa |
| :--- | :--- |
| `--ocr` | Chế độ cập nhật dữ liệu OCR text (MongoDB & Qdrant Payload) |
| `--asr` | Chế độ cập nhật dữ liệu ASR lời thoại (MongoDB) |
| `--full` | Chế độ cập nhật toàn diện (Metadata + Vector + Payload) với cơ chế Upsert |
| `--batch <Lxx>` | Giới hạn chỉ cập nhật cho batch cụ thể (ví dụ: `--batch L25`) |
| `--video <Lxx_Vyyy>` | Giới hạn chỉ cập nhật cho 1 video cụ thể (ví dụ: `--video L25_V067`) |
