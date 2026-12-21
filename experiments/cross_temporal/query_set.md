# Cross-Temporal Video Retrieval: Query Set cho thực nghiệm ACIIDS 2027

**Phiên bản:** 1.0  
**Mục đích:** Xây dựng tập truy vấn pilot để đánh giá cơ chế *entity-aware query routing* cho truy xuất video đa phương thức.  
**Nguồn video dự kiến:** Các video công khai từ VTV, Báo Thanh Niên và YouTube; không sử dụng video của AI Challenge 2026.

> **Lưu ý quan trọng:** Đây là danh sách kịch bản truy vấn và **video ứng viên**, chưa phải ground truth đã được xác minh hoàn toàn. Trước khi đưa vào kết quả paper, cần mở từng video, kiểm tra nội dung thực tế, ghi timestamp đoạn liên quan và xác minh rằng tên gọi/định danh lịch sử xuất hiện trong âm thanh, phụ đề hoặc OCR của chính video. Không xem tên trong tiêu đề trang web là bằng chứng rằng tên đó xuất hiện trong nội dung video.

## 1. Query set

### Q01 — Làng gốm Chăm: Ninh Thuận cũ → Khánh Hòa hiện nay

- **Nhóm:** Văn hóa, làng nghề
- **Loại quan hệ:** Thay đổi địa giới hành chính; không phải hai địa danh đồng nghĩa hoàn toàn.
- **Query:**

  > Tìm phóng sự quay các nghệ nhân Chăm tại một làng gốm ở phía nam tỉnh Khánh Hòa hiện nay, cảnh người thợ tạo hình bình và nồi đất bằng tay, xoay quanh khối đất rồi nung gốm ngoài trời.

