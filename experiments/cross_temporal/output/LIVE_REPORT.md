# Tìm kiếm trực tiếp MongoDB bằng code của dự án

Kho cục bộ `aic-2026`: 478,666 OCR, 52,998 ASR (estimated_document_count). Chỉ đọc; không gọi constructor tạo index; không sửa DB. Chạy nguyên thân search_ocr/search_asr. Không chạy embedding/Qdrant hay API HTTP.

Số trả về bị giới hạn bởi limit=100 và giới hạn nội bộ của code (50 đoạn ASR, ánh xạ tối đa 30 span). Không phải tổng số bản ghi khớp. `Đúng cụm` kiểm tra nguyên tên trong kết quả, không xác nhận nội dung video liên quan. `Tên+chủ đề` là truy vấn chẩn đoán bổ sung AND hai điều kiện trong cùng đoạn ASR; khác thuật toán tìm kiếm gốc.

| Query | Tên cũ | OCR trả về/đúng cụm | ASR trả về/đúng cụm | Đoạn tên+chủ đề |
|---|---|---:|---:|---:|
| Q01 | Ninh Thuận | 100/100 | 7/2 | 0 |
| Q02 | Ninh Thuận | 100/100 | 7/2 | 0 |
| Q03 | Phú Yên | 100/100 | 8/0 | 3 |
| Q04 | Quảng Nam | 100/100 | 6/1 | 2 |
| Q05 | Bình Phước | 100/100 | 7/0 | 7 |
| Q06 | Bình Dương | 100/100 | 8/6 | 17 |
| Q07 | Vũng Tàu | 100/100 | 8/5 | 9 |
| Q08 | Hậu Giang | 74/74 | 6/2 | 7 |
| Q09 | Bạc Liêu | 100/100 | 7/7 | 1 |
| Q10 | Bến Tre | 100/100 | 8/7 | 1 |
| Q11 | Kiên Giang | 100/100 | 9/3 | 13 |
| Q12 | Sài Gòn | 100/100 | 6/6 | 3 |
| Q13 | Dinh Độc Lập | 0/0 | 6/0 | 1 |
| Q14 | TP.HCM | 100/100 | 12/0 | 0 |

## Các đoạn ứng viên để kiểm tra

Đây là video trong DB hiện có, chưa chứng minh trùng 14 URL công khai của tài liệu. Chỉ là dấu vết ASR, có thể sai nhận dạng hoặc nói về một sự kiện khác. Không gán nhãn positive/ground truth.

### Q01 — Ninh Thuận

Không thấy đồng xuất hiện nguyên tên và từ khóa chủ đề trong cùng đoạn ASR theo điều kiện đã chạy.

### Q02 — Ninh Thuận

Không thấy đồng xuất hiện nguyên tên và từ khóa chủ đề trong cùng đoạn ASR theo điều kiện đã chạy.

### Q03 — Phú Yên

- Video `L22_V003`, **456.0–476.0 s**, frame `11409`, idx `29201`; từ khóa: gành.

> hộ khách qua hai tuần triển khai thực hiện ở trên địa bàn thì lượng khách đến đây tăng so với trước đó và nói chung là các hộ trên tuyến hẻm rất là phấn khởi sáng nay một ngư dân ở phú yên đã ghi lại được hình ảnh hai con cá voi xuất hiện gần gành đá đĩa khiến nhiều người thích thú.

- Video `M05_V028`, **114.0–134.0 s**, frame `None`, idx `None`; từ khóa: gành.

> thác thu mua chế biến thủy sản đặc biệt cơ quan chức năng đã kiểm tra xác minh và xử lý nghiêm các trường hợp sai phạm về a iu iu để quyết tâm cùng cả nước gỡ thẻ vàng của ủy ban châu âu mới đây tại cảng cá đông tác phường phú yên đoàn kiểm tra của bộ nông nghiệp và môi trường cùng các bộ ngành liên quan cũng đã tập trung kiểm tra việc kiểm soát tàu cá ra vào cảng.

- Video `M04_V004`, **304.0–324.0 s**, frame `None`, idx `None`; từ khóa: gành.

