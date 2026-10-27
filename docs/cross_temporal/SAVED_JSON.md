# Lưu và dùng lại JSON trên web

Khi có kết quả phân giải hợp lệ (từ nút Phân giải trước, tìm kiếm, nạp JSON hoặc chỉnh sửa), giao diện tự lưu sau 500 ms vào `experiments/crossmodal/output` trên máy chạy backend. Tên mặc định là `resolution_<hash>.json`; cùng câu hỏi và nội dung sẽ dùng lại cùng file, không tạo bản trùng.

Trong mục **JSON đã lưu**:

- Nhập tên tùy chọn rồi bấm **Lưu JSON** để tạo bản có tên dễ nhớ. Hệ thống tự thêm `.json`; không ghi đè file khác nội dung.
- Chọn file rồi bấm **Nạp file** để khôi phục câu hỏi, tab KIS/QA và kế hoạch phân giải. Lần tìm tiếp theo dùng kế hoạch này, không cần phân giải LLM lại.
- Bấm **Làm mới** để đọc lại danh sách từ ổ đĩa. File vẫn còn sau khi tải lại trang hoặc khởi động lại backend.

File giữ `visual_context`, `historical_entities`, `resolver_source` ở cấp ngoài cùng để có thể sao chép/import theo định dạng cũ. `_saved` lưu câu hỏi gốc và tab. API key và cấu hình nhà cung cấp không được lưu. File sai định dạng hoặc báo cáo thí nghiệm không xuất hiện trong danh sách.

API: `GET/POST /search/resolutions`, `GET /search/resolutions/{filename}` (cũng có tiền tố `/api`). Lỗi lưu được hiển thị trên web; kết quả tìm kiếm vẫn có thể sử dụng và sao chép thủ công.
