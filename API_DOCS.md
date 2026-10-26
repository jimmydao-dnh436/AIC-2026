# Tài liệu API Chi tiết — AIC-2026 Video Retrieval Backend

Tài liệu cung cấp đặc tả kỹ thuật chi tiết cho toàn bộ các API Endpoints của hệ thống Backend AIC-2026.

Cập nhật 25/10/2026: [Cross-temporal routing, các chế độ so sánh và bằng chứng OCR/ASR](docs/cross_temporal/README.md).
`POST /api/search` nhận thêm `cross_temporal_mode` và `skip_llm`;
`POST /api/search/resolve` trả kế hoạch phân giải. Bộ lọc traffic hiện là điều kiện bắt buộc trước fusion.

- **Base URL**: `http://localhost:8000`
- **Content-Type**: `application/json`
- **Kiến trúc**: FastAPI + Clean Architecture + Dependency Injection + Qdrant (Named Vectors) + MongoDB.

---

## Bảng Tổng hợp Endpoints

| STT | Phương thức | Endpoint | Nhóm chức năng | Mục đích |
|---|---|---|---|---|
| 1 | `GET` | `/api/health` hoặc `/health` | System | Kiểm tra trạng thái hoạt động của Backend |
| 2 | `GET` | `/api/videos` hoặc `/videos` | Utility | Lấy danh sách toàn bộ các `video_id` |
| 3 | `POST` | `/api/search` hoặc `/search` | Search | Tìm kiếm chính (Text, OCR, ASR, Similar, Hybrid) |
| 4 | `POST` | `/api/v1/search/text` | Search v1 | Tìm kiếm chuyên biệt bằng văn bản ngữ nghĩa |
| 5 | `POST` | `/api/v1/search/ocr` | Search v1 | Tìm kiếm chuyên biệt bằng chữ xuất hiện trên ảnh (OCR) |
| 6 | `POST` | `/api/v1/search/asr` | Search v1 | Tìm kiếm chuyên biệt bằng lời thoại video (ASR) |
| 7 | `POST` | `/api/v1/search/similar` | Search v1 | Tìm kiếm các khung hình tương đồng với 1 frame có sẵn |
| 8 | `POST` | `/api/qa/answer` | QA | Bài toán 2: Tự động trích xuất đáp án ngắn cho câu hỏi VQA |
| 9 | `POST` | `/api/trake/align` | TRAKE | Bài toán 3: Căn chỉnh chuỗi sự kiện tuần tự theo thời gian |
| 10 | `POST` | `/api/index` hoặc `/index` | Indexing | Nạp thêm một khung hình vào MongoDB và Qdrant |

---

## 1. Nhóm System & Utility

### 1.1. Health Check
Kiểm tra xem hệ thống Backend có đang chạy và sẵn sàng nhận request hay không.

- **URL**: `/api/health` (hoặc `/health`)
- **Method**: `GET`
- **Request Body**: Không có.

#### Response mẫu (200 OK)
```json
{
  "status": "ok",
  "ok": true
}
```

---

### 1.2. Danh sách Video IDs
Lấy danh sách các định danh video có trong cơ sở dữ liệu để hiển thị lên dropdown bộ lọc của Frontend.

- **URL**: `/api/videos` (hoặc `/videos`)
- **Method**: `GET`
- **Request Body**: Không có.

#### Response mẫu (200 OK)
```json
{
  "status": "ok",
  "ok": true,
  "video_ids": [
    "L21_V001",
    "L21_V002",
    "L21_V003",
    "L22_V001"
  ],
  "total": 4
}
```

---

## 2. Nhóm Tìm kiếm Đa phương thức (Search APIs)

### 2.1. Main Search (`POST /api/search`)
Endpoint tìm kiếm đa năng phục vụ cho cả 3 bài toán và hỗ trợ đầy đủ các chế độ: `text`, `ocr`, `asr`, `similar`, `hybrid`.

- **URL**: `/api/search` (hoặc `/search`)
- **Method**: `POST`

#### Request Parameters (JSON Body)
| Tên trường | Kiểu dữ liệu | Bắt buộc | Mặc định | Mô tả |
|---|---|---|---|---|
| `mode` | `string` | Không | `"text"` | Chế độ tìm kiếm: `"text"`, `"ocr"`, `"asr"`, `"similar"`, `"hybrid"` |
| `task_type` | `string` | Không | `"kis"` | Bài toán thi: `"kis"`, `"qa"`, `"trake"` |
| `query_text` | `string` | Tùy chọn | `""` | Câu mô tả sự kiện (tiếng Việt hoặc tiếng Anh) |
| `query2` | `string` | Không | `null` | Sự kiện tiếp theo (dùng cho Temporal Multi-Query) |
| `query3` | `string` | Không | `null` | Sự kiện thứ 3 (dùng cho Temporal Multi-Query) |
| `ocr_query` | `string` | Không | `null` | Từ khóa văn bản nhận diện trên ảnh |
| `asr_query` | `string` | Không | `null` | Từ khóa lời thoại hội thoại |
| `similar_to_point_id` | `string` / `int` | Không | `null` | ID của khung hình mẫu khi chạy chế độ `similar` |
| `video_id_filter` | `string` | Không | `null` | Bộ lọc chỉ tìm trong 1 video cụ thể (ví dụ: `"L21_V001"`) |
| `objects` | `list[string]` | Không | `[]` | Danh sách đối tượng phát hiện (ví dụ: `["person", "car"]`) |
| `detection` | `list[string]` | Không | `[]` | Bounding box / vị trí đối tượng |
| `operator` | `string` | Không | `"AND"` | Toán tử logic khi lọc đối tượng: `"AND"` hoặc `"OR"` |
| `model` | `string` | Không | `"beit3"` | Mô hình embedding trích xuất vector: `"beit3"` (1024d) hoặc `"clip"` (1280d) |
| `augment` | `bool` | Không | `false` | Bật/tắt tăng cường truy vấn qua Gemini (sinh 5 câu biến thể) |
| `top_k` | `int` | Không | `100` | Số lượng kết quả tối đa muốn lấy về |