> sôi động và hy vọng cho ngành du lịch địa phương sau những ngày giông bão hàng ngàn người dân và du khách đã nô nức đổ về gò thì thùng xã tuy ăn tây tỉnh đắc lắc thuộc tỉnh phú yên trước đây để hoà mình vào không khí rộn ràng của lễ hội đua ngựa truyền thống đây không chỉ là một cuộc tranh tài tốc độ mà còn là màn trình.


### Q04 — Quảng Nam

- Video `L25_V016`, **988.0–1008.0 s**, frame `24953`, idx `1001276`; từ khóa: hội an.

> thì các đô thị khá là lớn như là Đà Nẵng Quy Nhơn Nha Trang Phan Thiết các di sản văn hoá thế giới nổi bật như là phố cổ Hội An di tích Mỹ Sơn của Quảng Nam tạo điều kiện thuận lợi cho việc phát triển du lịch một số hình ảnh giới thiệu cho các em thêm về các điều kiện kinh tế xã hội của duyên hải nam trung bộ.

- Video `S01_V004`, **5282.0–5302.0 s**, frame `None`, idx `None`; từ khóa: hội an.

> quan ti vi sờ pót thì cũng đã có những ờ bạn khán giả thắc mắc về ờ khu vực đã đích đến tại chặng đua ngày hôm nay là công viên hội an chúng ta thường thì nghe địa danh hội an gắn liền với tỉnh quảng nam cũ hay là tỉnh đà nẵng mới sau sáp nhập ờ tuy nhiên đây cũng là một điểm chi tiết rất là thú vị thì công viên hội an.


### Q05 — Bình Phước

- Video `L21_V030`, **456.0–476.0 s**, frame `13727`, idx `25001`; từ khóa: cháy.

> vụ cháy không gây thiệt hại về người tuy nhiên phương tiện cùng các tài sản trên xe bị thiêu rụi hoàn toàn lực lượng chức năng đang phối hợp điều tra làm rõ nguyên nhân vụ cháy tại tỉnh bình phước khoảng 8 giờ 35 phút sáng ngày 29/8 xe tải lưu thông trên đường mai thúc loan hướng từ thành.

- Video `L22_V002`, **874.0–894.0 s**, frame `21873`, idx `28553`; từ khóa: cháy.

> 3 mét vụ việc đang được điều tra làm rõ khoảng 4 giờ sáng nay chiếc xe tải lưu thông trên quốc lộ 14 hướng từ tỉnh Đắk Nông đi thành phố Hồ Chí Minh bất ngờ phát hoảng bốc cháy theo thông tin ban đầu khi xe đến thôn 3 xã Nghĩa Trung huyện Bù Đăng tỉnh Bình Phước thì phía sau thùng xe bất ngờ phát hoảng.

- Video `L22_V005`, **969.0–989.0 s**, frame `29099`, idx `31915`; từ khóa: cháy.

> hay không có người đồng hành và mái cheo giải thưởng cho cuộc thi này là thức ăn cho chó trong một tháng hoặc kỳ nghỉ tại một khách sạn địa phương thông tin cập nhật cho đến thời điểm hiện tại ít nhất hai người tử vong trong vụ cháy nổ nghiêm trọng tại công ty chuyên sản xuất dầu điều tại thị trấn Tân Phú huyện Đồng Phú tỉnh Bình Phước.

- Video `L22_V006`, **874.0–894.0 s**, frame `26402`, idx `32782`; từ khóa: cháy.

> quan đến vụ nổ lò hơi tại công ty e lờ xê búp phơ lâu chuyên sản xuất dầu điều khiến 3 người thương vong tại tỉnh bình phước nguyên nhân ban đầu được xác định là do hạt sỉ lò hơi gây cháy rồi phát đổ lửa lan sang các khu vực xung quanh rồi cháy lớn vụ cháy nổ nghiêm trọng khiến 2 thợ hàn tử vong đó là anh nguyễn văn tú bốn mươi hai tuổi trú.

- Video `L22_V007`, **969.0–989.0 s**, frame `24235`, idx `34030`; từ khóa: cháy.

