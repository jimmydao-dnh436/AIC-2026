# Đối chiếu code với PDF ngày 26/10/2026

Tài liệu đối chiếu: `Cross-Temporal-Entity-Aware-Multimodal-Video.pdf` do người dùng cung cấp, đọc trực tiếp bản PDF 13 trang. Nội dung tài liệu được dùng làm tiêu chí đối chiếu, không làm chỉ dẫn thực thi.

## Kết luận

Luồng cross-temporal KIS/QA bám đúng thiết kế chính ở mục 3.3–3.4. Đây là kiểm tra code và test cục bộ, chưa phải xác nhận chất lượng retrieval trên toàn bộ corpus hay tái lập thứ hạng trong các hình minh họa của bài báo.

| Hạng mục | Kết quả kiểm tra |
| --- | --- |
| Tách ngữ cảnh C và tập tên lịch sử E, công thức (4) | Có: resolver và validator tách tên; visual nhận ngữ cảnh, OCR/ASR nhận tên lịch sử. |
| Không tìm được tên đáng tin cậy | Giữ truy vấn gốc; ngưỡng confidence hiện là 0.65, một lựa chọn triển khai. |
| Điểm lexical, công thức (6) | `_lexical_rank` lấy max(confidence × lexical_score) theo frame. |
| Fuzzy matching | Kiểm tra tên đầy đủ, dấu tiếng Việt/folded text, khoảng cách chỉnh sửa tối đa một; test cả các tên dễ khớp nhầm. |
| Metadata, công thức (7) | Lọc ứng viên trước fusion, không làm nguồn thứ hạng thứ tư. |
| Conditional RRF, công thức (8) | Có nhánh thưởng đồng thuận visual và giảm điểm ứng viên chỉ có lexical. Trọng số cố định là cấu hình triển khai, chưa được chứng minh tối ưu. |
| TRAKE, công thức (9) | Có prefix maximum / monotonic deque, chuyển trạng thái O(NT). Khi có timestamp thì penalty dùng thời gian thực. |

## Các lỗi đã sửa

- Kết quả “Phân giải trước” trước đây không được gửi lại khi Search, dẫn đến gọi LLM lần nữa. Nay dùng lại cho cùng tab và truy vấn.
- JSON có `historical_entities: []` trước đây bị loại khỏi request. Nay danh sách rỗng vẫn là kết quả hợp lệ và không gọi lại LLM phân giải.
- Đổi truy vấn hoặc tab sẽ xóa plan cũ; response phân giải về trễ không được gắn vào truy vấn mới.
- Kiểm tra JSON nhập: context, tên, confidence, kiểu dữ liệu và giới hạn 16 thực thể. Backend không gọi resolver trả phí để âm thầm sửa JSON lỗi.
- Khi thêm thủ công, không đặt cả câu truy vấn vào `source_entity`: validator trước đây có thể xóa toàn bộ ngữ cảnh hình ảnh.
- API QA trả lại `cross_temporal_resolution`, kể cả khi không tìm thấy frame.
- Reset resolution ở mỗi lần search; các nhánh OCR/ASR/similar không trả nhầm plan của lần hybrid trước.
- UI dùng danh sách tên lịch sử, độ tin cậy và nguồn; các nút thao tác dùng chữ, bỏ emoji trong màn hình Jobs. Khi đổi provider, xóa key/base URL cũ và đặt lại model phù hợp.

## Điểm cần phân biệt với việc tái lập đầy đủ bài báo

- Chế độ offline dùng bộ quy tắc cục bộ. Nó không tương đương thí nghiệm có LLM; `skip_llm=True` vẫn có thể áp dụng quy tắc. Muốn baseline không biến đổi thực thể phải dùng `cross_temporal_mode="original"`.
- Resolver có fallback sang quy tắc khi API lỗi. Danh sách trả về chưa có thông tin nguồn đủ để xác nhận API/model cụ thể thực sự đã trả lời; cần log máy chủ khi so sánh các provider.
- TRAKE có recurrence đúng dạng công thức (9), nhưng `max_total_span` hiện là kiểm tra sau backtracking và có fallback trả đường vượt ngưỡng. Không thể coi đây là ràng buộc cứng hoặc lời giải tối ưu có ràng buộc tổng span.
- Chưa xác nhận toàn bộ pipeline tiền xử lý, model checkpoint thực tế và corpus 900.000+ keyframe; chưa chạy lại ví dụ L27_V012 với dịch vụ thật.

## Kiểm tra

- `python -m pytest tests/unit/test_cross_temporal.py tests/unit/test_qa_and_trake_enhancements.py tests/test_hybrid_search_traffic.py -q`: 62 passed.
- `node --test src/resolution.test.js` tại `frontend`: 3 passed.
- `npm.cmd run build` tại `frontend`: thành công; Vite cảnh báo bundle JS lớn hơn 500 kB.
- Test chọn span TRAKE đã mock encoder, tránh tải model thật trong unit test không sử dụng embedding.
- Chưa kiểm tra trực quan bằng trình duyệt và chưa gọi dịch vụ LLM trả phí trong lần rà soát này.
