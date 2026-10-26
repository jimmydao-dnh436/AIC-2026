# Đối chiếu trực tiếp 9 truy vấn — 26/10/2026

## Cách chạy

- Gọi backend đang chạy tại localhost:8000, không dùng mock: 9 lần `/api/search/resolve`, 18 lần `/api/search`; tất cả thành công.
- KIS, model yêu cầu `jina`, Top 20, không blacklist, không lọc video/metadata, không augment.
- So sánh `original` và `entity_routing` cho cùng câu. Chỉ câu vườn trầu có ASR phụ trợ `Cần Thơ`, giống ví dụ paper; các câu khác để trống OCR/ASR.
- Gọi resolver với Gemini 2.5 Flash rồi nạp lại chính JSON trả về cho nhánh routing để tránh phân giải lại. Cả 9 plan trùng hoàn toàn với kết quả quy tắc offline. API không trả nguồn resolver nên không xác nhận được LLM đã thành công hay đã fallback; đây không phải phép đo chất lượng Gemini.
- Xem ảnh storyboard YouTube quanh timestamp của Top 3 mỗi chế độ, đối chiếu OCR/ASR trong response. Storyboard là ảnh xem trước lấy mẫu, không phải giải mã chính xác frame trả về; thời điểm và độ cách mẫu được lưu trong `live_previews/checks.json`. Một số video không có storyboard, một số camera không có URL.

## Kết quả

| Truy vấn | Tắt phân giải: Top 1 | Bật phân giải: Top 1 | Nhận xét từ bằng chứng đã xem |
|---|---|---|---|
| Điện gió Cà Mau | L29_V003 / 734 | L21_V007 / 3726, 124.2s | Ảnh khoảng 125s có tua-bin ngoài biển. Video này từ hạng 15 lên hạng 1, nhưng là frame khác. Top 2 có ASR Bạc Liêu trong tin sạt lở; không coi riêng ASR đó là chứng minh cảnh điện gió. |
| Nghề dừa Vĩnh Long | M01_V014 / 10240 | M01_V014 / 10240, 341.333s | Top 1 giữ nguyên, có vườn dừa/người trong vườn. Top 2 routing có xử lý dừa. Chưa thấy đồ thủ công hoặc xác nhận địa bàn Bến Tre trong bằng chứng trả về. |
| Hội trường Thống Nhất, tư liệu xe tăng | M08_V008 / 689 | L28_V011 / 14262, 570.48s | Frame Top 1 routing từ hạng 6 lên hạng 1 nhưng không có storyboard để xác minh. Baseline là đồ họa tour; ảnh Top 2 routing là khu triển lãm. Chưa chứng minh đủ khách chụp ảnh và xe tăng năm 1975. |
| Đường phố thập niên 1960–1970 | L21_V029 / 2922 | L21_V029 / 2922, 97.4s | Top 1 giống nhau, ảnh khoảng 100s là cảnh đời sống trong bản tin hiện đại. Routing Top 2/3 có OCR ngày 15.Jun 2026. Chưa đáp ứng yêu cầu tư liệu lịch sử. |
| Đèn lồng và luống rau Hội An | M06_V020 / 5470 | L29_V012 / 24150, 966s | Top 1 routing từ hạng 9 lên hạng 1 nhưng ảnh khoảng 970s là cổng trang trí rồng, chưa khớp hai hoạt động. Ảnh Top 2 có làm lồng đèn; chưa có bằng chứng Hội An và chăm rau. |
| Công nhân ở phía bắc/đông bắc TP.HCM | L22_V008 / 1306 | M04_V006 / 3968, 158.72s | Routing Top 1 có công nhân và dây chuyền, sát cảnh mô tả hơn ảnh nhà xưởng baseline. Chưa xác minh Bình Dương; cả Top 20 routing không có OCR/ASR evidence khớp tên. |
| Đi bộ dọc bờ biển TP.HCM | M08_V012 / 36503 | M03_V022 / 24613, 984.52s | Baseline là người dưới nước; ảnh routing có khách trên lối đi sát biển. Hợp một phần cảnh, chưa chứng minh Vũng Tàu. |
| Đi bộ trên đường phố trung tâm TP.HCM | M06_V003 / 2529 | M06_V003 / 2529, 101.16s | Resolver trả danh sách rỗng. Toàn bộ thứ tự 20 frame giống nhau; ảnh có đám đông/người đi bộ. Hành vi đối chứng đạt, chưa xác minh chính xác địa điểm. |
| Vườn trầu Cần Thơ, ví dụ paper | L28_V003 / 10999 | L27_V012 / 2562, 102.48s | Đúng video mục tiêu paper: từ không có trong Top 20 lên Top 1. OCR nhắc Vị Thủy/Hậu Giang, ASR nói làng trầu; ảnh khoảng 100s có vườn trầu và caption địa danh. Khác frame 3948 minh họa trong paper. |

## Kết luận

Câu vườn trầu là bằng chứng rõ nhất cho cơ chế routing ở lần chạy này. Câu điện gió có cải thiện quan sát được ở video/cảnh; câu dừa và nhà máy khớp một phần. Các câu có nhiều hành động, địa điểm cụ thể hoặc niên đại chưa được đảm bảo. Không công bố tỷ lệ chính xác/Recall/MRR cho cả bộ vì tám câu mới chưa có ground truth đầy đủ.

Sáu truy vấn `coconut`, `palace`, `archive`, `hoian`, `factory`, `coast_control` không có OCR/ASR evidence trong toàn bộ Top 20 routing. Do đó không được quy mọi thay đổi thứ hạng cho khớp tên lịch sử: thay đổi mô tả visual cũng có thể thay đổi danh sách.

Thời gian search quan sát được: 5.71–38.08 giây/lần; resolver: 2.77–8.28 giây/lần. Đây là thời gian của một lượt chạy, có ảnh hưởng cache và tải máy, không phải benchmark latency.

## Dữ liệu và cách tái chạy

- [Request/response đầy đủ và truy vấn nguyên văn](chat_live_2026-10-26.json)
- [Bằng chứng ảnh và trạng thái tải từng video](live_previews/checks.json)
- [Ảnh điện gió](live_previews/wind_comparison.jpg)
- [Ảnh vườn trầu](live_previews/betel_paper_comparison.jpg)
- [Ảnh truy vấn niên đại](live_previews/archive_comparison.jpg)
- [Ảnh Hội An](live_previews/hoian_comparison.jpg)

Chạy từ thư mục gốc dự án:

```powershell
python -X utf8 experiments/cross_temporal/compare_live_queries.py
python -X utf8 experiments/cross_temporal/inspect_live_previews.py
```

Script thứ nhất gọi API resolver theo cấu hình máy chủ; có thể phát sinh phí LLM. Script thứ hai chỉ đọc preview công khai, không dùng tiêu đề video thay cho bằng chứng cảnh quay. Không thay đổi database hoặc thuật toán trong lần đối chiếu này.