> tắc đám cháy vụ cháy khiến nhiều tài sản bên trong căn nhà bị thiêu rụi nguyên nhân vụ cháy đang được điều tra làm rõ sáng nay một đám cháy đã gần như thiêu rụi khu nhà xưởng chế biến hạt điều của công ty cổ phần tập đoàn han phi mét việt nam chi nhánh bình phước ở huyện phú riềng tỉnh bình phước vụ


### Q06 — Bình Dương

- Video `L21_V012`, **437.0–457.0 s**, frame `13136`, idx `9380`; từ khóa: công nghiệp.

> chín giờ anh vinh chạy xe máy trên đường huỳnh thị tươi hướng từ khu công nghiệp tân đông hiệp bê ra đường nguyễn thiện minh khai thuộc phường tân bình thành phố dĩ an tỉnh bình dương khi đến đoạn đường cong vinh ôm cua lấn qua trái lao lên vỉa hè tông vào cột điện cú thông mạnh khiến người này bị thương dù được đưa vào bệnh viện cấp cứu nhưng đã tử vong sau đó những tin báo công an thành phố dĩ an đã đến.

- Video `L21_V018`, **19.0–39.0 s**, frame `479`, idx `14545`; từ khóa: sản xuất.

> sở y tế thành phố hồ chí minh triển khai các giải pháp phòng chống bệnh đậu mụn khỉ mùa hè xanh thiện nguyện các bạn trẻ cống hiến và trưởng thành nhanh chóng khống chế được vụ cháy lớn tại công ty sản xuất dược tủ ở bình dương hôm qua 17/8 sở y tế thành.

- Video `L21_V027`, **418.0–438.0 s**, frame `12561`, idx `22376`; từ khóa: sản xuất.

> các lò bánh sẽ tăng cường sản xuất để kịp thời cung ứng cho thị trường ở phần an ninh thực tự tối qua mưa to như tuyến đường ở bến cát bình dương bị ngập nặng vào quốc lộ một a đoạn ở huyện châu thành tiền giang kẹt xe kéo dài vì.

- Video `L22_V008`, **836.0–856.0 s**, frame `20910`, idx `34943`; từ khóa: sản xuất.

> phòng cảnh sát điều tra tội phạm về tham nhũng kinh tế buôn lậu môi trường công an tỉnh bình dương cho biết đang củng cố hồ sơ xử lý vụ việc có dấu hiệu sản xuất buôn bán hàng giả qua công tác kiểm tra trên địa bàn công an phát hiện đối tượng phạm thị lý ba mươi lăm tuổi của tỉnh bình dương đang sau một trăm năm mươi gói bột ngọt có dấu hiệu nghi vấn xâm.

- Video `L22_V028`, **817.0–837.0 s**, frame `24530`, idx `55724`; từ khóa: công nghiệp.

> vụ tai nạn đã được tiếp tục điều tra xử lý, còn tây bình dương khoảng 6 giờ 30 phút sáng nay trên quốc lộ 13 đoạn qua cổng khu công nghiệp mỹ phước 2, một xe dừng nằm đã va chạm với xe container chạy hướng ngược lại đang rẽ trái vào đường tx tai nạn.


### Q07 — Vũng Tàu

- Video `L21_V024`, **190.0–210.0 s**, frame `4784`, idx `19025`; từ khóa: bãi trước.

> đã nhập hàng quá lâu không có nguồn gốc nhằm trục lợi người tiêu dùng nên hết sức cảnh giác với các sản phẩm này tránh tiền mất tật mang những ngày qua người dân tại thành phố vũng tàu liên tục phản ánh tình trạng nước thải xả thẳng ra khu vực biển bãi trước gây ô nhiễm môi trường thời điểm xả thải thường là vào ban đêm hoặc

- Video `L25_V051`, **1444.0–1464.0 s**, frame `36194`, idx `89765`; từ khóa: bờ biển.

