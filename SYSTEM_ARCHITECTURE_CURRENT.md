# 📐 KIẾN TRÚC HỆ THỐNG VÀ LUỒNG LÀM VIỆC CHI TIẾT (PHIÊN BẢN HIỆN TẠI)
> **Dự án:** AIC 2026 — Multi-Modal Video Retrieval System  
> **Phiên bản:** Current Architecture (Qdrant Multi-Named Vectors + MongoDB Atlas Cloud)  
> **Mục tiêu tài liệu:** Ghi nhận toàn diện mô hình, cơ sở dữ liệu và luồng xử lý từ Frontend đến Backend của hệ thống hiện tại, làm cơ sở đối chiếu với định hướng tái cấu trúc cho Vòng Chung kết.

---

## 1. TỔNG QUAN HỆ THỐNG (HIGH-LEVEL OVERVIEW)

Hệ thống được xây dựng phục vụ cuộc thi **AI Challenge TP.HCM 2026**, giải quyết 3 bài toán trọng tâm:
1. **Textual KIS (Known-Item Search):** Tìm chính xác 1 khung hình từ mô tả văn bản tự nhiên kết hợp chữ viết (OCR) và lời thoại (ASR).
2. **Video QA (Visual Question Answering):** Dùng chung luồng tìm kiếm với KIS để định vị khung hình bằng chứng (Evidence Frame), kiểm tra trực tiếp khung hình trong video và nạp phụ đề ASR $\pm 15$s để trả lời câu hỏi.
3. **TRAKE (Temporal Action \& Event Alignment):** Căn chỉnh chuỗi sự kiện thời gian đơn điệu $T(E_1) < T(E_2) < \dots < T(E_N)$ qua giải thuật quy hoạch động Viterbi kết hợp OCR/ASR.

### Quy mô dữ liệu hiện tại:
* **Keyframes:** 317.961 khung hình trích xuất từ các video (L21 $\rightarrow$ L30).
* **OCR Documents:** 317.961 văn bản chữ viết nhận dạng trên khung hình.
* **ASR Segments:** 25.168 đoạn lời thoại bóc băng âm thanh kèm mốc thời gian.

---

## 2. KIẾN TRÚC TỔNG THỂ (SYSTEM ARCHITECTURE DIAGRAM)

```mermaid
flowchart TD
    subgraph CLIENT["🖥️ TẦNG GIAO DIỆN (FRONTEND)"]
        UI[React 18 + Vite Web App]
        TabKIS[Tab KIS: Visual Query + OCR/ASR + Video Filter]
        TabQA[Tab QA: Luồng tương tự KIS + Check Frame & ASR Transcript]
        TabTR[Tab TRAKE: Multi-Event Builder + Scoped OCR/ASR]
        UI --> TabKIS & TabQA & TabTR
    end

    subgraph BACKEND["⚙️ TẦNG XỬ LÝ TRUNG TÂM (FASTAPI BACKEND)"]
        Router[API Router: /api/search, /api/qa/answer, /api/trake/align]
        
        subgraph NLP_MODULES["Xử lý Ngôn ngữ"]
            Translate[GoogleTranslator: vi -> en (chỉ dùng cho CLIP / BEiT-3)]
        end

        subgraph EMBEDDING_ENGINES["Mô hình AI Embedding (ACTIVE_MODEL)"]
            Jina[Jina Embeddings v5 Omni Small - 1024d]
            CLIP[OpenCLIP PE-Core-bigG-14-448 - 1280d]
            BEiT3[Microsoft BEiT-3 Large ITC - 1024d]
        end

        subgraph RETRIEVAL_SERVICES["Core Application Services"]
            HybridSvc[HybridSearchService: 3-Way RRF Multimodal Fusion]
            QASvc[QAAnsweringService: KIS-like Search + Evidence & ASR Enricher]
            TrakeSvc[TRAKEAlignmentService: Viterbi Prefix-Max DP]
            OCRSvc[OCRSearchService: Scoped & Full-text OCR Search]
            ASRSvc[ASRSearchService: Scoped & Time-range ASR Search]
        end
    end

    subgraph STORAGE["🗄️ TẦNG CƠ SỞ DỮ LIỆU (CURRENT DATABASE)"]
        subgraph LOCAL_STORAGE["Local Storage (Máy trạm)"]
            Qdrant[("Qdrant Vector DB (Port 6333)
            - 318k points
            - Named Vectors: jina, clip, beit3
            - Dung lượng: 4.67 GB
            - ID: UUIDv5")]
            LocalModelCache[("D:\\DNH\\hf_cache (Trọng số Model)")]
        end

        subgraph CLOUD_STORAGE["Cloud Storage (AWS Singapore)"]
            MongoAtlas[("MongoDB Atlas Cloud
            - Cluster0 (aic-2026)
            - Collection 'ocr' (318k docs) + Index 'ocr_search'
            - Collection 'asr' (25k docs) + Index 'asr_search'
            - Engine: Apache Lucene")]
        end
    end

    %% Kết nối luồng
    UI <-->|REST API JSON| Router
    Router --> NLP_MODULES
    NLP_MODULES --> EMBEDDING_ENGINES
    EMBEDDING_ENGINES --> RETRIEVAL_SERVICES
    
    RETRIEVAL_SERVICES <-->|gRPC / REST (Local ~0ms)| Qdrant
    RETRIEVAL_SERVICES <-->|Internet SSL (Ping 50-150ms)| MongoAtlas
    EMBEDDING_ENGINES -.->|Đọc trọng số offline| LocalModelCache
```

