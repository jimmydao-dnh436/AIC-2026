# Truy vấn cross-temporal — bản sửa 25/10/2026

Phần truy xuất đã triển khai theo §3.3–3.4 của PDF người dùng cung cấp:

1. Phân giải `q → (C, E)`. Chỉ đưa ngữ cảnh sự kiện `C` vào vector search. Tên lịch sử trong `E` được tìm riêng ở OCR và ASR.
2. Tính `max(confidence × lexical_score)` **cho từng frame, từng nhánh**. Không ghép nhiều tên thành một câu và không lấy confidence cao nhất gán cho mọi kết quả.
3. Tìm nguyên cụm tên, hỗ trợ chữ có/không dấu và tối đa một lỗi ký tự trên cụm tên. Điểm hiện tại: khớp sau chuẩn hóa = 1; một lỗi = 0.8. Đây là lựa chọn triển khai, không phải tham số đã học từ benchmark.
4. Ánh xạ ASR tới các keyframe nằm trong khoảng lời thoại. Dùng `frame_start/frame_end` nếu có; nếu chỉ có giây thì dùng timestamp hoặc FPS thực. Có thể lấy frame từ Qdrant khi Mongo thiếu OCR của video đó. Không thay bằng frame bất kỳ của video.
5. Áp dụng vật thể/detection/traffic như điều kiện bắt buộc trước khi hợp nhất. Traffic không còn là nguồn cộng điểm thứ tư.
6. Hợp nhất bằng conditional RRF (Eq. 8), rank bắt đầu từ 1. Mặc định KIS: `wv=1.2, wo=1, wa=0.8, κ=60, βo=βa=1.2, γ=0.45`. QA: `wv=1, wo=1.4, wa=1.3`. Các hệ số này cần đánh giá bằng dữ liệu có nhãn; paper không cung cấp bộ giá trị tối ưu.

Các kết quả fusion được giữ đúng thứ tự qua bước lấy payload và API. Payload thiếu một phần trong Qdrant được bổ sung từ Mongo. Kết quả trả thêm `ocr_evidence`, `asr_evidence`, `asr_span` để truy nguyên điểm số. Không cộng điểm chỉ vì frame có một đoạn chữ bất kỳ.

## Cách dùng

Khởi động lại backend trong thư mục dự án bằng `run_backend.bat` để nạp mã mới. Backend cổng 8000 đang chạy khi kiểm tra chưa có route mới; các kết quả của phiên backend cũ không kiểm chứng bản sửa.

`POST /api/search` (giao diện hiện có vẫn dùng endpoint này):

```json
{
  "mode": "hybrid",
  "task_type": "kis",
  "query_text": "Tìm cảnh nghệ nhân Chăm làm gốm bằng tay ở phía nam tỉnh Khánh Hòa hiện nay",
  "cross_temporal_mode": "entity_routing",
  "skip_llm": true,
  "top_k": 20
}
```

`skip_llm: true` dùng quy tắc ngữ cảnh cục bộ, không gọi Gemini. API mặc định `skip_llm: false`: thử resolver LLM khi có `GEMINI_API_KEY`, timeout 15 giây; nếu lỗi/thiếu key thì dùng quy tắc cục bộ. Có thể cấu hình model bằng `CROSS_TEMPORAL_MODEL`. Kết quả LLM được kiểm tra schema, loại confidence không hữu hạn/ngoài [0,1]/dưới 0.65. Một đáp án LLM hợp lệ `E=[]` được giữ nguyên, không bị quy tắc ghi đè.

Các quy tắc cục bộ dựa trên **giả thuyết của bộ pilot được cung cấp**, không phải dịch vụ tri thức địa giới hoàn chỉnh. Quan hệ sáp nhập và `part-of` có hướng; không coi tên tỉnh mới/cũ là từ đồng nghĩa toàn cục. Q14 và các truy vấn không có ngữ cảnh đủ rõ giữ nguyên query. Các ngưỡng và confidence cục bộ chưa được hiệu chỉnh trên dữ liệu có nhãn.

