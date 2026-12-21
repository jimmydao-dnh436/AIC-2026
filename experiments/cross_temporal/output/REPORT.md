# Kết quả mô phỏng và tìm kiếm cross-temporal theo code hiện có

Chạy ngoại tuyến trên cache thật; dùng nguyên thân hàm MongoMetadataRepository và HybridSearchService. Bộ nạp AST chỉ bỏ import/khởi tạo model và kết nối database. Không chạy embedding Jina/CLIP/BEiT3, Atlas Search hay API HTTP.

Corpus kiểm tra: **26,565 keyframe, 29 video, 1,693 đoạn ASR**. Keyframe có ocr_text: **25,648**.

Các video cache chỉ dùng chẩn đoán code; không được đưa vào benchmark video công khai trong tài liệu. Tên cũ–mới lấy từ giả thuyết của tài liệu, chưa xây resolver tự động hay xác minh quan hệ hành chính độc lập.

## Tìm kiếm thực tế trong cache

`OCR code`/`ASR code` là số frame do code hiện có trả về khi tìm cụm tên cũ. `ASR thô mới/cũ` là số đoạn chứa nguyên cụm tên, không phải kết quả backend. `Cùng chủ đề` chỉ là đồng xuất hiện từ khóa trong cùng đoạn ASR, chưa xác minh hình ảnh. Không chuẩn hóa dấu/viết tắt; TP.HCM có thể khác ‘thành phố hồ chí minh’.

| Query | Tên cũ/định danh | OCR code | ASR code | ASR thô mới/cũ | Cùng chủ đề tên cũ | URL ứng viên trong cache |
|---|---|---:|---:|---:|---:|---|
| Q01 | Ninh Thuận | 60 | 0 | 8/10 | 0 | Không thấy |
| Q02 | Ninh Thuận | 60 | 0 | 8/10 | 0 | Không thấy |
| Q03 | Phú Yên | 56 | 0 | 2/2 | 0 | Không thấy |
| Q04 | Quảng Nam | 103 | 0 | 13/5 | 0 | Không thấy |
| Q05 | Bình Phước | 142 | 0 | 31/6 | 1 | Không thấy |
| Q06 | Bình Dương | 298 | 0 | 0/37 | 3 | Không thấy |
| Q07 | Vũng Tàu | 339 | 0 | 0/11 | 1 | Không thấy |
| Q08 | Hậu Giang | 20 | 0 | 12/5 | 0 | Không thấy |
| Q09 | Bạc Liêu | 176 | 0 | 10/5 | 0 | Không thấy |
| Q10 | Bến Tre | 79 | 0 | 3/7 | 0 | Không thấy |
| Q11 | Kiên Giang | 126 | 0 | 11/4 | 0 | Không thấy |
| Q12 | Sài Gòn | 71 | 0 | 0/9 | 0 | Không thấy |
| Q13 | Dinh Độc Lập | 0 | 0 | 0/0 | 0 | Không thấy |
| Q14 | TP.HCM | 2491 | 0 | 0/0 | 0 | Không thấy |

## Dẫn chứng ASR tìm được

Các mốc dưới đây thuộc cache của dự án, không phải timestamp của 14 URL trong tài liệu. Đoạn chép ASR có thể nhận dạng sai. Link video và frame chỉ là điểm bắt đầu kiểm tra.

### Q01 — Ninh Thuận