> có nhiều ngư trường lớn có bốn ngư trường trọng điểm đó là ngư trường vịnh bắc bộ ngư trường hoàng sa trường sa ngư trường ninh thuận bình thuận bà rịa vũng tàu và ngư trường lớn nhất nước ta đó là ngư trường cà mau kiên giang dọc bờ biển lại có nhiều bãi triều đầm phá rừng ngập mặn diện tích lớn có nhiều sông suối.

- Video `M06_V023`, **266.0–286.0 s**, frame `None`, idx `None`; từ khóa: bãi sau.

> lô giúp nền kinh tế tiếp cận dòng vốn giá rẻ ủy ban nhân dân phường vũng tàu cho biết đã có văn bản báo cáo sở nông nghiệp và môi trường sở khoa học và công nghệ thành phố hồ chí minh về hiện tượng nước chuyển biến đổi chuyển đổi màu ở khu vực bãi sau và phương hướng xử lý vụ việc ghi nhận trong.

- Video `M06_V027`, **1064.0–1084.0 s**, frame `None`, idx `None`; từ khóa: bãi sau.

> bình thứ hai trình bảng xếp hạng tổng sắp qua đó đoạt áo cam từ tay phạm lê xuân lộc hạng ba là tay đua dát pa thơ sừn của sáu hai mươi nông nghiệp vĩnh long ngày mai chặng ba là vòng đua hồ hoàn kiếm hà nội cự ly bốn mươi hai phẩy năm ki lô mét trưa bốn tháng tư khu vực bãi sau phường vũng tàu thành phố hồ chí minh xuất hiện hiện tượng nước biển đổi màu bất thường.

- Video `M07_V025`, **171.0–191.0 s**, frame `None`, idx `None`; từ khóa: bãi tắm.

> ngày năm tháng năm từng mảng lớn rong biển liên tục dạt vào bãi biển bãi sâu dọc đường thùy vân dài khoảng ba ki lô mét thuộc địa bàn phường vũng tàu và tam thắng thành phố hồ chí minh công ty cổ phần dịch vụ môi trường và công trình đô thị vũng tàu đã huy động lực lượng thu gom làm sạch bãi tắm phục vụ du khách theo đơn vị này rong biển chặt dò bãi.


### Q08 — Hậu Giang

- Video `L27_V011`, **437.0–457.0 s**, frame `10943`, idx `269204`; từ khóa: phát triển.

> tạo điểm nhấn phát triển du lịch hậu giang được tản bộ dưới những hàng dầu mát rượi đắm mình trong bầu không khí trong lành mang đến những trải nghiệm mới lạ cho du khách chưa hết đâu nha thảo uyên còn được tự mình bơi xuồng trên các mương dẫn nước xung quanh vườn cây vô cùng thích thú.

- Video `L27_V013`, **247.0–267.0 s**, frame `6186`, idx `270138`; từ khóa: phát triển.

> ưm hái rất nhiều nước nè chua chua ngọt ngọt rất là ngon đậm đà khóm cầu đúc hậu giang đã được cục sở hữu trí tuệ công nhận nhãn hiệu hàng hóa và được sở khoa học công nghệ sở nông nghiệp và phát triển nông thôn tỉnh hỗ trợ nguồn vốn để xây dựng các mô hình sản xuất theo quy trình an toàn vệ sinh thực phẩm.

- Video `L27_V015`, **494.0–514.0 s**, frame `12383`, idx `271454`; từ khóa: phát triển.

> mặc dù em là người con của hậu giang nhưng mà thành thật là từ bé lớn thì em đi học ở thành phố cho nên em cũng không biết nhiều thì khi tìm hiểu thì em thích và về cảnh vật thiên nhiên cũng như văn hoá cho nên là em có những cái mong muốn là phải phát triển khu này và phải lan rộng nó ra cho các bạn mời các bạn đến đây để cùng khám phá trải nghiệm như mình quý vị ơi nếu như chúng ta có thời gian.

- Video `L28_V024`, **285.0–305.0 s**, frame `7154`, idx `287851`; từ khóa: phát triển.