Để xem kế hoạch trước khi tìm, gửi cùng `query_text` và `skip_llm` tới `POST /api/search/resolve`. Endpoint trả `visual_context` và `historical_entities`.

Ba chế độ so sánh dùng chung độ sâu ứng viên và fusion:

| `cross_temporal_mode` | Visual | OCR/ASR tự động |
|---|---|---|
| `original` | Query nguyên bản | Query nguyên bản |
| `global_expansion` | Query nguyên bản nối tên lịch sử | Cùng câu mở rộng |
| `entity_routing` | Ngữ cảnh sự kiện | Từng tên với confidence riêng |

`ocr_query` và `asr_query` do người dùng nhập vẫn được tìm độc lập, confidence 1. Truy vấn nhiều sự kiện dùng luồng temporal; thuật toán căn chỉnh TRAKE đã được tối ưu bằng công thức truy hồi prefix-maximum DANTE trong §3.5 (Eq. 9) với độ phức tạp $O(NT)$.

## Kiểm chứng

```powershell
python -m pytest tests/unit tests/test_hybrid_search_traffic.py tests/test_qdrant_traffic_store.py tests/test_traffic_router.py tests/test_mongo_traffic_repo.py -q
python -X utf8 experiments/cross_temporal/verify_routing.py --live
```

104 kiểm thử đã qua tại thời điểm ghi báo cáo. Kiểm thử model dùng stub; kiểm thử resolver LLM dùng phản hồi giả lập, không chứng minh chất lượng suy luận Gemini thật. Kiểm thử mới bao gồm 14 kế hoạch pilot, truy vấn đối chứng, confidence, fuzzy phrase, ASR/frame/FPS, blacklist, payload thiếu, bộ lọc và kết quả qua handler API.

[Báo cáo đọc dữ liệu thật](../../experiments/cross_temporal/output/routing_live.json): Q01–Q13 đều tìm được 5 kết quả OCR và 5 kết quả ASR khớp tên trong giới hạn yêu cầu; Q14 không sinh tên lịch sử. **Đây là khớp địa danh, chưa phải 13 truy vấn tìm đúng video/sự kiện.** Ví dụ truy vấn “Bạc Liêu” còn khớp bản tin tháp cổ; bước visual và ground truth theo khoảng thời gian vẫn cần để đánh giá đúng sự kiện.

Chưa chạy suy luận visual end-to-end bằng mã backend mới, chưa đo Recall@5/MRR, chưa xác minh corpus có đủ video công khai trong bộ query. Không dùng các kết quả kiểm thử/routing làm số liệu retrieval của paper.

## Giới hạn vận hành

- Candidate pool hiện là `max(120, 3 × (k + số frame loại trừ))`. Lọc cứng có thể trả ít hơn k. Các frame đúng nằm ngoài pool vẫn có thể bị bỏ sót.
- Mongo cục bộ dùng regex nguyên cụm và có thể phải quét dữ liệu; lần đọc thật 14 kế hoạch mất khoảng 0.2–18 giây/truy vấn có tên. Truy vấn dài hơn 80 ký tự dùng khớp nguyên cụm sau chuẩn hóa trong fallback cục bộ để giới hạn độ phức tạp regex.
- Với Atlas, dùng định nghĩa index `ocr_search.json` cho collection OCR và `asr_search.json` cho collection ASR trong thư mục này. Cấu hình này giữ token gốc lẫn token bỏ dấu; chưa được áp dụng vào database trong lần sửa code. Cú pháp đã đối chiếu [MongoDB text operator](https://www.mongodb.com/docs/search/query/operators-collectors/text/) và [asciiFolding](https://www.mongodb.com/docs/search/indexes/analyzers/token-filters/).
- Thiếu cả keyframe Mongo lẫn Qdrant thì đoạn ASR không thể trở thành kết quả frame; phải bổ sung dữ liệu ingest tương ứng.
