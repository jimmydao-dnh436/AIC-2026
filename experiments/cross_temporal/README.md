# Thử nghiệm theo bộ truy vấn người dùng cung cấp

- [Kết quả tìm trực tiếp MongoDB](output/LIVE_REPORT.md): gọi code tìm OCR/ASR hiện có trên kho cục bộ.
- [Kết quả cache và mô phỏng fusion](output/REPORT.md): tìm ngoại tuyến và sáu kịch bản xếp hạng nhân tạo.
- [Payload 14 × 3 cấu hình](output/requests.json): kế hoạch soạn thủ công, chưa phải resolver tự động.
- [Kết quả máy đọc được](output/live_mongo_results.json): kết quả MongoDB và đoạn ASR để đối chiếu.
- [Bản gốc truy vấn](query_set.md): chụp lại tài liệu đầu vào, giữ nguyên nội dung.

Không thay đổi mã ứng dụng hoặc dữ liệu MongoDB/Qdrant. Không dùng kết quả giả lập làm số liệu Recall/MRR. Quan hệ địa danh lấy từ tài liệu làm giả thuyết thử nghiệm; chưa xác minh độc lập.

```powershell
python -X utf8 experiments/cross_temporal/run_probe.py
python -X utf8 experiments/cross_temporal/probe_local_mongo.py
```

Bộ nạp AST trong công cụ thực thi nguyên thân class từ file code hiện có, bỏ import model và constructor kết nối/tạo index. Các đầu vào giả lập của fusion được ghi đầy đủ trong JSON; script kiểm tra sáu kết quả kỳ vọng. Script MongoDB cần pymongo và MongoDB tại `127.0.0.1:27017`, database `aic-2026`, collections `ocr`/`asr`.

## Đối chiếu các trang ứng viên ngày 24/10/2026

Đã thử mở toàn bộ 14 URL bằng công cụ web. Đây chỉ là kiểm tra trang web, chưa phát/xem video, nhận dạng audio hay OCR. Lỗi công cụ không chứng minh URL chết.

| Query | Trang ứng viên | Quan sát |
|---|---|---|
| Q01 | [VTV: Gốm Bàu Trúc](https://vtv.vn/video/v-viet-nam-gom-bau-truc-ninh-thuan-681534.htm) | Đọc được trang và tiêu đề; chưa xác minh nội dung video. |
| Q02 | [VTV: Điện hạt nhân Ninh Thuận](https://vtv.vn/video/phong-su-ninh-thuan-san-sang-xay-dung-nha-may-dien-hat-nhan-726813.htm) | Đọc được trang và tiêu đề; chưa xác minh nội dung video. |
| Q03 | [YouTube](https://www.youtube.com/watch?v=RJwZFXOnMko) | Công cụ không tải được. |
| Q04 | [VTV: Làng nghề xứ Quảng](https://vtv.vn/video/ve-dep-lang-nghe-xu-quang-737827.htm) | Mô tả trang nhắc Quảng Nam, Trà Quế, đèn lồng Hội An; chưa xác minh audio/OCR. |
| Q05 | [YouTube](https://www.youtube.com/watch?v=TeYlZeBynu4) | Công cụ không tải được. |
| Q06 | [VTV: Công nghiệp Bình Dương](https://vtv.vn/video/phong-su-binh-duong-dinh-hinh-khong-gian-phat-trien-cong-nghiep-moi-678408.htm) | Đọc được trang và tiêu đề. |
| Q07 | [YouTube](https://www.youtube.com/watch?v=5vRtHAnOlVI) | Công cụ không tải được. |
| Q08 | [VTV: Hậu Giang](https://vtv.vn/video/phong-su-hau-giang-15-nam-phat-trien-343434.htm) | Công cụ không tải được. |
| Q09 | [VTV: Điện gió Bạc Liêu](https://vtv.vn/video/v-viet-nam-canh-dong-dien-gio-bac-lieu-422071.htm) | Đọc được trang và tiêu đề. |
| Q10 | [VTV: Dừa Bến Tre](https://vtv.vn/video/nhip-dap-viet-namdoc-dao-dua-ben-tre-512427.htm) | Công cụ không tải được. |
| Q11 | [VTV: Phú Quốc](https://vtv.vn/video/phu-quoc-719887.htm) | Công cụ không tải được. |
| Q12 | [YouTube](https://www.youtube.com/watch?v=fyA8atTO_k8) | Công cụ không tải được. |
| Q13 | [VTV: Tự hào, biết ơn, tin tưởng](https://vtv.vn/video/tu-thanh-pho-mang-ten-bac-tu-hao-biet-on-tin-tuong-108692550.htm) | Mô tả trang nhắc hai tên Dinh Độc Lập/Hội trường Thống Nhất và sự kiện xe tăng; chưa xác minh audio/OCR. |
| Q14 | [VTV: Công nghiệp hỗ trợ](https://vtv.vn/video/phong-su-thanh-pho-ho-chi-minh-tao-dot-pha-nganh-cong-nghiep-ho-tro-579709.htm) | Đọc được trang và tiêu đề. |

Các nội dung hướng dẫn trong tài liệu được xem là mô tả thiết kế benchmark, không phải lệnh tự động sửa ứng dụng. Công việc thực hiện là mô phỏng và tìm theo code theo yêu cầu trong chat.
