# Kết luận sau khi chạy và đọc ngữ cảnh

Đã chạy đủ 14 truy vấn địa danh bằng `search_ocr`/`search_asr` của dự án trên MongoDB cục bộ có **478.666 bản ghi OCR và 52.998 đoạn ASR**. Đã chạy thêm sáu kịch bản bằng thân hàm `HybridSearchService.search` hiện có với đầu vào xếp hạng giả lập. Chưa xác nhận được video nào là đáp án đầy đủ cho 14 mô tả của tài liệu.

## Một số kết quả cụ thể

| Query | Dấu vết tìm thấy trong DB | Đánh giá sau khi đọc ASR |
|---|---|---|
| Q03 — Gành Đá Đĩa | `L22_V003`, 456–476 giây | Tin cá voi gần Gành Đá Đĩa; chưa có bằng chứng vlog mua/bắt ghẹ. |
| Q09 — Điện gió | `M08_V011`, 209–229 giây | Lễ động thổ dự án điện gió Bạc Liêu; chưa có bằng chứng cảnh hàng tua-bin đã dựng. Collection OCR không có video ID này nên không ánh xạ được frame. |
| Q10 — Nghề dừa | `L30_V073`, 38–58 giây, frame `996`, idx `314438` | Có “Bến Tre”, “xứ dừa”, nhưng đọc các đoạn lân cận 0–191 giây cho thấy đây là lời kể về chuyến khám bệnh thiện nguyện. Không đủ để chấp nhận là phóng sự nghề dừa. |
| Q13 — Dinh Độc Lập | `M10_V013`, 152–172 giây | Trải nghiệm VR về ngày 2/9/1945; chưa có bằng chứng sự kiện xe tăng 30/4/1975. Collection OCR không có video ID này. |

Các video ID trên thuộc DB dự án, **chưa xác minh trùng URL ứng viên công khai trong tài liệu**. Chỉ đối chiếu transcript lưu trong DB, chưa xem hình ảnh hoặc nghe audio. Những ví dụ này cho thấy khớp tên và chủ đề vẫn có thể là kết quả sai sự kiện.

## Những điểm code đang cản trở tìm đúng

1. **Chưa tự phân giải tên cũ–mới.** `/api/search` nhận riêng `query_text`, `ocr_query`, `asr_query`. Nhập mô tả chứa “Khánh Hòa hiện nay” chưa tự tạo truy vấn “Ninh Thuận”. Hàm `parse_query_with_llm` chưa được nối vào route tìm kiếm này.
2. **ASR regex tìm theo từng từ nối OR, giới hạn 50 trước khi xếp hạng.** Trong lần chạy thật, “Phú Yên” trả 8 frame nhưng 0 đoạn ASR gắn kèm chứa nguyên cụm; “Dinh Độc Lập” trả 6 frame nhưng 0 đoạn gắn kèm chứa nguyên cụm. Đây là số đo khớp chuỗi, chưa phải precision theo nội dung. Cách lấy ứng viên hiện tại dễ bỏ sót tên đầy đủ nằm sâu trong DB.
3. **ASR và OCR chưa phủ cùng tập video.** Đã kiểm tra trực tiếp `ocr.count_documents({video_id: ...})`: cả `M08_V011` và `M10_V013` đều bằng 0. Có transcript phù hợp từ khóa nhưng không có frame trong collection mà hàm ASR dùng để ánh xạ.
4. **ASR fallback trong bộ nhớ luôn rỗng.** Cache có 1.693 đoạn ASR, nhưng `search_asr` trả `[]` khi thiếu kết nối DB; `connect` chỉ nạp frames.json. Điều này khác kết quả chạy MongoDB thật ở trên.
5. **Fusion thưởng theo cùng idx, chưa theo đoạn/video.** Trong mô phỏng, mục tiêu từ hạng visual thứ 7 lên Top-1 khi OCR/ASR cùng khớp frame đó. Khi mục tiêu không có trong danh sách visual, hoặc ASR nằm ở frame khác cùng video, mục tiêu không vào Top-5 trong kịch bản đã dựng. Bật nhánh chữ cũng tăng độ sâu visual lên tối thiểu 120; không được diễn giải đây là cải thiện đo được của model.

Đối với bộ query này, cần kiểm tra đồng thời: tên địa danh đầy đủ, đúng sự kiện/hành động, và sự tương ứng ASR–frame. Chỉ thêm tên cũ chưa giải quyết được cả ba điều kiện.

## Tệp kết quả và phạm vi kiểm chứng

- [Kết quả MongoDB theo từng query](output/LIVE_REPORT.md), [JSON chi tiết](output/live_mongo_results.json).
- [Mô phỏng fusion và kiểm tra cache](output/REPORT.md), [JSON và hash code/dữ liệu](output/results.json).
- [14 × 3 payload](output/requests.json): original, global_expansion, entity_routing, soạn thủ công từ tài liệu; Q14 giữ nguyên ở cả ba cấu hình.
- [Đối chiếu 14 trang nguồn và cách chạy lại](README.md).

Hai script biên dịch thành công; sáu kiểm tra kết quả fusion đạt; kiểm tra đủ 14 kế hoạch truy vấn và Q14 không đổi đạt. Không thay đổi thuật toán ứng dụng trong lần thử nghiệm này. Qdrant HTTP chưa trả phản hồi hợp lệ, nên chưa chạy tìm kiếm embedding/end-to-end. **Recall@5 và MRR thật để null**, vì chưa có corpus công khai và ground truth theo thời gian đã xác minh. Đây là chẩn đoán code và dữ liệu hiện có, chưa phải kết quả đánh giá cho paper.