#### Request mẫu
```json
{
  "mode": "hybrid",
  "task_type": "kis",
  "query_text": "Hai người dẫn chương trình đứng trong trường quay thời sự",
  "ocr_query": "60 GIÂY",
  "model": "clip",
  "augment": true,
  "top_k": 50
}
```

#### Response mẫu (200 OK)
```json
{
  "ok": true,
  "count": 2,
  "total": 2,
  "results": [
    {
      "point_id": "1047",
      "id": "1047",
      "score": 0.8954,
      "video_id": "L21_V001",
      "frame_id": 1047,
      "payload": {
        "video_id": "L21_V001",
        "frame_id": 1047,
        "objects": ["person", "microphone"],
        "colors": ["blue", "red"],
        "ocr_text": "BẢN TIN 60 GIÂY",
        "asr_text": "Kính chào quý vị khán giả đang theo dõi bản tin",
        "text_description": "MC nam và nữ đang dẫn chương trình",
        "video_url": "https://youtube.com/watch?v=xyz",
        "frame_stamp": 41.88,
        "fps": 25,
        "path": "L21/L21_V001/01047.jpg"
      }
    }
  ],
  "query_info": {
    "mode": "hybrid",
    "task_type": "kis",
    "top_k": 50
  }
}
```

---

### 2.2. Text Search (`POST /api/v1/search/text`)
Endpoint chuyên dụng cho truy vấn ngữ nghĩa thuần văn bản.

- **URL**: `/api/v1/search/text`
- **Method**: `POST`

#### Request Body
```json
{
  "query_text": "Người phụ nữ mặc áo dài đỏ trao giải thưởng",
  "video_id_filter": "L21_V002",
  "model": "beit3",
  "top_k": 30
}
```

#### Response (200 OK)
```json
{
  "ok": true,
  "count": 30,
  "results": [ ... ]
}
```

---

### 2.3. OCR Search (`POST /api/v1/search/ocr`)
Endpoint tìm kiếm các khung hình có chứa đoạn văn bản được nhận diện trên ảnh.

- **URL**: `/api/v1/search/ocr`
- **Method**: `POST`

#### Request Body
```json
{
  "ocr_query": "TRUYỀN HÌNH ĐỒNG THÁP",
  "video_id_filter": null,
  "top_k": 20
}
```

---

### 2.4. ASR Speech Search (`POST /api/v1/search/asr`)
Endpoint tìm kiếm các khung hình xuất hiện trong đoạn hội thoại/lời thoại của video.

- **URL**: `/api/v1/search/asr`
- **Method**: `POST`

#### Request Body
```json
{
  "asr_query": "giá vàng trong nước hôm nay tiếp tục tăng cao",
  "video_id_filter": null,
  "top_k": 20
}
```

---

### 2.5. Similar Frame Search (`POST /api/v1/search/similar`)
Endpoint tìm kiếm các khung hình có độ tương đồng thị giác cao nhất với 1 khung hình đã biết.

- **URL**: `/api/v1/search/similar`
- **Method**: `POST`

#### Request Body
```json
{
  "similar_to_point_id": "1500",
  "top_k": 25
}
```

---

## 3. Nhóm Bài toán Nâng cao (QA & TRAKE)

### 3.1. Video Question Answering (`POST /api/qa/answer`)
Tự động suy luận và trích xuất câu trả lời ngắn gọn nhất (chỉ 1 từ hoặc cụm từ) cho bài toán VQA kèm theo khung hình bằng chứng và mã nộp bài.

- **URL**: `/api/qa/answer` (hoặc `/api/v1/qa/answer`)
- **Method**: `POST`

#### Request Body
| Tên trường | Kiểu dữ liệu | Bắt buộc | Mô tả |
|---|---|---|---|
| `question` | `string` | Có | Câu hỏi tự nhiên (ví dụ: *"Người dẫn chương trình nam tên là gì?"*) |
| `video_id_filter` | `string` | Không | Định danh video nếu đã biết trước |
| `top_k` | `int` | Không | Số lượng ứng viên ngữ cảnh cần thu thập (mặc định: `10`) |

