# AIC 2026 — API Reference

> **Base URL**: `http://localhost:8000`  
> **Interactive Docs**: [`/docs`](http://localhost:8000/docs) (Swagger UI) · [`/redoc`](http://localhost:8000/redoc)

---

## 1. Health Check

```
GET /health
```

**Response**
```json
{ "status": "ok" }
```

---

## 2. Index Keyframe

```
POST /index
```

Ghi 1 keyframe vào Qdrant qua 2 nhánh: fast (vector) + slow (metadata).

**Request Body**
| Field | Type | Required | Mô tả |
|---|---|---|---|
| `video_id` | string | ✅ | ID video, vd: `L01_V001` |
| `frame_id` | int | ✅ | ID frame (số frame trong video) |
| `text_description` | string | ✅ | Mô tả nội dung frame bằng text |
| `objects` | string[] | | Danh sách vật thể: `["person", "car"]` |
| `colors` | string[] | | Màu sắc chủ đạo: `["red", "green"]` |
| `ocr_text` | string | | Text OCR xuất hiện trong frame |
| `audio_description` | string | | Mô tả âm thanh / lời thoại |

**Response**
```json
{
  "point_id": "a3f4e2d1-1234-5678-abcd-ef0123456789",
  "status": "ok"
}
```

**cURL example**
```bash
curl -X POST http://localhost:8000/index \
  -H "Content-Type: application/json" \
  -d '{
    "video_id": "L01_V001",
    "frame_id": 1500,
    "text_description": "diễn giả áo đỏ phát biểu tại họp báo ngoài trời",
    "objects": ["person", "microphone"],
    "colors": ["red", "green"],
    "ocr_text": "HOP BAO 2026"
  }'
```

---

## 3. Search Keyframes

```
POST /search
```

Tìm kiếm đa phương thức: text semantic, metadata filter, similar frame.

### 3.1 Search Modes

| `mode` | Mô tả |
|---|---|
| `text` (default) | Encode `query_text` hoặc `audio_query` thành vector → hybrid search |
| `metadata` | Filter thuần payload (không cần vector) |
| `similar` | Tìm frame tương tự dựa vào `similar_to_point_id` |

### 3.2 Request Body

| Field | Type | Default | Mô tả |
|---|---|---|---|
| `query_text` | string | `""` | Câu mô tả để semantic search |
| `audio_query` | string | `""` | Mô tả âm thanh — embed như text nếu `query_text` trống |
| `object_filter` | string? | null | Lọc frame có vật thể cụ thể: `"person"` |
| `color_filter` | string? | null | Lọc frame có màu cụ thể: `"red"` |
| `ocr_filter` | string? | null | Full-text search trong OCR text |
| `video_id_filter` | string? | null | Giới hạn trong 1 video: `"L01_V001"` |
| `similar_to_point_id` | string? | null | UUID của frame tham chiếu (dùng khi mode=similar) |
| `top_k` | int | 10 | Số kết quả tối đa (1–100) |
| `mode` | SearchMode | `text` | Chế độ tìm kiếm (xem 3.1) |

### 3.3 Response

```json
{
  "results": [
    {
      "point_id": "a3f4e2d1-...",
      "score": 0.9234,
      "video_id": "L01_V001",
      "frame_id": 1500,
      "payload": {
        "video_id": "L01_V001",
        "frame_id": 1500,
        "text_description": "diễn giả áo đỏ...",
        "objects": ["person", "microphone"],
        "colors": ["red", "green"],
        "ocr_text": "HOP BAO 2026",
        "metadata_ready": true
      }
    }
  ],
  "total": 1,
  "query_info": {
    "mode": "text",
    "query": "diễn giả áo đỏ họp báo",
    "filters": {}
  }
}
```

### 3.4 Examples

**Text Search (KIS)**
```bash
curl -X POST http://localhost:8000/search \
  -H "Content-Type: application/json" \
  -d '{
    "query_text": "diễn giả áo đỏ phát biểu họp báo ngoài trời",
    "top_k": 10
  }'
```

**Metadata Filter — chỉ màu đỏ + vật thể person**
```bash
curl -X POST http://localhost:8000/search \
  -H "Content-Type: application/json" \
  -d '{
    "mode": "metadata",
    "color_filter": "red",
    "object_filter": "person",
    "top_k": 20
  }'
```

**Text + multiple filters**
```bash
curl -X POST http://localhost:8000/search \
  -H "Content-Type: application/json" \
  -d '{
    "query_text": "vận động viên nhảy cao",
    "color_filter": "red",
    "video_id_filter": "L03_V010",
    "top_k": 5
  }'
```

**OCR Text Search**
```bash
curl -X POST http://localhost:8000/search \
  -H "Content-Type: application/json" \
  -d '{
    "mode": "metadata",
    "ocr_filter": "HOP BAO",
    "top_k": 10
  }'
```

**Similar Frame**
```bash
curl -X POST http://localhost:8000/search \
  -H "Content-Type: application/json" \
  -d '{
    "mode": "similar",
    "similar_to_point_id": "a3f4e2d1-1234-5678-abcd-ef0123456789",
    "top_k": 10
  }'
```

**JavaScript Fetch**
```javascript
const res = await fetch('http://localhost:8000/search', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    query_text: 'diễn giả áo đỏ',
    color_filter: 'red',
    top_k: 10
  })
})
const data = await res.json()
console.log(data.results)
```

---

## 4. List Videos

```
GET /videos
```

Liệt kê toàn bộ `video_id` distinct trong collection.

**Response**
```json
{
  "video_ids": ["L01_V001", "L02_V003", "L03_V010"],
  "total": 3
}
```

---

## 5. SearchMode Enum

```
text      → semantic vector search (default)
metadata  → filter payload only, no vector
similar   → nearest neighbor of given point_id
```

---

## 6. AIC Evaluation Server

Submit đáp án lên server chấm điểm của ban tổ chức.

**Endpoint**: `POST https://eventretrieval.oj.io.vn/api/v2/submit/<TEAM_ID>?session=<SESSION>`

### KIS (Known Item Search)
```json
{
  "answerSets": [{
    "answers": [{
      "mediaItemName": "L01_V001",
      "start": "90000",
      "end": "90000"
    }]
  }]
}
```

### QA (Question Answering)
```json
{
  "answerSets": [{
    "answers": [{
      "text": "QA-<answer>-<video_id>-<time_ms>"
    }]
  }]
}
```

### TRAKE (Temporal Known-Item Search)
```json
{
  "answerSets": [{
    "answers": [{
      "text": "TR-L01_V001-1500,1510,1520"
    }]
  }]
}
```

---

## 7. Docker Quickstart

```bash
# Chạy toàn bộ stack
docker compose up -d --build

# API:    http://localhost:8000/docs
# Qdrant: http://localhost:6333/dashboard

# Nạp dữ liệu mẫu
PYTHONPATH=. python scripts/bulk_load.py data/sample_keyframes.json

# Chạy frontend
cd frontend && npm install && npm run dev
# Frontend: http://localhost:3000
```

---

## 8. Data Schema (Keyframe payload trong Qdrant)

| Field | Type | Index | Mô tả |
|---|---|---|---|
| `video_id` | keyword | ✅ KEYWORD | ID video |
| `frame_id` | int | | Số thứ tự frame |
| `text_description` | string | | Mô tả text |
| `objects` | keyword[] | ✅ KEYWORD | Vật thể phát hiện bởi YOLOv12 |
| `colors` | keyword[] | ✅ KEYWORD | Màu chủ đạo |
| `ocr_text` | text | ✅ TEXT (full-text) | Text OCR |
| `audio_description` | string | | Lời thoại / âm thanh |
| `metadata_ready` | bool | ✅ BOOL | True khi slow path hoàn thành |
| `video_url` | string | | YouTube URL để embed |
| `frame_stamp` | float | | Timestamp (giây) trong video |
| `fps` | int | | FPS của video |
| `path` | string | | Đường dẫn ảnh keyframe |