### 2.1. Quy tắc phụ thuộc giữa các tầng (Dependency Rules)

Kiến trúc là layered/hexagonal monolith. Các quy tắc sau được kiểm tra tự động bởi `tests/unit/test_architecture.py` (quét AST, vi phạm sẽ làm test fail):

1. `app/domain` không import `application`, `infrastructure`, `handler` hay `container`.
2. `app/application` chỉ import `domain`; không import driver DB/model.
3. `app/infrastructure` chỉ import `domain`; các adapter triển khai các port.
4. `app/handler` import `application`, `domain` và `container` (để wiring), không bao giờ import `infrastructure`.
5. Chỉ `app/container.py`, `app/engine.py`, `app/main.py` được import các lớp infrastructure cụ thể; service nhận phụ thuộc qua constructor, khai báo kiểu theo port.

Các port nằm trong `app/domain/ports/`: `VectorStorePort` (Qdrant), `MetadataRepositoryPort` (`metadata_repository_port.py`, MongoDB), `EmbeddingPort` và `QueryEncodingPort` (encoder, dịch và augment câu truy vấn).

---

## 3. CÁC THÀNH PHẦN VÀ CƠ CHẾ HOẠT ĐỘNG HIỆN TẠI

### 3.1. Các Mô hình AI (Embedding Engines)
Hệ thống chạy thuần mô hình Vector Embedding (không phụ thuộc vào LLM/Gemini bên ngoài), hỗ trợ 3 mô hình nhúng thông qua cấu hình `ACTIVE_MODEL` trong `.env`:

1. **Jina Embeddings v5 Omni Small (`ACTIVE_MODEL=jina`):**
   - Kích thước vector: **1024 chiều**.
   - Bản chất: Mô hình đa ngôn ngữ gốc (Multilingual Native), hiểu trực tiếp câu tiếng Việt mà không cần bước dịch trung gian.
   - Dung lượng RAM khi nạp: ~600 MB.
2. **OpenCLIP PE-Core (`ACTIVE_MODEL=clip`):**
   - Kích thước vector: **1280 chiều** (`hf-hub:timm/PE-Core-bigG-14-448`).
   - Yêu cầu: Tự động dịch câu truy vấn tiếng Việt sang tiếng Anh qua `GoogleTranslator` (kết hợp bộ đệm LRU Cache 4096 entries).
   - Rất mạnh về chi tiết màu sắc, đồ vật cụ thể.
3. **Microsoft BEiT-3 Large (`ACTIVE_MODEL=beit3`):**
   - Kích thước vector: **1024 chiều** (`weights/beit3_large_itc_patch16_224.pth`).
   - Tokenizer: `beit3.spm` qua XLM-RoBERTa. Dịch câu tiếng Việt sang tiếng Anh.

---

