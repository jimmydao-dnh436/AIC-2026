# Hướng dẫn: Vá lại `video_url` bị thiếu cho M10

## Vấn đề

Một số video M10 (`M10_V001` ... `M10_V031`) đang có `video_url` **rỗng** trong payload
Qdrant, nên trên UI KIS/QA/TRAKE các video này hiện **ô xám trắng, không có nút Play**
(khác các video khác như `M07_V029` vốn đã có `video_url` YouTube ngay từ đầu). Metadata
M10 mới (đã bổ sung `video_url`) hiện có sẵn tại:

```
D:\DNH\DATA_BATCH_2\metadata-M10\metadata\M10_V001.json ... M10_V031.json
```

Script `scripts/update_m10_video_url.py` đọc 31 file này và vá lại đúng field
`video_url` vào payload Qdrant đã có sẵn — **không** re-upsert vector, **không** đụng tới
các field khác (`objects`, `ocr_text`, `detection`, ...).

> Mỗi máy trong team chạy Qdrant riêng (local Docker) nên **mỗi máy phải tự chạy script
> này 1 lần** — không phải chạy 1 lần rồi mọi người tự có, vì dữ liệu không đồng bộ qua
> lại giữa các máy.

## Yêu cầu trước khi chạy

1. **Đã pull code mới nhất** (có `scripts/update_m10_video_url.py`):
   ```
   git pull
   ```
2. **Đã có thư mục metadata M10 mới** tại đúng đường dẫn:
   ```
   D:\DNH\DATA_BATCH_2\metadata-M10\metadata\
   ```
   Nếu máy bạn chưa có thư mục này (hoặc `DATA_BATCH_2` nằm ở ổ/đường dẫn khác), hỏi
   ochna để lấy đúng thư mục `metadata-M10` rồi copy vào đúng vị trí `DATA_BATCH_2\`
   của bạn — hoặc chạy script với `--data-dir "<đường-dẫn-thật-của-bạn>"`.
3. **Qdrant (Docker) đang chạy** trên máy bạn:
   ```
   docker compose up -d
   docker ps   # phải thấy container aic2026-qdrant đang "Up"
   ```
4. **Đã cài đủ thư viện** (chỉ cần `qdrant-client` + `python-dotenv`, đã có sẵn trong
   `requirements.txt`):
   ```
   pip install -r requirements.txt
   ```
5. File `.env` của bạn có đúng `QDRANT_URL` (mặc định `http://localhost:6333` — không
   cần sửa gì nếu bạn chạy Qdrant local như bình thường).

## Cách chạy (làm đúng theo thứ tự)

Mở terminal tại thư mục gốc repo (`D:\DNH\aic2026-mvp`):

### Bước 1 — Xem trước (KHÔNG ghi gì cả)

```
python scripts/update_m10_video_url.py --dry-run
```

Script sẽ in ra, với từng video trong 31 video M10: số frame, `video_url` **CŨ** (đọc
từ Qdrant) so với **MỚI** (đọc từ metadata). Đọc kỹ phần này trước khi chạy thật —
nếu thấy dòng `⚠️ video_url CŨ KHÔNG rỗng và KHÁC giá trị mới`, dừng lại và hỏi lại
trong nhóm trước khi ghi đè.

### Bước 2 — Test 1 video trước

```
python scripts/update_m10_video_url.py --video-prefix M10_V004
```

Chạy thật (không có `--dry-run`) nhưng chỉ cho đúng 1 video. Xong bước này, mở lại UI,
tìm `M10_V004` bằng KIS search, xác nhận thumbnail + nút Play đã hiện đúng (xem
"Kiểm tra sau khi chạy" bên dưới) rồi mới chạy tiếp bước 3.

### Bước 3 — Chạy thật toàn bộ 31 video

```
python scripts/update_m10_video_url.py
```

Cuối script sẽ in tổng kết dạng:

```
=== HOÀN TẤT: 31 video xử lý, XXXX point đã update, 0 point không tìm thấy trong Qdrant ===
```

Nếu số "point không tìm thấy trong Qdrant" khác 0, báo lại cho ochna kèm log đầy đủ
(có thể do máy bạn chưa ingest đủ dữ liệu M10 gốc).

## Kiểm tra sau khi chạy

1. Mở web app (`npm run dev` phía frontend nếu chưa chạy).
2. Vào tab KIS, tìm 1 video M10 bất kỳ (vd `M10_V004` frame gần 6954).
3. Xác nhận: thumbnail hiện đúng khung hình (không còn ô xám trắng) **và** nút
   **Play** đã xuất hiện, bấm vào phát đúng video từ đúng mốc thời gian.
4. Nếu vẫn còn ô xám trắng sau khi chạy xong bước 3: kiểm tra lại Qdrant có đang chạy
   đúng collection `aic2026_keyframes` không, và chạy lại
   `python scripts/update_m10_video_url.py --dry-run --video-prefix <video_id>` để xem
   giá trị "CŨ" có thật sự đã đổi hay chưa.

## Lỗi thường gặp

| Lỗi | Nguyên nhân | Cách xử lý |
|---|---|---|
| `ConnectionError` / không kết nối được Qdrant | Docker Qdrant chưa chạy | `docker compose up -d`, đợi vài giây rồi chạy lại |
| `Không tìm thấy file M10_V*.json nào trong ...` | Thiếu thư mục `metadata-M10` hoặc sai đường dẫn | Kiểm tra lại đường dẫn thật trên máy bạn, dùng `--data-dir "<đường dẫn>"` nếu khác mặc định |
| `point_id ... KHÔNG tồn tại trong Qdrant` (nhiều) | Máy bạn có thể chưa ingest đủ M10 gốc (thiếu vector) | Báo lại nhóm, không tự ý chạy lại `ingest_batch2.py` để tránh xáo trộn dữ liệu khác |

## Lưu ý an toàn

- Script **idempotent** — chạy lại nhiều lần không sao (không tạo trùng dữ liệu, chỉ
  ghi lại đúng giá trị `video_url` mới nhất).
- Script **không** xoá hay đụng vào vector, và **không** ảnh hưởng tới các collection
  khác (N/S/L25) — chỉ chạm vào payload của 31 video `M10_V001`–`M10_V031`.