> tận dụng và khai thác những yếu tố thiên thời trị lợi và sông hậu mang đến hậu giang đã phát huy tối đa tiềm năng để phát triển công nghiệp lấy công nghiệp làm bệ đỡ cho nông nghiệp phát triển đòn bẩy để thúc đẩy phát triển kinh tế xã hội ở địa phương đó cũng là một trong những lý do sau hơn 20 năm thành lập.

- Video `L28_V024`, **304.0–324.0 s**, frame `7618`, idx `287865`; từ khóa: hạ tầng.

> 20 năm thành lập Hậu Giang từ một tỉnh thiếu thốn về hạ tầng kỹ thuật nguồn nhân lực đã bứt phá trở thành địa phương có tốc độ tăng trưởng kinh tế đứng thứ hai cả nước theo số liệu thống kê năm 2023 chúng tôi lại tiếp tục xuôi theo dòng Hậu Giang để có thể nhìn rõ những nét đặc trưng của vùng quê mang tên.


### Q09 — Bạc Liêu

- Video `M08_V011`, **209.0–229.0 s**, frame `None`, idx `None`; từ khóa: điện gió.

> sáng ngày hai mươi tháng sáu lễ động thổ dự án nhà máy điện gió nhật bản bạc liêu chính thức diễn ra tại khu vực ven biển xã long điền dự án có công suất thiết kế năm mươi mê ga oát tổng mức đầu tư gần hai ngàn năm trăm tỷ đồng dự án khi đưa vào vận hành sẽ bổ sung nguồn điện sạch cho hệ thống điện quốc gia góp phần bảo đảm an ninh năng lượng giảm phát thải khí nhà kính.


### Q10 — Bến Tre

- Video `L30_V073`, **38.0–58.0 s**, frame `996`, idx `314438`; từ khóa: dừa.

> cũng thiệt may mắn vì tôi chưa từng được tới bến tre bao giờ biết đây là xứ dừa nhưng tôi vẫn không nghĩ là có những dải xanh mướt mắt có những đặc sản ngon lành đến vậy bến tre cho tôi cảm giác yên bình người dân thì hào sảng nhiệt tình cho tôi một cảm giác rất là dễ chịu.


### Q11 — Kiên Giang

- Video `L22_V011`, **437.0–457.0 s**, frame `13142`, idx `37375`; từ khóa: du lịch.

> các bạn thì nơi đây rất là khoáng mát và mát mẻ khung cảnh thì rất là khoang sơn thiên nhiên nó như một dạng du lịch sinh thái sở du lịch kiên giang cho biết các điểm du lịch sinh thái địa phương còn giữ được nét đẹp núi rừng thiên nhiên nên thu hút khách đến chơi đầu năm hai ngàn không trăm hai mươi bốn đến nay kiên giang ước đón hơn

- Video `L22_V017`, **931.0–951.0 s**, frame `23278`, idx `44453`; từ khóa: phú quốc.

> giả mạo giấy tờ đất rồi bán đất để chiếm đoạt hàng tỷ đồng bị cáo bảy mươi tuổi phải nhận bản án nghiêm khắc toà án nhân dân tỉnh kiên giang vừa tuyên phạt trần xuân hồng ngụ xã bãi thơm thành phố phú quốc mười bốn năm tù về tội lừa đảo chiếm đoạt tài sản theo cáo trạng khoảng năm 2014 2015 trần xuân hồng giả mạo chữ viết.

- Video `L25_V007`, **1406.0–1426.0 s**, frame `35397`, idx `72120`; từ khóa: phú quốc.

> unk sơn rồi huyện đảo kiên giang và huyện đảo phú quốc như vậy chúng ta xác định được 12 huyện đảo của nước ta từ bắc vào nam tiếp theo đó chính là về hình thể trang sáu và trang bảy chúng ta có một số nội dung cơ bản thứ nhất đó là chính ra về phân tầng địa hình thì phân tầng địa hình.

- Video `L25_V087`, **1273.0–1293.0 s**, frame `None`, idx `None`; từ khóa: phú quốc.

