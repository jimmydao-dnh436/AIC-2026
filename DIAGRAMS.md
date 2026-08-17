# Sơ đồ Hoạt động (Activity Diagrams) & Sơ đồ Tuần tự (Sequence Diagrams)

Tài liệu này tổng hợp toàn bộ **Activity Diagram (kèm giải thích dễ hiểu)** và **Sequence Diagram** cho từng API Endpoint trong hệ thống Backend AIC-2026.

---

## Mục lục
1. [Sơ đồ Tổng thể Kiến trúc Hệ thống](#1-sơ-đồ-tổng-thể-kiến-trúc-hệ-thống)
2. [GET /api/health & GET /api/videos (System & Utility)](#2-nhóm-system--utility-endpoints)
3. [POST /api/search (Tìm kiếm chính & KIS Hybrid)](#3-nhóm-tìm-kiếm-chính-post-apisearch--post-apiv1search)
4. [POST /api/qa/answer (Bài toán Video QA)](#4-bài-toán-video-qa-post-apiqaanswer)
5. [POST /api/trake/align (Bài toán TRAKE Event Alignment)](#5-bài-toán-trake-alignment-post-apitrakealign)
6. [POST /api/index (Nạp khung hình đơn)](#6-nhóm-quản-trị-nạp-dữ-liệu-post-apiindex)

---

## 1. Sơ đồ Tổng thể Kiến trúc Hệ thống

```mermaid
flowchart TD
    User([Người dùng / Frontend Web]) -->|HTTP REST Request| Router[FastAPI Router: app/handler/router.py]
    
    subgraph Service_Layer [Application Services]
        Router -->|POST /api/search| HybridSvc[HybridSearchService]
        Router -->|POST /api/qa/answer| QASvc[QAAnsweringService]
        Router -->|POST /api/trake/align| TrakeSvc[TRAKEAlignmentService]
        
        HybridSvc --> VectorSvc[VectorSearchService]
        HybridSvc --> RerankSvc[RerankingService]
        
        QASvc --> OCRSvc[OCRSearchService]
        QASvc --> ASRSvc[ASRSearchService]
        QASvc --> LLMEngine[Gemini LLM Reasoner]
    end

    subgraph Infrastructure_Layer [Hạ tầng Lưu trữ & AI Models]
        VectorSvc --> Encoders[AI Encoders: BEiT-3 / CLIP / OpenCLIP]
        VectorSvc --> Qdrant[(Qdrant Vector DB: Named Vectors beit3 1024d & clip 1280d)]
        
        OCRSvc --> MongoDB[(MongoDB Database: Collection frames & asr)]
        ASRSvc --> MongoDB
        HybridSvc --> MongoDB
        TrakeSvc --> Qdrant
        TrakeSvc --> MongoDB
    end

    Service_Layer --> Router
    Router -->|JSON Response| User
```

---

## 2. Nhóm System & Utility Endpoints

### 2.1. GET /api/health
Kiểm tra xem máy chủ có phản hồi không.

#### Sequence Diagram
```mermaid
sequenceDiagram
    autonumber
    actor Client as Frontend / Browser
    participant Router as router.py (GET /api/health)

    Client->>Router: GET /api/health
    Note over Router: Kiểm tra tiến trình đang chạy
    Router-->>Client: 200 OK {"status": "ok", "ok": true}
```

---

### 2.2. GET /api/videos
Lấy danh sách các Video ID có sẵn trong cơ sở dữ liệu để hiển thị bộ lọc.

#### Activity Diagram
```mermaid
stateDiagram-v2
    [*] --> ReceiveRequest: Nhận GET /api/videos
    ReceiveRequest --> QueryMongo: Gọi MongoMetadataRepository.list_video_ids()
    QueryMongo --> CheckMongoConnection: Có kết nối MongoDB không?
    CheckMongoConnection --> MongoDistinct: Có -> db.frames.distinct('video_id')
    CheckMongoConnection --> MemoryDistinct: Không -> Lấy unique video_id từ bộ nhớ đệm
    MongoDistinct --> FormatList: Sắp xếp danh sách A-Z
    MemoryDistinct --> FormatList
    FormatList --> ReturnJSON: Trả về JSON {video_ids: [...], total: N}
    ReturnJSON --> [*]
```

#### Sequence Diagram
```mermaid
sequenceDiagram
    autonumber
    actor Client as Frontend Web (Jobs.jsx)
    participant Router as router.py
    participant MongoRepo as MongoMetadataRepository
    participant DB as MongoDB (Collection frames)

    Client->>Router: GET /api/videos
    Router->>MongoRepo: list_video_ids()
    MongoRepo->>DB: collection.distinct("video_id")
    DB-->>MongoRepo: Danh sách ["L21_V001", "L21_V002", ...]
    MongoRepo-->>Router: video_ids đã sắp xếp
    Router-->>Client: 200 OK {"video_ids": [...], "total": N}
```

---

## 3. Nhóm Tìm kiếm Chính: POST /api/search & POST /api/v1/search/*

### 3.1. Activity Diagram (Giải thích chi tiết luồng xử lý)

```mermaid
stateDiagram-v2
    [*] --> ParseRequest: Nhận Request (mode, task_type, query_text, ocr_query, asr_query, model, augment)
    
    state Decision_Mode {
        ParseRequest --> RouteMode: Kiểm tra tham số 'mode'
        RouteMode --> OCR_Search: mode == "ocr"
        RouteMode --> ASR_Search: mode == "asr"
        RouteMode --> Similar_Search: mode == "similar"
        RouteMode --> Hybrid_Text_Search: mode == "text" hoặc "hybrid"
    }

    state Hybrid_Text_Branch {
        Hybrid_Text_Search --> CheckLang: Kiểm tra ngôn ngữ query
        CheckLang --> TranslateEN: Có dấu tiếng Việt -> Dịch sang Tiếng Anh
        CheckLang --> AugmentCheck: Tiếng Anh thuần -> Giữ nguyên
        TranslateEN --> AugmentCheck
        
        AugmentCheck --> GeminiAugment: Nếu augment=true -> Gemini sinh 5 câu đồng nghĩa
        AugmentCheck --> SingleQuery: Nếu augment=false -> Dùng 1 câu duy nhất
        GeminiAugment --> EncodeVectors
        SingleQuery --> EncodeVectors
        
        EncodeVectors --> QdrantANN: Encode (BEiT-3 1024d hoặc CLIP 1280d) -> Qdrant ANN Cosine Search
        QdrantANN --> TopKFusion: Thuật toán topk_fusion() hợp nhất điểm cao nhất
    }

    state Metadata_Fuzzy_Branch {
        Hybrid_Text_Search --> CheckFilters: Có lọc ocr_text, asr_text, objects, detection?
        CheckFilters --> MongoSearch: Có -> MongoDB Fuzzy / Text Search
        CheckFilters --> NoFilter: Không -> Bỏ qua
    }

    TopKFusion --> MergeRRF: Hợp nhất ứng viên bằng Reciprocal Rank Fusion (RRF)
    MongoSearch --> MergeRRF
    NoFilter --> MergeRRF

    MergeRRF --> CheckTemporal: Có query2, query3 không?
    CheckTemporal --> TemporalSliding: Có -> Cửa sổ thời gian trượt offset ±10 frames
    CheckTemporal --> RerankingStage: Không -> Giữ nguyên thứ hạng
    TemporalSliding --> RerankingStage

    RerankingStage --> FetchFullDocs: RerankingService sắp xếp theo task_type -> Lấy full metadata từ MongoDB
    FetchFullDocs --> NormalizeDocs: Chuẩn hóa _normalize_doc() cho React UI
    NormalizeDocs --> ReturnResults: Trả về JSON {results: [...]}
    ReturnResults --> [*]
```

**Giải thích dễ hiểu:**
1. Khi người dùng nhập một câu tìm kiếm (ví dụ: *"Người dẫn chương trình áo đỏ"*), hệ thống tự động nhận diện tiếng Việt và dịch sang tiếng Anh.
2. Nếu bật tùy chọn tăng cường (`augment=true`), Gemini sẽ sinh thêm 5 câu đồng nghĩa tiếng Anh để tăng độ phủ tìm kiếm.
3. Câu chữ được mô hình **BEiT-3 (1024 chiều)** hoặc **CLIP (1280 chiều)** biến thành vector số thực.
4. Vector này được gửi lên **Qdrant** để so khớp với toàn bộ vector của các video.
5. Song song đó, nếu người dùng có nhập thêm chữ OCR hoặc từ khóa lời thoại ASR, **MongoDB** sẽ tìm kiếm trên văn bản.
6. Thuật toán **RRF (Reciprocal Rank Fusion)** gộp điểm cả hai nguồn lại, sau đó trả về danh sách khung hình chính xác nhất cho người dùng.

---

### 3.2. Sequence Diagram (POST /api/search)

```mermaid
sequenceDiagram
    autonumber
    actor Client as Frontend Web (Jobs.jsx)
    participant Router as router.py
    participant HybridSvc as HybridSearchService
    participant VectorSvc as VectorSearchService
    participant Encoders as BEiT3 / CLIP Encoders
    participant Qdrant as Qdrant Vector Store
    participant MongoRepo as MongoMetadataRepository
    participant RerankSvc as RerankingService

    Client->>Router: POST /api/search (query_text, model="clip", augment=true, top_k=50)
    Router->>HybridSvc: search(query1, model_name, augment, ...)
    
    rect rgb(240, 248, 255)
        note over HybridSvc, Qdrant: 1. Nhánh Vector Search
        HybridSvc->>VectorSvc: search(query, model_name="clip", augment=true)
        VectorSvc->>Encoders: translate_vi_to_en() + augment_query()
        Encoders-->>VectorSvc: [query_en_1, query_en_2, ..., query_en_5]
        VectorSvc->>Encoders: encode_text(queries)
        Encoders-->>VectorSvc: Ma trận vector (5, 1280)
        VectorSvc->>Qdrant: vector_search(query_vector, using="clip")
        Qdrant-->>VectorSvc: Danh sách ứng viên [(idx, score), ...]
        VectorSvc->>VectorSvc: _topk_fusion()
        VectorSvc-->>HybridSvc: Top-K Vector Candidates
    end

    rect rgb(255, 250, 240)
        note over HybridSvc, MongoRepo: 2. Nhánh Metadata Search
        HybridSvc->>MongoRepo: fuzzy_search(text=ocr_query, asr_text=asr_query)
        MongoRepo-->>HybridSvc: Top-K Fuzzy Candidates
    end

    HybridSvc->>HybridSvc: RRF Ranking (gộp điểm Vector + Fuzzy)
    HybridSvc->>MongoRepo: get_by_indices(topk_indices)
    MongoRepo-->>HybridSvc: Danh sách documents đầy đủ metadata
    HybridSvc-->>Router: docs

    Router->>RerankSvc: rerank_docs(docs, task_type=KIS)
    RerankSvc-->>Router: ranked_docs
    Router->>Router: _normalize_doc() định dạng hiển thị
    Router-->>Client: 200 OK {"results": [...], "count": N}
```

---

## 4. Bài toán Video QA: POST /api/qa/answer

### 4.1. Activity Diagram

```mermaid
stateDiagram-v2
    [*] --> ReceiveQA: Nhận POST /api/qa/answer (question, video_id_filter)
    
    state Keyword_Decomposition {
        ReceiveQA --> ExtractKeywords: _extract_keywords(question)
        ExtractKeywords --> BuildSubqueries: Tách tên riêng, từ viết hoa, cụm 2 từ (Bigrams), bỏ stop words
    }

    state MultiChannel_Retrieval {
        BuildSubqueries --> SearchOCR: Tìm kiếm MongoDB OCR theo các từ khóa thực thể
        BuildSubqueries --> SearchASR: Tìm kiếm MongoDB ASR lời thoại
        BuildSubqueries --> SearchSemantic: Tìm kiếm Qdrant Vector ngữ nghĩa toàn câu hỏi
        
        SearchOCR --> Deduplicate: Gộp và loại trùng lặp theo idx
        SearchASR --> Deduplicate
        SearchSemantic --> Deduplicate
    }

    state Context_Aggregation {
        Deduplicate --> BuildContext: Gom Top-10 khung hình có độ khớp cao nhất
        BuildContext --> FormatContextText: Ghép chuỗi: [Video ID, Frame ID, OCR Text, ASR Speech]
    }

    state LLM_VQA_Inference {
        FormatContextText --> CallGemini: Gửi Prompt tới Gemini LLM (gemini-2.0-flash)
        CallGemini --> ParseAnswerAndEvidence: Trích xuất: <ĐÁP ÁN NGẮN GỌN> | [Số thứ tự bằng chứng]
    }

    ParseAnswerAndEvidence --> GenerateSubmissionCode: Sinh mã nộp bài: QA-<answer>-<video_id>-<timestamp_ms>
    GenerateSubmissionCode --> ReturnQAResponse: Trả về JSON {answer, evidence_frame, submission_code}
    ReturnQAResponse --> [*]
```

**Giải thích dễ hiểu:**
1. Người dùng đặt câu hỏi tự nhiên (ví dụ: *"Người dẫn chương trình nam tên là gì?"*).
2. Hệ thống bóc tách từ khóa quan trọng và tìm kiếm đồng thời trên 3 kênh: **Chữ trên màn hình (OCR)**, **Lời thoại (ASR)** và **Ý nghĩa câu hỏi (Vector Qdrant)**.
3. Tổng hợp 10 đoạn thông tin bối cảnh liên quan nhất.
4. Chuyển toàn bộ bối cảnh vào mô hình **Gemini AI**, yêu cầu đọc và chỉ trả lời đúng **1 cụm từ ngắn nhất** (ví dụ: `"Vĩnh Phú"`), đồng thời chỉ ra frame nào chứa bằng chứng.
5. Tự động đóng gói mã nộp bài chuẩn quy chế AIC: `QA-Vĩnh Phú-L21_V001-41880`.

---

### 4.2. Sequence Diagram (POST /api/qa/answer)

```mermaid
sequenceDiagram
    autonumber
    actor Client as Frontend Web (Tab Q&A)
    participant Router as router.py
    participant QASvc as QAAnsweringService
    participant OCRSvc as OCRSearchService
    participant ASRSvc as ASRSearchService
    participant HybridSvc as HybridSearchService
    participant Gemini as Gemini LLM (gemini-2.0-flash)

    Client->>Router: POST /api/qa/answer (question="MC nam tên là gì?", video_id_filter="L21_V001")
    Router->>QASvc: answer_question(question, video_id_filter)
    
    QASvc->>QASvc: _extract_keywords() -> ['MC nam', 'tên']
    
    par Truy vấn đa kênh song song
        QASvc->>OCRSvc: search(ocr_query="MC nam", video_id)
        OCRSvc-->>QASvc: ocr_docs
    and
        QASvc->>ASRSvc: search(asr_query=question, video_id)
        ASRSvc-->>QASvc: asr_docs
    and
        QASvc->>HybridSvc: search(query1=question, video_id)
        HybridSvc-->>QASvc: hybrid_docs
    end

    QASvc->>QASvc: Gom nhóm & xây dựng context_items (Top-10 frames)
    QASvc->>Gemini: generate_content(prompt + context_str)
    Gemini-->>QASvc: "Vĩnh Phú | [1]"
    
    QASvc->>QASvc: Chọn frame bằng chứng & sinh mã: QA-Vĩnh Phú-L21_V001-41880
    QASvc-->>Router: result
    Router-->>Client: 200 OK {"answer": "Vĩnh Phú", "evidence_frame": {...}, "submission_code": "..."}
```

---

## 5. Bài toán TRAKE Alignment: POST /api/trake/align

### 5.1. Activity Diagram

```mermaid
stateDiagram-v2
    [*] --> ReceiveEvents: Nhận danh sách sự kiện [E1, E2, E3, E4]
    
    state Stage1_Video_Retrieval {
        ReceiveEvents --> EncodeAllEvents: Dịch & Encode từng Event thành vector 1280/1024d
        EncodeAllEvents --> QueryQdrantEachEvent: Tìm kiếm Top-100 frames tương đồng cho từng Event
        QueryQdrantEachEvent --> GroupByVideoID: Gom nhóm kết quả theo từng video_id
        GroupByVideoID --> CalculateCoverageAndScore: Tính Coverage Ratio (% event xuất hiện) + Avg Score
        CalculateCoverageAndScore --> SelectBestVideo: Chọn 1 Video ID duy nhất có điểm cao nhất (Coverage x 0.6 + Score x 0.4)
    }

    state Stage2_Temporal_Alignment {
        SelectBestVideo --> FetchVideoTimeline: Lấy toàn bộ danh sách keyframe của video đã chọn từ MongoDB
        FetchVideoTimeline --> SortChronological: Sắp xếp khung hình theo thời gian tăng dần (frame_stamp)
        SortChronological --> ComputeSimilarityMatrix: Tính ma trận tương đồng giữa E1..E4 với từng frame trong video
        ComputeSimilarityMatrix --> MonotonicForwardSearch: Căn chỉnh tuần tự đảm bảo: Time(E1) < Time(E2) < Time(E3) < Time(E4)
    }

    MonotonicForwardSearch --> FormatAlignedEvents: Trích xuất frame_id, timestamp_ms cho từng Event
    FormatAlignedEvents --> BuildSubmissionCode: Sinh mã nộp bài: TR-<video_id>-<f1,f2,f3,f4>
    BuildSubmissionCode --> ReturnTRAKEResponse: Trả về JSON kết quả
    ReturnTRAKEResponse --> [*]
```

**Giải thích dễ hiểu:**
1. **Giai đoạn 1 (Tìm Video)**: Người dùng nhập chuỗi sự kiện (ví dụ: *1. Chạy đà $\rightarrow$ 2. Giậm nhảy $\rightarrow$ 3. Bay qua xà $\rightarrow$ 4. Tiếp đất*). Hệ thống tìm kiếm tất cả các video và chọn ra **đúng 1 video duy nhất** chứa đầy đủ cả 4 hành động này.
2. **Giai đoạn 2 (Căn chỉnh thời gian)**: Lấy toàn bộ các khung hình của video đó từ đầu đến cuối, thuật toán căn chỉnh sẽ chọn ra 4 khung hình đẹp nhất đại diện cho 4 sự kiện, đảm bảo **thời gian diễn ra phải liên tục tiến về phía trước ($Frame_1 < Frame_2 < Frame_3 < Frame_4$)**.

---

### 5.2. Sequence Diagram (POST /api/trake/align)

```mermaid
sequenceDiagram
    autonumber
    actor Client as Frontend Web (Tab TRAKE)
    participant Router as router.py
    participant TrakeSvc as TRAKEAlignmentService
    participant Encoders as Encoders (BEiT3 / CLIP)
    participant Qdrant as Qdrant Vector Store
    participant MongoRepo as MongoMetadataRepository

    Client->>Router: POST /api/trake/align (event_descriptions=[E1, E2, E3, E4])
    Router->>TrakeSvc: process_trake(event_descriptions)

    rect rgb(240, 255, 240)
        note over TrakeSvc, Qdrant: GIAI ĐOẠN 1: TÌM 1 VIDEO PHÙ HỢP NHẤT
        TrakeSvc->>Encoders: encode_text([E1, E2, E3, E4])
        Encoders-->>TrakeSvc: [vec_E1, vec_E2, vec_E3, vec_E4]
        
        loop Với từng Event
            TrakeSvc->>Qdrant: vector_search(vec_E_i, k=100)
            Qdrant-->>TrakeSvc: candidate frames
        end
        TrakeSvc->>TrakeSvc: Gom nhóm theo video_id & tính Coverage Score
        TrakeSvc->>TrakeSvc: Chọn Video tốt nhất (Ví dụ: "L21_V005")
    end

    rect rgb(255, 245, 238)
        note over TrakeSvc, MongoRepo: GIAI ĐOẠN 2: CĂN CHỈNH TIMELINE KHUNG HÌNH
        TrakeSvc->>MongoRepo: get_by_video_id("L21_V005")
        MongoRepo-->>TrakeSvc: Toàn bộ danh sách keyframe của video
        TrakeSvc->>TrakeSvc: Tính ma trận Similarity[Event_i, Frame_j]
        TrakeSvc->>TrakeSvc: Căn chỉnh thứ tự thời gian: f_1 < f_2 < f_3 < f_4
    end

    TrakeSvc->>TrakeSvc: Sinh mã nộp bài: TR-L21_V005-120,245,360,480
    TrakeSvc-->>Router: result
    Router-->>Client: 200 OK {"stage1_retrieval": {...}, "stage2_alignment": {...}, "submission": {...}}
```

---

## 6. Nhóm Quản trị Nạp Dữ liệu: POST /api/index

### 6.1. Activity Diagram
```mermaid
stateDiagram-v2
    [*] --> ReceiveIndexRequest: Nhận POST /api/index (doc JSON có idx, video_id, frame_id, ocr_text, vector...)
    ReceiveIndexRequest --> UpsertMongoDB: Lưu Metadata vào MongoDB (db.frames.update_one({idx}, doc, upsert=True))
    ReceiveIndexRequest --> CheckVector: Kiểm tra có kèm trường 'vector' không?
    CheckVector --> UseProvidedVector: Có -> Dùng vector được gửi kèm
    CheckVector --> DefaultVector: Không -> Dùng dummy vector 1024d
    UseProvidedVector --> UpsertQdrant: Lưu vào Qdrant (PointStruct(id=uuid, vector, payload))
    DefaultVector --> UpsertQdrant
    UpsertMongoDB --> ResponseCheck
    UpsertQdrant --> ResponseCheck
    ResponseCheck --> ReturnIndexResult: Trả về {"ok": true, "idx": idx, "point_id": str(idx)}
    ReturnIndexResult --> [*]
```

### 6.2. Sequence Diagram
```mermaid
sequenceDiagram
    autonumber
    actor Client as Ingestion Script / Client
    participant Router as router.py
    participant MongoRepo as MongoMetadataRepository
    participant Qdrant as Qdrant Vector Store

    Client->>Router: POST /api/index (doc payload)
    Router->>MongoRepo: upsert_frame(doc)
    MongoRepo-->>Router: True
    Router->>Qdrant: upsert_point(idx, vector, payload=doc)
    Qdrant-->>Router: True
    Router-->>Client: 200 OK {"ok": true, "idx": 1500, "point_id": "1500"}
```