Video `L21_V008`, 361.0–381.0 giây; frame `9205`, idx `5440`. Từ khóa chủ đề: không có. [Mở video](https://youtube.com/watch?v=VfiS267Cq8Q)

> núi chúa thuộc khu dự trữ sinh quyển thế giới núi chúa tỉnh ninh thuận là một trong những điểm đến hấp dẫn của việt nam không chỉ bởi vẻ đẹp hoang sơ mà còn bởi sự đa dạng sinh học phong phú đặc biệt là quần thể rùa biển quý hiếm và việc bảo tồn rùa biển tại đây đang được triển khai một cách khoa học và bài bản tham gia chương trình ẵm rùa con ra biển lớn.

### Q02 — Ninh Thuận

Video `L21_V008`, 361.0–381.0 giây; frame `9205`, idx `5440`. Từ khóa chủ đề: không có. [Mở video](https://youtube.com/watch?v=VfiS267Cq8Q)

> núi chúa thuộc khu dự trữ sinh quyển thế giới núi chúa tỉnh ninh thuận là một trong những điểm đến hấp dẫn của việt nam không chỉ bởi vẻ đẹp hoang sơ mà còn bởi sự đa dạng sinh học phong phú đặc biệt là quần thể rùa biển quý hiếm và việc bảo tồn rùa biển tại đây đang được triển khai một cách khoa học và bài bản tham gia chương trình ẵm rùa con ra biển lớn.

### Q03 — Phú Yên

Video `L21_V021`, 342.0–362.0 giây; frame `10262`, idx `16721`. Từ khóa chủ đề: không có. [Mở video](https://youtube.com/watch?v=hTTaBTWWipY)

> thường độ ấm cao tạo điều kiện cho sâu róm sinh trưởng mạnh thúng chai hay còn gọi là thuyền thúng được ngư dân phú yên dùng để đi câu mực hay chở khách du lịch tạo nên một trong những nét đặc trưng của vùng biển này là nghề thúng chai phú mỹ ở xã an dân huyện tuy an cho đến nay vẫn còn giữ cách làm truyền thống từ vật liệu cho đến.

### Q04 — Quảng Nam

Video `L21_V001`, 228.0–248.0 giây; frame `6877`, idx `169`. Từ khóa chủ đề: không có. [Mở video](https://youtube.com/watch?v=Rzpw5WR7nAY)

> hiện tượng ngoạn mục này thu hút nhiều người đến xem hiện tại để đảm bảo an toàn trong lúc chờ xác minh nguyên nhân chính quyền xã đã căng dây cảnh báo nguy hiểm để người dân không đến gần ngày 30/7 bệnh viện trung ương huế cho biết bệnh nhân 43 tuổi ở quảng nam vừa được ghép tim hiện dần hồi phục sức khoẻ.

### Q05 — Bình Phước

Video `L21_V030`, 456.0–476.0 giây; frame `13727`, idx `25001`. Từ khóa chủ đề: cháy. [Mở video](https://youtube.com/watch?v=5HtjWheNDPM)

> vụ cháy không gây thiệt hại về người tuy nhiên phương tiện cùng các tài sản trên xe bị thiêu rụi hoàn toàn lực lượng chức năng đang phối hợp điều tra làm rõ nguyên nhân vụ cháy tại tỉnh bình phước khoảng 8 giờ 35 phút sáng ngày 29/8 xe tải lưu thông trên đường mai thúc loan hướng từ thành.

### Q06 — Bình Dương

Video `L21_V012`, 437.0–457.0 giây; frame `13136`, idx `9380`. Từ khóa chủ đề: công nghiệp. [Mở video](https://youtube.com/watch?v=cwMcSunEakw)

> chín giờ anh vinh chạy xe máy trên đường huỳnh thị tươi hướng từ khu công nghiệp tân đông hiệp bê ra đường nguyễn thiện minh khai thuộc phường tân bình thành phố dĩ an tỉnh bình dương khi đến đoạn đường cong vinh ôm cua lấn qua trái lao lên vỉa hè tông vào cột điện cú thông mạnh khiến người này bị thương dù được đưa vào bệnh viện cấp cứu nhưng đã tử vong sau đó những tin báo công an thành phố dĩ an đã đến.

### Q07 — Vũng Tàu

Video `L21_V024`, 190.0–210.0 giây; frame `4784`, idx `19025`. Từ khóa chủ đề: bãi trước. [Mở video](https://youtube.com/watch?v=wgPPoa7OcmE)

> đã nhập hàng quá lâu không có nguồn gốc nhằm trục lợi người tiêu dùng nên hết sức cảnh giác với các sản phẩm này tránh tiền mất tật mang những ngày qua người dân tại thành phố vũng tàu liên tục phản ánh tình trạng nước thải xả thẳng ra khu vực biển bãi trước gây ô nhiễm môi trường thời điểm xả thải thường là vào ban đêm hoặc

### Q08 — Hậu Giang

Video `L21_V005`, 114.0–134.0 giây; frame `3464`, idx `2912`. Từ khóa chủ đề: không có. [Mở video](https://youtube.com/watch?v=GT5KeMmD5Sw)

> kế hoạch sản xuất mùa vụ đảm bảo cơ cấu giống hợp lý về lâu dài ngày nông nghiệp khuyến khích các doanh nghiệp tích cực tham gia kế hoạch sản xuất một triệu héc ta lúa gạo chất lượng cao phát thải thấp để đáp ứng tốt hơn cho thị trường hè nay tại tỉnh hậu giang có những lớp học tiếng anh miễn phí thu hút đông đảo những đối tượng đặc biệt tham gia đó là các em thiếu nhi đồng bào dân.

### Q09 — Bạc Liêu

Video `L21_V002`, 285.0–305.0 giây; frame `8611`, idx `1304`. Từ khóa chủ đề: không có. [Mở video](https://youtube.com/watch?v=qqC4FLMNLdI)

> mở ra cơ hội lớn cho nông sản việt nam tiếp cận thị trường quốc tế thưa quý vị ngày 18/7 vừa qua tháp cổ vĩnh hưng ở huyện vĩnh lợi tỉnh bạc liêu đã chính thức được công nhận là di tích quốc gia đặc biệt tháp vĩnh hưng có kiến trúc mang dấu ấn cổ xưa còn sót lại khối nền văn hoá ốc eo ở khu vực tây nam bộ trải qua hơn ngàn.

### Q10 — Bến Tre

Video `L21_V015`, 38.0–58.0 giây; frame `1146`, idx `11761`. Từ khóa chủ đề: không có. [Mở video](https://youtube.com/watch?v=4MADNqa2Ihw)

> hoàn thành sớm hơn dự kiến 2 ngày thông tin vừa được bà trần thị kim uyên giám đốc công ty trách nhiệm hữu hạn bê ô tê cầu rạch miễu bến tre xác nhận như vậy trong khung giờ 22 giờ đến 4 giờ sáng ngày 14/8 lệnh cấm xe ô tô qua cầu rạch miễu không còn hiệu lực việc lưu thông qua cầu sẽ diễn ra bình thường.

### Q11 — Kiên Giang

Video `L21_V002`, 494.0–514.0 giây; frame `14863`, idx `1433`. Từ khóa chủ đề: không có. [Mở video](https://youtube.com/watch?v=qqC4FLMNLdI)

> nói chậm khiến ông bê ngã xuống đường bị xe kéo cán tử vong tại chỗ theo nhân chứng ông bê đã điều khiển xe máy rẽ trái nhưng rơi trúng điểm mù của xe đầu kéo nên tài xế không nhìn thấy dẫn tới tai nạn đáng tiếc hiện nguyên nhân vụ việc đang được điều tra xử lý hôm qua chủ ăng ten của đài phát thanh truyền hình tỉnh kiên giang bất.

### Q12 — Sài Gòn

Video `L21_V003`, 19.0–39.0 giây; frame `488`, idx `1937`. Từ khóa chủ đề: không có. [Mở video](https://youtube.com/watch?v=JrDeTiLY0u8)

> Thảo Cầm Viên Sài Gòn làm tiệc thôi nôi cho bé Hà Mã tên Ca ngôi xích đu này có thể ngắm toàn cảnh ba kênh sau khi yêu cầu các hồ thủy điện mở cửa xả lũ vào sáng 2/8 bộ trưởng bộ nông nghiệp và phát triển nông thôn lại.

## Mô phỏng có kiểm soát bằng hàm fusion thật

Các danh sách xếp hạng đầu vào dưới đây được dựng nhân tạo, không phải điểm embedding đã đo. idx=7 là mục tiêu giả lập; idx=9 là frame khác cùng video giả lập. k=5. Bảng này kiểm tra hành vi code, không chứng minh routing tốt hơn global expansion.

| Kịch bản | Top-5 output | Hạng mục tiêu trong Top-5 |
|---|---|---|
| visual_only | [1, 2, 3, 4, 5] | Không vào Top-5 |
| same_frame_ocr_asr | [7, 1, 2, 3, 4] | 1 |
| target_missing_from_visual | [1, 2, 3, 4, 5] | Không vào Top-5 |
| asr_on_different_frame_same_video | [1, 2, 3, 4, 5] | Không vào Top-5 |
| lexical_only | [7] | 1 |
| wrong_lexical_match | [2, 1, 3, 4, 5] | Không vào Top-5 |

## Kết luận từ code và lần chạy

1. `/api/search` nhận `query_text`, `ocr_query`, `asr_query` riêng. Chỉ nhập mô tả chính thì nhánh OCR/ASR không tự được kích hoạt. `parse_query_with_llm` chưa được gọi trong route này và không có quy tắc phân giải tên theo thời gian.
2. `search_asr` trả `[]` ở fallback bộ nhớ; `connect` chỉ đọc frames.json. Ngay cả khi đưa asr.json vào `_memory_asr_store`, tìm ASR vẫn rỗng. Đây là kết quả đã thực thi, không phải thiếu từ khóa trong tất cả dữ liệu.
3. Khi có visual, KIS dùng nền 1.4/(60+r), thưởng OCR 0.8×1.5/(60+r), ASR 0.7×1.2/(60+r), r bắt đầu từ 0. Frame chỉ khớp chữ/lời thoại nhận hệ số 0.35. Vì thế thêm tên cũ chưa bảo đảm cứu được frame không nằm trong visual candidates.
4. Fusion ghép theo cùng idx. Lời nói tên tỉnh ở frame khác cùng video không tự thưởng cho frame hành động. `temporal_fuzzy` giải quyết chuỗi sự kiện; không phải bộ phân giải tên địa danh lịch sử.
5. Chưa có ground truth xác minh và chưa chạy visual retrieval trên 14 video ứng viên; Recall@5/MRR thật để null. Không coi không thấy URL trong cache là video không tồn tại ngoài Internet.

## Payload để chạy với hệ thống đầy đủ

`requests.json` chứa 14 × 3 cấu hình: original, global_expansion, entity_routing. Đây là kế hoạch routing soạn thủ công từ tài liệu. Baseline global_expansion dùng query+định danh cho visual, cùng định danh cho OCR/ASR; routing dùng mô tả cảnh riêng. Q14 giữ nguyên cả ba payload. Không gửi các payload này trong lần chạy ngoại tuyến.

Ví dụ Q01: query_text mô tả nghệ nhân tạo hình/nung gốm; ocr_query và asr_query là ‘Ninh Thuận’; temporal_fuzzy=-1. Cần index chính video công khai, xác minh ASR/OCR và khoảng thời gian, rồi chạy cả ba cấu hình trên cùng corpus trước khi tính metric.

Chạy lại từ thư mục gốc:

```powershell
python -X utf8 experiments/cross_temporal/run_probe.py
```

`results.json` chứa mọi đếm, tối đa 3 dẫn chứng mỗi tên, trace fusion và SHA-256 của code/dữ liệu đầu vào để đối chiếu.