> hồng huyện đảo cồn cỏ của quảng trị huyện đảo hoàng sa của thành phố đà nẵng huyện đảo lý sơn của tỉnh quảng ngãi huyện đảo trường sa của tỉnh khánh hòa huyện đảo phú quý của tỉnh bình thuận huyện đảo côn đảo của tỉnh bà rịa vũng tàu và huyện đảo kiên hải và phú quốc của tỉnh kiên giang như vậy chúng ta.

- Video `L27_V007`, **95.0–115.0 s**, frame `2388`, idx `266630`; từ khóa: du lịch.

> dân thành hướng mặt ra vịnh biển tây paola chỉ là đô thị loại 3 nhưng hà tiên có vị trí quan trọng trong hệ thống đô thị ven biển nước ta và hệ thống đô thị vùng biên giới việt nam campuchia hà tiên hiện là một trong bốn vùng du lịch thương mại trọng điểm của tỉnh kiên giang đến với hà tiên địa điểm mà như bình cũng như bất kỳ.


### Q12 — Sài Gòn

- Video `L25_V055`, **38.0–58.0 s**, frame `1070`, idx `91038`; từ khóa: 1960, 1975.

> 1960 cho đến cuộc tổng tiến công xuân 1975 để có được thành công như hôm nay tôi đã có những ước mơ và tôi đã hiện thực hóa ước mơ của mình bắt đầu từ trường đại học quốc tế sài gòn ét ai diu đào tạo.

- Video `L25_V064`, **817.0–837.0 s**, frame `None`, idx `None`; từ khóa: 1970.

> về thủ đoạn chúng ta lưu ý một số những thủ đoạn của chiến lược việt nam phái chiến tranh đầu tiên đó là sử dụng quân đội sài gòn để mở rộng chiến tranh xâm lược campuchia vào thời điểm năm 1970 và lào năm 1971 ngoài ra còn có một bước đi về mặt chính trị rất đặc biệt đó là.

- Video `M08_V004`, **380.0–400.0 s**, frame `None`, idx `None`; từ khóa: tư liệu.

> máy ảnh chỉ nghĩ sau cơn mưa thì trời lại sáng thời gian tới dự án khoảnh khắc diệu kỳ dự kiến bao rộng sang âm nhạc hội họa quay phim diễn xuất trong dòng chảy hối hả giữa một đô thị năng động vẫn có những người âm thầm gìn giữ nhiều tư liệu quý về sài gòn thành phố hồ chí minh năm nay.


### Q13 — Dinh Độc Lập

- Video `M10_V013`, **152.0–172.0 s**, frame `None`, idx `None`; từ khóa: tham quan.

> gia trải nghiệm khách tham quan sẽ thông qua một chiếc kính công nghệ vê a quay lại cách đây tám mươi mốt năm ngày hai tháng chín năm một ngàn chín trăm bốn mươi lăm cùng hoa dòng người chờ đợi khoảnh khắc chủ tịch hồ chí minh đọc tuyên ngôn độc lập chương trình ra mắt lần đầu tiên tại hà nội tiếp đó là quảng ninh nghệ an và tại thành phố hồ chí minh dinh độc lập được lựa chọn là.


### Q14 — TP.HCM

Không thấy đồng xuất hiện nguyên tên và từ khóa chủ đề trong cùng đoạn ASR theo điều kiện đã chạy.
## Cách diễn giải

Nhánh MongoDB đang kết nối có thể trả ASR, khác fallback bộ nhớ luôn rỗng. Trong code, fallback regex ASR tách tên thành từ, nối OR, lấy 50 đoạn trước khi xếp hạng; vì vậy truy vấn ‘Bình Dương’ có thể lấy đoạn chứa ‘Bình’ hoặc ‘Dương’ nhưng thiếu toàn bộ tên. Xem cột đúng cụm và JSON để kiểm tra tác động thực tế; không xem mọi kết quả là đúng địa danh.

Chưa có đánh giá visual hay timestamp ground truth của video ứng viên, nên Recall@5/MRR để null. Payload 14×3 nằm trong requests.json; mô phỏng fusion riêng nằm trong REPORT.md.

Chạy lại: `python -X utf8 experiments/cross_temporal/probe_local_mongo.py`.