### 3.2. Cơ sở dữ liệu Vector: Qdrant (Hiện tại)
* **Vị trí:** Chạy cục bộ qua Docker container (`qdrant/qdrant:latest`) gắn volume vào thư mục `qdrant_storage`.
* **Cấu hình Named Vectors:** Trong 1 collection lưu đồng thời cả 3 vector:
  ```json
  {
    "vectors": {
      "jina": { "size": 1024, "distance": "Cosine" },
      "clip": { "size": 1280, "distance": "Cosine" },
      "beit3": { "size": 1024, "distance": "Cosine" }
    }
  }
  ```
* **Cơ chế Point ID:** Sử dụng **UUIDv5** mang tính bất biến (Deterministic):
  $$\text{point\_id} = \text{UUIDv5}(\text{NAMESPACE\_DNS}, \text{"frame\_" + idx})$$
  Giúp ánh xạ $O(1)$ hai chiều giữa chỉ số số nguyên `idx` và `point_id` mà không cần bảng mapping.
* **Dung lượng lưu trữ:** **4.67 GB** (do phải lưu đồng thời cả 3 bộ vector và 3 đồ thị HNSW).
* **Thuật toán tìm kiếm:** HNSW Graph Search ($O(\log N)$) hoặc Exact Search (`exact=True`) đạt độ hồi quy 100%.

---

### 3.3. Cơ sở dữ liệu Metadata & Text: MongoDB Atlas Cloud (Hiện tại)
* **Vị trí:** Lưu trữ trên Cloud (AWS Cloud Cluster `Cluster0`, database `aic-2026`).
* **Collection `ocr` (317.961 documents):**
  - Lưu trữ: `idx`, `video_id`, `frame_id`, `fps`, `frame_stamp`, `path`, `video_url`, `ocr_text`.
  - Chỉ mục Atlas Search **`ocr_search`**: Đánh chỉ mục mờ trên trường `ocr_text` bằng Apache Lucene, hỗ trợ sửa lỗi chính tả (`maxEdits: 1, prefixLength: 1`).
* **Collection `asr` (25.168 documents):**
  - Lưu trữ: `video_id`, `t_start`, `t_end`, `frame_start`, `frame_end`, `text`.
  - Chỉ mục Atlas Search **`asr_search`**: Tìm kiếm lời thoại, sau đó ánh xạ dải thời gian sang danh sách keyframes tương ứng.
* **Single-roundtrip Projection:** Tích hợp toán tử `$project` ngay trong câu lệnh `aggregate` để trả về đầy đủ metadata trong đúng 1 lượt mạng.

---

## 4. VAI TRÒ CỦA OCR VÀ ASR: PHỤC VỤ DÙNG CHUNG CHO CẢ 3 BÀI TOÁN

Chức năng **OCR** và **ASR** là hai trụ cột truy xuất văn bản được chuẩn hóa để phục vụ dùng chung xuyên suốt cho toàn bộ 3 bài toán của hệ thống:

```text
               ┌────────────────────────────────────────────────────────┐
               │    MONGODB ATLAS SEARCH (ocr_search & asr_search)       │
               └───────────┬───────────────────┬───────────────────┬────┘
                           │                   │                   │
         ┌─────────────────┴─┐       ┌─────────┴─────────┐       ┌─┴─────────────────┐
         │     BÀI TOÁN KIS  │       │   BÀI TOÁN VIDEO QA│      │   BÀI TOÁN TRAKE  │
         ├───────────────────┤       ├───────────────────┤       ├───────────────────┤
         │- Lọc chữ OCR trên │       │- Dùng chung luồng │       │- Tier 1: Lọc video│
         │  màn hình.        │       │  tìm kiếm với KIS.│       │  ứng viên có OCR  │
         │- Lọc lời thoại ASR│       │- Đồng bộ dải lời  │       │  và ASR khớp đề.  │
         │  của nhân vật.    │       │  thoại ASR +-15s  │       │- Tier 2: Bơm điểm │
         │- Cộng điểm RRF đa │       │  quanh frame để   │       │  cho khung hình và│
         │  phương thức.     │       │  trả lời câu hỏi. │       │  bắt dải thời gian│
         └───────────────────┘       └───────────────────┘       └───────────────────┘
```