- **Video ứng viên:** [V - Việt Nam: Gốm Bàu Trúc - Ninh Thuận — VTV](https://vtv.vn/video/v-viet-nam-gom-bau-truc-ninh-thuan-681534.htm)
- **Bằng chứng cần xác minh:** Tên “Ninh Thuận” trong lời bình, phụ đề hoặc OCR; hình ảnh nghệ nhân làm gốm là bằng chứng thị giác bổ trợ.
- **Ground truth cần ghi:** Video ID/URL, timestamp bắt đầu-kết thúc, đoạn chứa tên địa danh, đoạn chứa cảnh làm gốm.

### Q02 — Dự án điện hạt nhân: Ninh Thuận cũ → Khánh Hòa hiện nay

- **Nhóm:** Thời sự, quy hoạch, năng lượng
- **Loại quan hệ:** Thay đổi địa giới hành chính.
- **Query:**

  > Tìm phóng sự thời sự về công tác chuẩn bị xây dựng nhà máy điện hạt nhân tại khu vực duyên hải phía nam tỉnh Khánh Hòa hiện nay, tập trung vào địa điểm dự kiến xây dựng và hoạt động khảo sát, quy hoạch.

- **Video ứng viên:** [Phóng sự: Ninh Thuận sẵn sàng xây dựng nhà máy điện hạt nhân — VTV](https://vtv.vn/video/phong-su-ninh-thuan-san-sang-xay-dung-nha-may-dien-hat-nhan-726813.htm)
- **Bằng chứng cần xác minh:** “Ninh Thuận” xuất hiện trong ASR/OCR và có cảnh khảo sát hoặc quy hoạch liên quan đến dự án.
- **Lưu ý:** Xác minh nội dung thực tế của video; không chỉ dựa vào metadata trang VTV.

### Q03 — Gành Đá Đĩa: Phú Yên cũ → Đắk Lắk hiện nay

- **Nhóm:** Du lịch, vlog
- **Loại quan hệ:** Thay đổi địa giới hành chính.
- **Query:**

  > Tìm vlog đi dọc bờ biển có các khối đá bazan nhiều cạnh xếp sát nhau như tổ ong, người dẫn ghé một điểm bán hải sản và trải nghiệm bắt hoặc mua ghẹ gần thắng cảnh ven biển thuộc tỉnh Đắk Lắk hiện nay.

- **Video ứng viên:** [Lần Đầu Minh Gặp Ghẹ Khủng 1 Càng | Độc Đáo Kỳ Quan Gành Đá Đĩa Phú Yên — YouTube](https://www.youtube.com/watch?v=RJwZFXOnMko)
- **Bằng chứng cần xác minh:** “Phú Yên” xuất hiện trong lời nói, phụ đề hoặc OCR; hình ảnh Gành Đá Đĩa và hoạt động ven biển là tín hiệu thị giác.
- **Lưu ý:** Chỉ giữ làm query đánh giá chính nếu nội dung video khớp với mô tả và có bằng chứng định danh lịch sử trong video.

### Q04 — Làng nghề Hội An: Quảng Nam cũ → Đà Nẵng hiện nay

- **Nhóm:** Văn hóa, du lịch, làng nghề
- **Loại quan hệ:** Thay đổi địa giới hành chính.
- **Query:**

  > Tìm phóng sự ngắn về làng nghề ven đô có người dân chăm sóc những luống rau xanh và nghệ nhân làm đèn lồng nhiều màu tại khu vực Hội An, thuộc thành phố Đà Nẵng hiện nay.

- **Video ứng viên:** [Vẻ đẹp làng nghề xứ Quảng — VTV](https://vtv.vn/video/ve-dep-lang-nghe-xu-quang-737827.htm)
- **Bằng chứng cần xác minh:** Tên “Quảng Nam” hoặc “xứ Quảng” trong lời bình/phụ đề; cảnh làng rau Trà Quế hoặc làm đèn lồng.
- **Lưu ý:** “Xứ Quảng” là cách gọi văn hóa/địa lý rộng, không tự động được coi là alias chính xác của tỉnh Quảng Nam. Ghi nhận đúng cụm từ thực sự xuất hiện.

### Q05 — Vườn điều cháy: Bình Phước cũ → Đồng Nai hiện nay

- **Nhóm:** Tin tức, điều tra hiện trường
- **Loại quan hệ:** Thay đổi địa giới hành chính.
- **Query:**

  > Tìm bản tin về một người đàn ông vào vườn điều đốt lá và dọn rác, sau đó được phát hiện tử vong gần khu vực vườn điều bị cháy, tại địa bàn tỉnh Đồng Nai hiện nay.

- **Video ứng viên:** [Điều tra vụ người đàn ông tử vong gần vườn điều cháy ở Bình Phước — Báo Thanh Niên, YouTube](https://www.youtube.com/watch?v=TeYlZeBynu4)
- **Bằng chứng cần xác minh:** “Bình Phước” trong lời nói, phụ đề hoặc OCR; cảnh vườn điều/hiện trường liên quan.
- **Lưu ý:** Đây là nội dung tin tức nhạy cảm về tử vong; khi đưa vào benchmark chỉ mô tả sự kiện khách quan, không cần suy diễn nguyên nhân ngoài nội dung video.

### Q06 — Phát triển công nghiệp: Bình Dương cũ → TP.HCM hiện nay

- **Nhóm:** Kinh tế, công nghiệp
- **Loại quan hệ:** Thay đổi địa giới hành chính.
- **Query:**

  > Tìm phóng sự về việc quy hoạch không gian phát triển công nghiệp, mở rộng các nhà máy và khu công nghiệp ở khu vực phía bắc hoặc đông bắc TP.HCM hiện nay.

- **Video ứng viên:** [Phóng sự: Bình Dương định hình không gian phát triển công nghiệp mới — VTV](https://vtv.vn/video/phong-su-binh-duong-dinh-hinh-khong-gian-phat-trien-cong-nghiep-moi-678408.htm)
- **Bằng chứng cần xác minh:** “Bình Dương” trong lời bình/phụ đề hoặc OCR; hình ảnh nhà máy, khu công nghiệp hay dây chuyền sản xuất.
- **Lưu ý:** Query cố ý không đưa trực tiếp tên “Bình Dương” để kiểm tra giá trị của entity resolution.

### Q07 — Đời sống ven biển: Bà Rịa–Vũng Tàu cũ → TP.HCM hiện nay

- **Nhóm:** Lifelog, du lịch, đời sống
- **Loại quan hệ:** Thay đổi địa giới hành chính.
- **Query:**

  > Tìm vlog đời sống ghi lại hành trình đi bộ dọc bờ biển, có cảnh các ki-ốt hoặc nhà hàng ven biển, người dân dạo biển và người quay di chuyển giữa các khu vực bãi tắm tại vùng ven biển TP.HCM hiện nay.

- **Video ứng viên:** [Giải tỏa trắng! Bãi Sau Vũng Tàu | Dạo biển Bãi Trước đến Bãi Sau Vũng Tàu — Sunny Doan, YouTube](https://www.youtube.com/watch?v=5vRtHAnOlVI)
- **Bằng chứng cần xác minh:** “Vũng Tàu” hoặc “Bà Rịa–Vũng Tàu” trong âm thanh/OCR; các cảnh di chuyển dọc bờ biển.
- **Lưu ý:** Nếu video không chứa đoạn đi bộ hoặc các đặc trưng mô tả trong query, hãy sửa query hoặc loại video khỏi benchmark.

### Q08 — Phát triển địa phương: Hậu Giang cũ → TP. Cần Thơ hiện nay

- **Nhóm:** Kinh tế, xã hội, thời sự
- **Loại quan hệ:** Thay đổi địa giới hành chính.
- **Query:**

  > Tìm phóng sự tổng kết quá trình thay đổi kinh tế, hạ tầng và đời sống nông thôn trong khoảng 15 năm ở phần địa bàn thuộc thành phố Cần Thơ hiện nay.

- **Video ứng viên:** [Phóng sự: Hậu Giang - 15 năm phát triển — VTV](https://vtv.vn/video/phong-su-hau-giang-15-nam-phat-trien-343434.htm)
- **Bằng chứng cần xác minh:** “Hậu Giang” trong lời bình/phụ đề/OCR; cảnh hạ tầng, sản xuất hoặc đời sống người dân.
- **Lưu ý:** Xác minh liệu nội dung thật sự gắn với địa bàn sau sắp xếp hay chỉ nói chung về tỉnh cũ.

### Q09 — Cánh đồng điện gió: Bạc Liêu cũ → Cà Mau hiện nay

- **Nhóm:** Năng lượng, du lịch, phong cảnh
- **Loại quan hệ:** Thay đổi địa giới hành chính.
- **Query:**

  > Tìm phóng sự phong cảnh ven biển có hàng chục tua-bin gió màu trắng dựng gần mặt nước, các tua-bin trải dài theo bờ biển và có cảnh quan sát từ xa tại khu vực thuộc tỉnh Cà Mau hiện nay.

- **Video ứng viên:** [V - Việt Nam: Cánh đồng điện gió Bạc Liêu — VTV](https://vtv.vn/video/v-viet-nam-canh-dong-dien-gio-bac-lieu-422071.htm)
- **Bằng chứng cần xác minh:** “Bạc Liêu” trong lời bình/phụ đề/OCR và cảnh tua-bin gió ven biển.
- **Lưu ý:** Đây là query thuận lợi cho việc kiểm tra kết hợp semantic visual matching và lexical matching.

### Q10 — Nghề dừa: Bến Tre cũ → Vĩnh Long hiện nay

- **Nhóm:** Nông nghiệp, văn hóa, đời sống
- **Loại quan hệ:** Thay đổi địa giới hành chính.
- **Query:**

  > Tìm phóng sự về đời sống gắn với cây dừa, có cảnh người dân thu hoạch dừa và giới thiệu sản phẩm, vật dụng hoặc nghề truyền thống được tạo ra từ cây dừa ở khu vực thuộc tỉnh Vĩnh Long hiện nay.

- **Video ứng viên:** [Nhịp đập Việt Nam: Độc đáo dừa Bến Tre — VTV](https://vtv.vn/video/nhip-dap-viet-namdoc-dao-dua-ben-tre-512427.htm)
- **Bằng chứng cần xác minh:** “Bến Tre” trong lời bình/phụ đề/OCR; cảnh thu hoạch, chế biến hoặc sản phẩm từ dừa.
- **Lưu ý:** Đảm bảo query dựa trên nội dung clip, không chỉ vào tên của chương trình.

### Q11 — Du lịch đảo: Kiên Giang cũ → An Giang hiện nay

- **Nhóm:** Du lịch, kinh tế
- **Loại quan hệ:** Thay đổi địa giới hành chính.
- **Query:**

  > Tìm bản tin về một hòn đảo thuộc tỉnh An Giang hiện nay có tốc độ tăng trưởng du lịch nhanh, thu hút nhiều khách quốc tế và phát triển hệ thống cơ sở lưu trú, nghỉ dưỡng ven biển.

- **Video ứng viên:** [Phú Quốc là điểm du lịch phát triển nhanh nhất Đông Nam Á — VTV](https://vtv.vn/video/phu-quoc-719887.htm)
- **Bằng chứng cần xác minh:** “Kiên Giang” trong phần thuyết minh/phụ đề/OCR; cảnh khách du lịch, khu nghỉ dưỡng hoặc bãi biển.
- **Lưu ý:** Kiểm tra xem video có nhắc tới tỉnh Kiên Giang hay không; không dùng metadata ngoài video làm bằng chứng lexical retrieval.

### Q12 — Tư liệu đô thị: Sài Gòn / TP.HCM

- **Nhóm:** Tư liệu lưu trữ, đô thị
- **Loại quan hệ:** Định danh lịch sử/biến thể tên gọi; cần xác định theo giai đoạn tư liệu.
- **Query:**

  > Tìm phim tư liệu ghi lại nhịp sống đô thị tại trung tâm TP.HCM trong khoảng thập niên 1960–1970, với đường phố đông xe máy, hàng quán, người đi bộ và mặt tiền cửa hàng.

- **Video ứng viên:** [Video clip Sài Gòn trước 1975 — YouTube](https://www.youtube.com/watch?v=fyA8atTO_k8)
- **Bằng chứng cần xác minh:** “Sài Gòn” thực sự xuất hiện trong ASR, phụ đề hoặc OCR; xác định rõ niên đại và bối cảnh video.
- **Lưu ý quan trọng:** Đây là truy vấn khó và cần kiểm tra kỹ. Chỉ giữ làm positive cross-temporal test nếu bằng chứng định danh lịch sử xuất hiện trong chính nội dung video. Nếu tên chỉ nằm trong tiêu đề YouTube, ghi riêng hoặc loại khỏi đánh giá chính.

### Q13 — Di tích lịch sử: Hội trường Thống Nhất / Dinh Độc Lập

- **Nhóm:** Lịch sử, du lịch
- **Loại quan hệ:** Biến thể định danh/đồng tham chiếu, không phải thay đổi địa giới hành chính.
- **Query:**

  > Tìm phóng sự về khách tham quan chụp ảnh trước cổng chính của một di tích lịch sử ở trung tâm TP.HCM, hiện được gọi là Hội trường Thống Nhất, đồng thời nhắc lại sự kiện xe tăng tiến vào khuôn viên ngày 30 tháng 4 năm 1975.

- **Video ứng viên:** [Từ thành phố mang tên Bác: Tự hào, biết ơn, tin tưởng — VTV](https://vtv.vn/video/tu-thanh-pho-mang-ten-bac-tu-hao-biet-on-tin-tuong-108692550.htm)
- **Bằng chứng cần xác minh:** “Dinh Độc Lập” hoặc “Hội trường Thống Nhất” có xuất hiện trong nội dung âm thanh, phụ đề hay OCR; kiểm tra đúng di tích và sự kiện mô tả.
- **Lưu ý:** Chỉ dùng như query entity resolution nếu video thực sự thể hiện mối liên hệ giữa các tên gọi này.

### Q14 — Query đối chứng: Công nghiệp hỗ trợ tại TP.HCM

- **Nhóm:** Query thông thường, không cần historical-name resolution
- **Loại quan hệ:** Không có entity drift được chủ ý đưa vào query.
- **Query:**

  > Tìm phóng sự về các doanh nghiệp sản xuất linh kiện và phát triển công nghiệp hỗ trợ tại TP.HCM, có cảnh dây chuyền máy móc và kỹ sư hoặc công nhân vận hành thiết bị.

- **Video ứng viên:** [Phóng sự: Thành phố Hồ Chí Minh tạo đột phá ngành công nghiệp hỗ trợ — VTV](https://vtv.vn/video/phong-su-thanh-pho-ho-chi-minh-tao-dot-pha-nganh-cong-nghiep-ho-tro-579709.htm)
- **Mục đích:** Kiểm tra rằng bật resolver không làm giảm chất lượng retrieval đối với query thông thường.
- **Bằng chứng cần xác minh:** Nội dung về công nghiệp hỗ trợ, cảnh dây chuyền và công nhân/kỹ sư.

## 2. Quy trình xác minh trước khi chạy benchmark

Với từng video ứng viên, ghi lại các trường sau:

| Trường | Nội dung cần ghi |
|---|---|
| `query_id` | Q01–Q14 |
| `video_url` | URL video cuối cùng được sử dụng |
| `video_accessible` | Có truy cập và phát được video hay không |
| `content_match` | Nội dung thực tế có khớp mô tả query không |
| `historical_name_in_video` | Tên lịch sử/định danh cũ có thật sự xuất hiện trong audio, subtitle hoặc OCR không |
| `evidence_modality` | ASR, subtitle, OCR, visual hoặc kết hợp |
| `relation_type` | renamed-to, merged-into, split-from, part-of, historical-alias hoặc control |
| `target_start` / `target_end` | Timestamp của đoạn liên quan đã được kiểm tra thủ công |
| `relevant_video_ids` | Toàn bộ video được xác minh là liên quan, không chỉ một video mục tiêu nếu có nhiều kết quả đúng |
| `notes` | Bằng chứng, bất đồng hoặc lý do loại query |

### Quy tắc loại bỏ

1. Nếu URL hỏng, video không truy cập được hoặc clip không khớp mô tả, thay video hoặc loại query.
2. Nếu tên lịch sử chỉ xuất hiện trong tiêu đề/metadata của trang web mà không xuất hiện trong tín hiệu được index, không dùng làm positive example cho lexical routing.
3. Không xem các đơn vị hành chính có quan hệ sáp nhập là các tên đồng nghĩa hoàn toàn. Ghi đúng quan hệ địa lý/hành chính.
4. Đừng chỉ giữ các query mà phương pháp đề xuất thành công. Ghi nhận cả thất bại và trường hợp không có khác biệt giữa các cấu hình.
5. Lưu phiên bản query trước khi chạy đánh giá; mọi chỉnh sửa sau khi xem kết quả cần được ghi lại để tránh vô tình tối ưu theo tập test.

## 3. Thiết kế đánh giá tối thiểu

So sánh tối thiểu ba cấu hình trên cùng tập query và cùng corpus:

1. **Original query:** Không xử lý định danh lịch sử.
2. **Global query expansion:** Thêm định danh lịch sử vào các nhánh truy xuất theo baseline đã định nghĩa.
3. **Entity-aware routing:** Giữ ngữ cảnh sự kiện cho visual retrieval; chuyển định danh lịch sử sang OCR/ASR.

Metric gợi ý: **Recall@5** và **MRR**. Có thể thêm Recall@1 nếu thuận tiện. Báo cáo số truy vấn thực sự được xác minh; liệt kê kết quả theo từng query; trình bày cả trường hợp thất bại. Với chỉ 10–13 query cross-temporal, định vị nghiên cứu là một pilot evaluation và không tuyên bố tính tổng quát hóa rộng.

**Quan trọng:** Các URL ở trên là video ứng viên tìm được từ nguồn công khai, không phải xác nhận rằng video vẫn khả dụng hoặc tất cả bằng chứng cần thiết đã được kiểm tra ở cấp frame/audio. Cần thực hiện bước xác minh thủ công trước khi đưa chúng vào ground truth chính thức của paper.
