# Tìm tỉnh mới trên video mang tên tỉnh cũ

Chế độ mặc định mới của API tìm kiếm KIS/QA và giao diện là `province_expansion`.
Mục tiêu là mở rộng phạm vi tìm kiếm thực tế; chế độ này không còn là bản triển khai nguyên mẫu công thức của paper.

## Cách sử dụng

- Bật **Tìm cả tên tỉnh cũ**, nhập mô tả có tỉnh mới rồi tìm kiếm.
- **Phân giải trước** hiển thị danh sách tên cũ. Với tỉnh trong bảng, không cần API key hoặc gọi LLM.
- Có thể sao chép/nạp lại JSON, thêm hoặc xóa tên. JSON người dùng nạp được tôn trọng, kể cả danh sách rỗng; hệ thống không tự bổ sung lại tên đã xóa.
- Tắt lựa chọn này để tìm theo câu gốc (`original`). Các chế độ `entity_routing` và `global_expansion` vẫn có thể gọi qua API để đối chiếu nghiên cứu.

```json
{
  "query_text": "Tìm cảnh sinh hoạt tại Lâm Đồng",
  "mode": "hybrid",
  "cross_temporal_mode": "province_expansion",
  "skip_llm": true,
  "top_k": 20
}
```

## Thay đổi chính

1. Bảng 23 nhóm tỉnh sau sáp nhập, theo [Nghị quyết 202/2025/QH15 được công bố trên Báo Chính phủ](https://baochinhphu.vn/nghi-quyet-cua-quoc-hoi-ve-sap-xep-don-vi-hanh-chinh-cap-tinh-102250612191145158.htm). Ví dụ Lâm Đồng mở rộng sang Đắk Nông và Bình Thuận. Không cần từ khóa đặc biệt để kích hoạt. Đây là quan hệ địa bàn thành phần, không phải các tỉnh đồng nghĩa hoàn toàn.
2. Giữ câu gốc và ngữ cảnh, đồng thời tạo từng câu thay tên tỉnh riêng biệt. Các hành động/đối tượng vẫn được giữ; không ghép tất cả tên cũ thành một chuỗi. Giới hạn sáu câu visual để kiểm soát chi phí.
3. Hợp nhất theo thứ hạng tốt nhất có trọng số, ưu tiên ngữ cảnh cảnh quay; không cộng phiếu chỉ vì cùng cảnh xuất hiện ở nhiều phiên bản tên.
4. Ngoài nguồn lexical toàn cục, kiểm tra OCR/ASR trực tiếp trên ứng viên visual. Điều này khôi phục bằng chứng bị bỏ qua khi giới hạn lexical toàn cục chỉ lấy các lần xuất hiện đầu của một tên tỉnh phổ biến.
5. ASR có thể hỗ trợ cảnh trong khoảng 12 giây gần đó với trọng số giảm. Response ghi `scope: "nearby"` và `distance_seconds`; UI hiển thị khoảng cách. Không gán địa danh của một bản tin cho toàn bộ video thời sự dài.
6. Loại bớt frame cách nhau dưới sáu giây trong cùng video, giúp danh sách có nhiều cảnh để người dùng kiểm tra. Có thể trả ít hơn Top K nếu ứng viên còn lại không đủ.
7. Cache tối đa 128 embedding truy vấn trong RAM, theo encoder đang dùng. Tìm lại cùng câu hoặc đổi bộ lọc vẫn truy vấn dữ liệu hiện tại nhưng không phải mã hóa lại câu đã có; không lưu API key hay cache kết quả database.
8. Không cộng điểm địa danh cho kiểu nhắc tên so sánh rõ ràng trong OCR/ASR, ví dụ “tại Kiên Giang ... đứng thứ ba ... sau tỉnh Sóc Trăng”. Đây là bộ lọc ngôn ngữ hẹp, chưa phải mô hình xác minh vị trí quay video.

## Giới hạn và tái lập

- Hệ số 0.75/0.95 là trọng số ưu tiên tìm kiếm, không phải xác suất đã hiệu chỉnh về địa danh hay độ đúng của video.
- Tên cũ chỉ mở rộng ứng viên, không đảm bảo đúng sự kiện. Nếu không có OCR/ASR hoặc địa danh chỉ xuất hiện xa cảnh trả về, hệ thống không tự tạo bằng chứng.
- Câu nhiều tỉnh sẽ bị giới hạn số phiên bản visual; nên nhập một địa bàn chính cho mỗi lượt.
- Tìm lexical toàn corpus giới hạn hai tên ưu tiên để kiểm soát thời gian. Mọi tên trong plan vẫn được kiểm tra trên các ứng viên, còn các câu visual thay tên được giới hạn ở sáu phiên bản.
- Truy vấn có niên đại trước sáp nhập không tự áp các địa bàn năm 2025, trừ khi câu có chỉ dẫn về tỉnh mới/hiện nay. Việc này không biến niên đại thành bộ lọc cứng; video hiện đại vẫn có thể xuất hiện.
- Phép thử live: `experiments/cross_temporal/compare_province_expansion.py`; đầu ra `experiments/cross_temporal/output/province_expansion_after.json`. Bộ trước thay đổi được giữ ở `chat_live_2026-10-26.json`.