1. **Đối với bài toán KIS:** OCR và ASR đóng vai trò là 2 kênh lọc độc lập, kết hợp cùng Visual Vector qua thuật toán RRF để đẩy các khung hình vừa đúng bối cảnh vừa có đúng chữ/lời thoại lên Top 1.
2. **Đối với bài toán Video QA:** OCR và ASR được nhập trực tiếp tương tự KIS để khoanh vùng phân cảnh chứa bằng chứng, đồng thời dải lời thoại ASR $\pm 15$ giây được tự động hiển thị để người dùng đọc thông tin trả lời.
3. **Đối với bài toán TRAKE:** OCR và ASR được truy vấn qua `search_ocr` và `search_asr` của `MongoMetadataRepository` để đảm bảo không bỏ sót các video có từ khóa văn bản đặc thù trong chuỗi sự kiện.

---

## 5. CHI TIẾT LUỒNG HOẠT ĐỘNG CỦA 3 BÀI TOÁN

### 5.1. Luồng KIS (Known-Item Search) & Video QA — Dùng Chung Động Cơ Tìm Kiếm
Hệ thống áp dụng **chung một luồng truy vấn đa phương thức (`HybridSearchService`)** cho cả KIS và QA:

1. **Tiếp nhận truy vấn:** Người dùng nhập mô tả hình ảnh (Visual Query), chữ trên màn hình (OCR Query) và lời thoại (ASR Query), kèm tùy chọn khóa `video_id`.
2. **Xử lý 3 luồng song song tại Backend:**
   - **Luồng 1 (Hình ảnh):** Query Text $\rightarrow$ Encode qua mô hình Active (Jina v5 1024d) $\rightarrow$ Qdrant Cosine Search $\rightarrow$ Danh sách xếp hạng Visual.
   - **Luồng 2 (Chữ viết):** Query OCR $\rightarrow$ MongoDB Atlas `$search` (index `ocr_search`) $\rightarrow$ Danh sách xếp hạng OCR.
   - **Luồng 3 (Lời thoại):** Query ASR $\rightarrow$ MongoDB Atlas `$search` (index `asr_search`) $\rightarrow$ Ánh xạ frame span $\rightarrow$ Danh sách xếp hạng ASR.
3. **Hợp nhất điểm số qua thuật toán RRF (Reciprocal Rank Fusion):**
   $$\text{Score}(d) = 1.0 \times \frac{1}{60 + \text{rank}_v} + 1.2 \times \frac{1}{60 + \text{rank}_o} + 0.8 \times \frac{1}{60 + \text{rank}_a}$$
4. **Điểm khác biệt sau khi có kết quả giữa KIS và QA:**
   - **Đối với KIS:**
     - Hiển thị danh sách khung hình trên Grid View.
     - Cho phép mở rộng timeline $\pm 15$ frames lân cận hoặc ẩn frame rác (Hiding frames / Blacklist).
     - Bấm Quick Copy mã nộp: `KIS-<video_id>-<frame_id>`.
   - **Đối với Video QA:**
     - Sử dụng kết quả của luồng trên làm danh sách **Khung hình bằng chứng (Candidate Evidence Frames)**.
     - Backend tự động quét collection `asr`, nạp toàn bộ lời thoại bóc băng trong phạm vi $\pm 15$ giây quanh mốc thời gian của frame.
     - **Người dùng kiểm tra trực tiếp khung hình trong video đó** trên Video Player, kết hợp đọc phụ đề ASR $\pm 15$s để tìm câu trả lời.
     - Nhập đáp án vào ô `Answer` $\rightarrow$ Tự động sinh mã nộp chuẩn BTC: `QA-<answer>-<video_id>-<timestamp_ms>`.

---

### 5.2. Luồng TRAKE (Chuỗi Sự Kiện Tuần Tự)
Giải quyết bài toán tìm chuỗi sự kiện $E_1 \rightarrow E_2 \rightarrow \dots \rightarrow E_N$ với ràng buộc đơn điệu nghiêm ngặt $T(E_1) < T(E_2) < \dots < T(E_N)$:

1. **Tầng 1 (Global Video Retrieval & OCR/ASR Injection):**
   - Tìm kiếm vector từng sự kiện trên Qdrant.
   - Gọi `search_ocr` và `search_asr` để gom các video có từ khóa chữ/lời thoại trùng khớp, đảm bảo không bỏ sót video ứng viên tiềm năng.
2. **Tầng 2 (Viterbi Prefix-Max DP Alignment):**
   - Xây dựng ma trận độ tương đồng $S \in \mathbb{R}^{N \times T}$ giữa $N$ sự kiện và $T$ khung hình của video.
   - Áp dụng thuật toán quy hoạch động Viterbi kết hợp Prefix-Max để cực đại hóa tổng điểm tương đồng:
     $$DP[j][t] = S[j][t] + \max_{0 \le k < t} DP[j-1][k]$$
   - Truy vết ngược tìm chuỗi khung hình thỏa mãn tính tăng dần theo thời gian.
3. **Tầng 3 (NMS Anti-Trap):**
   - Lọc phi cực đại với ngưỡng $\text{min\_gap} \ge 15$ frames để loại bỏ các frame bị trùng phân cảnh.
   - Tạo danh mục nộp bài chuẩn BTC: `<video_id>, <f_1>, <f_2>, ..., <f_N>`.

---

## 6. SO SÁNH ĐỐI CHIẾU: HỆ THỐNG HIỆN TẠI (CŨ) VS HỆ THỐNG MỚI (CHUNG KẾT)

| Tiêu chí | Hệ thống Hiện tại (Cũ) | Hệ thống Tối ưu Mới (Chung kết) | Lợi ích đạt được |
| :--- | :--- | :--- | :--- |
| **Mô hình AI Visual** | Hỗ trợ 3 mô hình (`jina`, `clip`, `beit3`) | **Chốt duy nhất 1 mô hình `jina` (1024d)** | Giải phóng tài nguyên, tập trung tối ưu 1 pipeline |
| **Qdrant Vector Storage** | Multi-named vectors (4.67 GB) | **Single-vector Collection (`jina`)** | Giảm dung lượng từ **4.67 GB xuống ~1.25 GB** |
| **Nén Vector (Quantization)** | Float32 thô (Chưa nén) | **Scalar Quantization (int8)** | Nén tiếp 4 lần: 600k vector chỉ tốn **~600 MB RAM** |
| **Vị trí MongoDB** | **MongoDB Atlas Cloud (AWS Singapore)** | **MongoDB Local Docker Container** | **Độ trễ giảm từ 100ms xuống < 1ms** |
| **Phụ thuộc Internet** | Phụ thuộc kết nối mạng hội trường | **Chạy Offline 100% Cục bộ (Zero Internet)** | Miễn nhiễm hoàn toàn với sự cố đứt cáp/lag Wi-Fi |
| **Luồng KIS & QA** | Dùng chung Hybrid Search; QA check frame + ASR | Giữ nguyên kiến trúc chuẩn, chạy local siêu tốc | Thao tác đồng nhất, phản hồi tức thì dưới 0.02s |
| **Quy mô dữ liệu mở rộng** | 318.000 frames (Batch 1) | **Sẵn sàng nạp thêm 300.000 frames (Batch 2)** | Nạp 600.000 frames vẫn phản hồi mượt mà dưới 0.02s |

---

## 7. KẾT LUẬN

Hệ thống hiện tại vận hành hoàn toàn ổn định dựa trên **bộ 3 trụ cột: Pure Embedding (Jina v5) + OCR Text + ASR Speech**. Luồng xử lý của bài toán KIS và Video QA dùng chung một động cơ tìm kiếm hợp nhất, với sự hỗ trợ của OCR/ASR xuyên suốt cho cả 3 bài toán.

Trước yêu cầu của **Vòng Chung kết** (dữ liệu tăng gấp đôi lên 600k frames và áp lực mạng hội trường), việc chuyển đổi sang **hệ sinh thái 100% Local (Qdrant Single-vector Jina có nén Quantization + MongoDB Local Container)** sẽ loại bỏ hoàn toàn độ trễ mạng, giải phóng RAM và đảm bảo tốc độ phản hồi cực đại ($< 0{,}02\text{s}$) trong phòng thi.