#### Request mẫu
```json
{
  "question": "MC nam dẫn bản tin tên là gì?",
  "video_id_filter": "L21_V001",
  "top_k": 10
}
```

#### Response mẫu (200 OK)
```json
{
  "ok": true,
  "question": "MC nam dẫn bản tin tên là gì?",
  "answer": "Vĩnh Phú",
  "evidence_frame": {
    "video_id": "L21_V001",
    "frame_id": 1047,
    "frame_stamp": 41.88,
    "timestamp_ms": 41880,
    "ocr_text": "BTV VĨNH PHÚ",
    "video_url": "https://youtube.com/watch?v=xyz",
    "path": "L21/L21_V001/01047.jpg"
  },
  "submission_code": "QA-Vĩnh Phú-L21_V001-41880",
  "candidate_frames": [ ... ]
}
```

---

### 3.2. TRAKE Temporal Alignment (`POST /api/trake/align`)
Thực hiện bài toán TRAKE qua 2 giai đoạn:
1. **Stage 1 (Video Retrieval)**: Tìm ra 1 video duy nhất chứa trọn vẹn chuỗi sự kiện.
2. **Stage 2 (Temporal Alignment)**: Căn chỉnh 1 semantic keyframe duy nhất cho mỗi sự kiện theo ràng buộc thứ tự thời gian nghiêm ngặt ($t_{E1} < t_{E2} < t_{E3} < \dots$).

- **URL**: `/api/trake/align` (hoặc `/api/v1/trake/align`)
- **Method**: `POST`

#### Request Body
| Tên trường | Kiểu dữ liệu | Bắt buộc | Mô tả |
|---|---|---|---|
| `event_descriptions` | `list[string]` | Có | Danh sách các sự kiện theo trình tự thời gian |
| `overall_description` | `string` | Không | Mô tả tổng quan về hành động chung |
| `top_k_videos` | `int` | Không | Số lượng video ứng viên đánh giá ở Stage 1 (mặc định: `5`) |

#### Request mẫu
```json
{
  "event_descriptions": [
    "Vận động viên bắt đầu chạy đà",
    "Vận động viên giậm nhảy bằng một chân",
    "Vận động viên uốn lưng bay qua xà ngang",
    "Vận động viên tiếp đất an toàn trên đệm"
  ],
  "overall_description": "Môn thi nhảy cao nam",
  "top_k_videos": 5
}
```

#### Response mẫu (200 OK)
```json
{
  "ok": true,
  "stage1_retrieval": {
    "selected_video_id": "L21_V005",
    "candidate_videos": [
      {
        "video_id": "L21_V005",
        "score": 0.884,
        "coverage": 1.0,
        "matched_events": 4
      }
    ]
  },
  "stage2_alignment": {
    "video_id": "L21_V005",
    "total_events": 4,
    "aligned_events": [
      {
        "event_index": 1,
        "event_description": "Vận động viên bắt đầu chạy đà",
        "frame_id": 120,
        "frame_stamp": 4.8,
        "timestamp_ms": 4800,
        "similarity_score": 0.892,
        "path": "L21/L21_V005/00120.jpg"
      },
      {
        "event_index": 2,
        "event_description": "Vận động viên giậm nhảy bằng một chân",
        "frame_id": 245,
        "frame_stamp": 9.8,
        "timestamp_ms": 9800,
        "similarity_score": 0.915,
        "path": "L21/L21_V005/00245.jpg"
      },
      {
        "event_index": 3,
        "event_description": "Vận động viên uốn lưng bay qua xà ngang",
        "frame_id": 360,
        "frame_stamp": 14.4,
        "timestamp_ms": 14400,
        "similarity_score": 0.941,
        "path": "L21/L21_V005/00360.jpg"
      },
      {
        "event_index": 4,
        "event_description": "Vận động viên tiếp đất an toàn trên đệm",
        "frame_id": 480,
        "frame_stamp": 19.2,
        "timestamp_ms": 19200,
        "similarity_score": 0.873,
        "path": "L21/L21_V005/00480.jpg"
      }
    ]
  },
  "submission": {
    "video_id": "L21_V005",
    "frame_sequence": [120, 245, 360, 480],
    "submission_code": "TR-L21_V005-120,245,360,480"
  }
}
```

---

## 4. Nhóm Quản trị Dữ liệu (Indexing)

### 4.1. Index Keyframe (`POST /api/index`)
Nạp một khung hình đơn lẻ trực tiếp vào CSDL MongoDB và Qdrant (dùng trong kiểm thử hoặc nạp động).

- **URL**: `/api/index` (hoặc `/index`)
- **Method**: `POST`

#### Request Body
```json
{
  "idx": 1500,
  "video_id": "L21_V001",
  "frame_id": 1500,
  "fps": 25,
  "frame_stamp": 60.0,
  "path": "L21/L21_V001/01500.jpg",
  "video_url": "https://youtube.com/watch?v=xyz",
  "ocr_text": "BẢN TIN THỜI SỰ",
  "objects": ["person", "table"],
  "vector": [0.012, -0.045, ...]
}
```

#### Response (200 OK)
```json
{
  "ok": true,
  "idx": 1500,
  "point_id": "1500"
}
```
