# Kiến trúc Hệ thống & Toàn bộ Sơ đồ Hoạt động (Activity Diagrams) / Sơ đồ Tuần tự (Sequence Diagrams) — AIC-2026

Tài liệu này tổng hợp toàn bộ các sơ đồ thiết kế kỹ thuật của hệ thống Backend **AIC-2026 MVP** kèm lời giải thích chi tiết, trực quan và dễ hiểu cho từng bài toán.

---

## Mục lục
1. [Sơ đồ Kiến trúc Tổng thể Hệ thống (System Architecture)](#1-sơ-đồ-kiến-trúc-tổng-thể-hệ-thống)
2. [Pipeline Nạp Dữ liệu (Data Ingestion Pipeline)](#2-pipeline-nạp-dữ-liệu-scripts-ingest-data)
3. [Bài toán 1: Textual KIS & Hybrid Search (POST /api/search)](#3-bài-toán-1-textual-kis--hybrid-search-post-apisearch)
4. [Bài toán 2: Video Question Answering (POST /api/qa/answer)](#4-bài-toán-2-video-question-answering-post-apiqaanswer)
5. [Bài toán 3: TRAKE Temporal Event Alignment (POST /api/trake/align)](#5-bài-toán-3-bài-toán-trake-temporal-alignment-post-apitrakealign)
6. [Các Endpoint Tiện ích & Quản trị (GET /api/videos & POST /api/index)](#6-các-endpoint-tiện-ích--quản-trị-hệ-thống)

---

## 1. Sơ đồ Kiến trúc Tổng thể Hệ thống

Hệ thống được xây dựng theo mô hình **Clean Architecture (Kiến trúc phân tầng sạch)** và **Dependency Injection**, phân tách rõ rệt giữa giao diện, tầng nghiệp vụ logic và tầng lưu trữ dữ liệu:

```mermaid
flowchart TB
    subgraph UI_Layer ["Tầng Giao diện (Presentation Layer)"]
        UI["React Web Frontend (Jobs.jsx / api.js)"]
    end

    subgraph Handler_Layer ["Tầng Điều phối API (FastAPI Router)"]
        Router["app/handler/router.py<br>(Endpoints: /search, /qa/answer, /trake/align, /videos, /health)"]
    end

    subgraph Service_Layer ["Tầng Nghiệp vụ (Application Services)"]
        direction TB
        HybridSvc["HybridSearchService<br>(Hợp nhất Vector + Fuzzy + Temporal Window)"]
        VectorSvc["VectorSearchService<br>(Dịch thuật + Augment + Encode + Fusion)"]
        QASvc["QAAnsweringService<br>(Phân tích câu hỏi + Trích xuất ngữ cảnh + LLM VQA)"]
        TrakeSvc["TRAKEAlignmentService<br>(Truy xuất Video + Căn chỉnh thứ tự thời gian)"]
        RerankSvc["RerankingService<br>(Tái sắp xếp theo chuẩn bài thi KIS/QA/TRAKE)"]
        OCRSvc["OCRSearchService"]
        ASRSvc["ASRSearchService"]
        SimilarSvc["SimilarSearchService"]
    end

    subgraph Infra_Layer ["Tầng Hạ tầng & CSDL (Infrastructure Layer)"]
        direction TB
        Encoders["AI Encoders (encoders.py)<br>• BEiT-3 (1024d)<br>• OpenCLIP ViT-bigG-14 (1280d)<br>• GoogleTranslator & Gemini LLM"]
        Qdrant[("Qdrant Vector Database<br>Collection: aic2026_keyframes<br>• Named Vector 'beit3': 1024d<br>• Named Vector 'clip': 1280d")]
        MongoDB[("MongoDB Database (aic2026)<br>• Collection 'frames' (Metadata, OCR, Objects)<br>• Collection 'asr' (Lời thoại, mốc thời gian)")]
    end

    UI -->|"HTTP JSON Request"| Router
    Router --> HybridSvc
    Router --> QASvc
    Router --> TrakeSvc
    Router --> OCRSvc
    Router --> ASRSvc
    Router --> SimilarSvc

    HybridSvc --> VectorSvc
    HybridSvc --> RerankSvc
    HybridSvc --> MongoDB
    VectorSvc --> Encoders
    VectorSvc --> Qdrant

    QASvc --> OCRSvc
    QASvc --> ASRSvc
    QASvc --> HybridSvc
    QASvc --> Encoders

    TrakeSvc --> Encoders
    TrakeSvc --> Qdrant
    TrakeSvc --> MongoDB

    OCRSvc --> MongoDB
    ASRSvc --> MongoDB
    SimilarSvc --> Qdrant
    SimilarSvc --> MongoDB

    Router -->|"HTTP JSON Response"| UI
```

---

## 2. Pipeline Nạp Dữ liệu (Scripts Ingest Data)

Script `scripts/ingest_data.py` tự động đọc các nguồn dữ liệu vector và metadata có sẵn trên máy để nạp đồng thời vào Qdrant và MongoDB.

### Activity Diagram
```mermaid
stateDiagram-v2
    [*] --> StartIngestion: Chạy python scripts/ingest_data.py
    StartIngestion --> CheckFlags: Kiểm tra tham số (--batch, --drop, --skip-qdrant, --skip-mongo)
    
    state Init_DB {
        CheckFlags --> DropOld: Nếu có --drop -> Xóa collection cũ
        CheckFlags --> CreateSchema: Nếu không -> Giữ nguyên
        DropOld --> CreateSchema
        CreateSchema --> SetupQdrant: Tạo Qdrant Named Vectors (beit3: 1024d, clip: 1280d)
        CreateSchema --> SetupMongo: Tạo MongoDB Index trên idx, video_id
    }

    state Process_Batch_Lxx {
        SetupQdrant --> LoadBEiT3: Đọc file embedding-26/Lxx.npy (N, 1024)
        SetupMongo --> LoadBEiT3
        LoadBEiT3 --> IterateVideos: Duyệt từng video Lxx_Vyyy trong batch
        
        IterateVideos --> ReadMetadata: 1. Đọc metadata/Lxx_Vyyy.json (num_frames)
        ReadMetadata --> ReadOCR: 2. Đọc ocr/metadata/Lxx_Vyyy.json -> Merge trường ocr_text
        ReadOCR --> InsertMongoFrames: 3. Chèn vào MongoDB db.frames
        
        ReadOCR --> ReadASR: 4. Đọc metadata_asr_clean/Lxx_Vyyy.json
        ReadASR --> InsertMongoASR: 5. Chèn lời thoại vào MongoDB db.asr
        
        ReadMetadata --> SliceBEiT3: 6. Slice BEiT-3: beit3_all[offset : offset + num_frames]
        ReadMetadata --> LoadCLIP: 7. Đọc CLIP pe_core/Lxx/Lxx_Vyyy.npy (M, 1280)
        
        SliceBEiT3 --> UpsertQdrantPoints: 8. Ghép vector {beit3: 1024d, clip: 1280d} + payload
        LoadCLIP --> UpsertQdrantPoints
        UpsertQdrantPoints --> UpdateOffset: Cập nhật offset += num_frames
        UpdateOffset --> IterateVideos: Tiếp tục video kế tiếp
    }

    IterateVideos --> SummaryReport: Đã duyệt xong toàn bộ các batches L21-L30
    SummaryReport --> [*]: Kết thúc nạp dữ liệu thành công
```

---

## 3. Bài toán 1: Textual KIS & Hybrid Search (`POST /api/search`)

* **Mục tiêu bài toán**: Người dùng nhập câu mô tả nội dung hoặc văn bản OCR/ASR, hệ thống trả về danh sách khung hình `(video_id, frame_id)` có độ khớp cao nhất, tối ưu chỉ số $R@k$.

### 3.1. Activity Diagram (Sơ đồ Hoạt động)

```mermaid
stateDiagram-v2
    [*] --> ReceiveRequest: Nhận Request POST /api/search
    ReceiveRequest --> ParseParams: Đọc tham số tiếng Việt (query_text, ocr_query, asr_query, model, augment, top_k)
    
    state Parallel_Retrieval {
        state Vector_Retrieval_Branch {
            ParseParams --> CheckAugmentation: Kiểm tra tùy chọn augment
            CheckAugmentation --> LLMAugment: augment=True -> Gemini sinh 5 câu biến thể TIẾNG VIỆT đồng nghĩa
            CheckAugmentation --> DirectQuery: augment=False -> Dùng 1 câu tiếng Việt gốc
            
            LLMAugment --> AI_Encoding: Đưa danh sách câu tiếng Việt qua Model AI (BEiT-3 1024d hoặc CLIP 1280d)
            DirectQuery --> AI_Encoding
            
            AI_Encoding --> QdrantANNQuery: Gửi vector truy vấn lên Qdrant ANN Cosine Search
            QdrantANNQuery --> TopKFusionMerge: Thuật toán topk_fusion() lấy điểm tương đồng cao nhất cho từng frame
        }

        state Metadata_Retrieval_Branch {
            ParseParams --> CheckMetadataFilters: Có tham số ocr_query, asr_query, objects, detection?
            CheckMetadataFilters --> MongoFuzzyQuery: Có -> Thực hiện MongoDB Search ($search Atlas hoặc Regex)
            CheckMetadataFilters --> EmptyFuzzyList: Không -> Trả về danh sách rỗng
        }
    }

    TopKFusionMerge --> ReciprocalRankFusion: Hợp nhất ứng viên bằng Reciprocal Rank Fusion (RRF)
    MongoFuzzyQuery --> ReciprocalRankFusion
    EmptyFuzzyList --> ReciprocalRankFusion

    state Temporal_Sliding_Window {
        ReciprocalRankFusion --> CheckMultiQuery: Có tham số query2, query3 không?
        CheckMultiQuery --> ApplySlidingWindow: Có -> Tính điểm chuỗi sự kiện trượt theo thời gian (offset ±10 frames)
        CheckMultiQuery --> PassResults: Không -> Giữ nguyên xếp hạng RRF
        ApplySlidingWindow --> PassResults
    }

    PassResults --> FetchMongoDBDocs: Lấy chi tiết metadata (path, video_url, fps, frame_stamp) từ MongoDB
    FetchMongoDBDocs --> TaskReranking: RerankingService sắp xếp tối ưu cho bài toán KIS
    TaskReranking --> FormatResponse: Chuẩn hóa _normalize_doc() cho React UI
    FormatResponse --> [*]: Trả về JSON {results: [...], count: N}
```

#### Giải thích luồng hoạt động dễ hiểu:
1. **Tiếp nhận & Tăng cường câu chữ Tiếng Việt**: Người dùng gõ câu tiếng Việt tự nhiên (ví dụ: *"Hai người dẫn chương trình thời sự"*). Nếu bật `augment=true`, Gemini AI sẽ sinh thêm 5 câu tiếng Việt biến thể đồng nghĩa để mở rộng phạm vi tìm kiếm.
2. **Biến thành Vector trực tiếp**: Đưa trực tiếp câu tiếng Việt qua mô hình **BEiT-3 (1024 chiều)** hoặc **CLIP (1280 chiều)** để chuyển thành vector số thực.
3. **So khớp Qdrant**: Bắn vector vào Qdrant để so sánh góc Cosine với toàn bộ các khung hình đã có trong CSDL.
4. **Tìm kiếm Text trên MongoDB**: Nếu người dùng nhập thêm chữ OCR trên màn hình hoặc từ khóa lời thoại ASR, MongoDB sẽ tìm kiếm song song trên dữ liệu tiếng Việt.
5. **Hợp nhất điểm (RRF Ranking)**: Kết hợp điểm từ cả Qdrant và MongoDB theo công thức $\text{Score} = \frac{1}{100 + \text{Rank}_{\text{vec}}} + \frac{1}{100 + \text{Rank}_{\text{mongo}}}$.
6. **Cửa sổ thời gian trượt (Temporal Window)**: Nếu người dùng nhập chuỗi nhiều sự kiện (`query1` $\rightarrow$ `query2` $\rightarrow$ `query3`), hệ thống sẽ thưởng điểm cho các khung hình nằm sát nhau trong khoảng $\pm 10$ frames.
7. **Trả kết quả**: Lấy đầy đủ ảnh, đường dẫn, URL video từ MongoDB và hiển thị lên giao diện Web.

---

### 3.2. Sequence Diagram (Sơ đồ Tuần tự)

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng (Giao diện Web)
    participant Router as router.py (POST /api/search)
    participant HybridSvc as HybridSearchService
    participant VectorSvc as VectorSearchService
    participant Encoders as Encoders (BEiT-3 / CLIP / Jina)
    participant Qdrant as Qdrant Vector Store
    participant MongoRepo as MongoMetadataRepository
    participant RerankSvc as RerankingService

    User->>Router: Gửi truy vấn {query_text: "MC thời sự", model: "clip", augment: true, top_k: 50}
    Router->>HybridSvc: search(query1="MC thời sự", model_name="clip", augment=True, k=50)
    
    rect rgb(240, 248, 255)
        Note over HybridSvc, Qdrant: 1. Nhánh Vector Semantic Search (100% Tiếng Việt)
        HybridSvc->>VectorSvc: search(query="MC thời sự", model_name="clip", augment=True)
        VectorSvc->>Encoders: augment_query("MC thời sự") -> [Query_VI_1, Query_VI_2, ..., Query_VI_5]
        VectorSvc->>Encoders: encode_text([Queries Tiếng Việt]) -> Ma trận vector (5, 1280)
        
        loop Với từng câu vector
            VectorSvc->>Qdrant: vector_search(vec, using="clip", limit=50)
            Qdrant-->>VectorSvc: [(idx_1, score_1), (idx_2, score_2), ...]
        end
        
        VectorSvc->>VectorSvc: _topk_fusion() -> Hợp nhất điểm cao nhất
        VectorSvc-->>HybridSvc: Top-K Vector Candidates
    end

    rect rgb(255, 250, 240)
        Note over HybridSvc, MongoRepo: 2. Nhánh Metadata Fuzzy Search
        HybridSvc->>MongoRepo: fuzzy_search(text=ocr_query, asr_text=asr_query, k=50)
        MongoRepo-->>HybridSvc: Top-K Mongo Candidates
    end

    HybridSvc->>HybridSvc: RRF Ranking (gộp điểm Vector + Mongo)
    HybridSvc->>MongoRepo: get_by_indices(topk_indices)
    MongoRepo-->>HybridSvc: Danh sách documents đầy đủ metadata
    HybridSvc-->>Router: docs

    Router->>RerankSvc: rerank_docs(docs, task_type=KIS)
    RerankSvc-->>Router: ranked_docs
    Router->>Router: _normalize_doc() (chuẩn hóa dữ liệu cho React)
    Router-->>User: 200 OK {"results": [...], "count": 50}
```

---

## 4. Bài toán 2: Video Question Answering (`POST /api/qa/answer`)

* **Mục tiêu bài toán**: Người dùng đặt câu hỏi tự nhiên về video (ví dụ: *"Người dẫn chương trình nam tên là gì?"*), hệ thống tự động suy luận ra **1 đáp án ngắn gọn nhất** (ví dụ: `"Vĩnh Phú"`), chỉ ra khung hình bằng chứng và sinh mã nộp bài: `QA-<answer>-<video_id>-<timestamp_ms>`.

### 4.1. Activity Diagram (Sơ đồ Hoạt động)

```mermaid
stateDiagram-v2
    [*] --> ReceiveQuestion: Nhận Request POST /api/qa/answer (question, video_id_filter)
    
    state Intent_Parsing_And_Keyword_Extraction {
        ReceiveQuestion --> CleanQuestionText: Làm sạch chuỗi câu hỏi
        CleanQuestionText --> ExtractEntities: _extract_keywords(): Tách tên riêng, từ viết hoa, danh từ
        ExtractEntities --> GenerateBigrams: Tạo cụm 2 từ liền kề & loại bỏ stop words tiếng Việt
    }

    state MultiChannel_Evidence_Retrieval {
        GenerateBigrams --> OCR_Search_Channel: Kênh 1: MongoDB Text Search trên chữ OCR trong ảnh
        GenerateBigrams --> ASR_Search_Channel: Kênh 2: MongoDB Search trên transcript lời thoại ASR
        GenerateBigrams --> Semantic_Search_Channel: Kênh 3: Qdrant Vector Search theo ngữ nghĩa toàn câu hỏi
        
        OCR_Search_Channel --> MergeCandidatePool: Gộp danh sách khung hình ứng viên
        ASR_Search_Channel --> MergeCandidatePool
        Semantic_Search_Channel --> MergeCandidatePool
        
        MergeCandidatePool --> DeduplicateByIdx: Loại bỏ trùng lặp và lấy Top-10 Keyframes tốt nhất
    }

    state Context_Building {
        DeduplicateByIdx --> AssembleContext: Xây dựng chuỗi văn bản bối cảnh:
        AssembleContext --> FormatPrompt: [1] Video: L21_V001, Frame: 1047, OCR: 'BTV VĨNH PHÚ', ASR: '...'
    }

    state LLM_VQA_Reasoning {
        FormatPrompt --> CallGeminiVQA: Gửi Prompt sang Gemini LLM (gemini-2.0-flash)
        CallGeminiVQA --> ParseLLMOutput: Phân tích kết quả: <ĐÁP ÁN NGẮN GỌN> | [Số thứ tự bằng chứng]
    }

    ParseLLMOutput --> SelectEvidenceFrame: Xác định chính xác frame_id, video_id, timestamp_ms
    SelectEvidenceFrame --> BuildQASubmissionCode: Tạo mã nộp bài: QA-[Answer]-[video_id]-[timestamp_ms]
    BuildQASubmissionCode --> ReturnQAResponse: Trả về JSON {answer, evidence_frame, submission_code}
    ReturnQAResponse --> [*]
```

#### Giải thích luồng hoạt động dễ hiểu:
1. **Phân tích câu hỏi**: Tách các thực thể quan trọng (ví dụ: câu hỏi *"MC nam dẫn chương trình tên gì?"* sẽ được bóc tách từ khóa: `MC nam`, `dẫn chương trình`, `tên`).
2. **Truy vấn đa kênh**: Tìm kiếm đồng thời trong **chữ xuất hiện trên video (OCR)**, **lời nói của nhân vật (ASR)** và **nội dung hình ảnh (Vector Qdrant)**.
3. **Gom bối cảnh**: Lấy 10 khung hình có độ liên quan cao nhất và ghép lại thành một đoạn văn bản tóm tắt bối cảnh.
4. **Hỏi đáp qua AI (Gemini)**: Đưa bối cảnh và câu hỏi cho Gemini LLM, yêu cầu trả lời đúng 1 cụm từ ngắn nhất (không giải thích dài dòng) và chỉ ra frame nào là bằng chứng xác thực.
5. **Đóng gói mã nộp bài**: Tự động ghép chuỗi nộp bài chuẩn quy chế AIC: `QA-Vĩnh Phú-L21_V001-41880`.

---

### 4.2. Sequence Diagram (Sơ đồ Tuần tự)

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng (Tab Q&A)
    participant Router as router.py (POST /api/qa/answer)
    participant QASvc as QAAnsweringService
    participant OCRSvc as OCRSearchService
    participant ASRSvc as ASRSearchService
    participant HybridSvc as HybridSearchService
    participant Gemini as Gemini LLM (gemini-2.0-flash)

    User->>Router: Gửi câu hỏi {question: "MC nam tên là gì?", video_id_filter: "L21_V001"}
    Router->>QASvc: answer_question(question, video_id_filter)
    
    QASvc->>QASvc: _extract_keywords() -> ['MC nam', 'tên']
    
    par Truy vấn đa kênh đồng thời
        QASvc->>OCRSvc: search(ocr_query="MC nam", video_id="L21_V001")
        OCRSvc-->>QASvc: ocr_docs (chứa text OCR trên hình)
    and
        QASvc->>ASRSvc: search(asr_query="MC nam tên là gì?", video_id="L21_V001")
        ASRSvc-->>QASvc: asr_docs (chứa transcript lời thoại)
    and
        QASvc->>HybridSvc: search(query1="MC nam tên là gì?", video_id="L21_V001")
        HybridSvc-->>QASvc: hybrid_docs (chứa các frame tương đồng ngữ nghĩa)
    end

    QASvc->>QASvc: Gộp danh sách, loại trùng & lấy Top-10 Context Items
    QASvc->>Gemini: Gửi Prompt (Context + Question + Quy tắc trích xuất 1 từ)
    Gemini-->>QASvc: "Vĩnh Phú | [1]"

    QASvc->>QASvc: Trích xuất answer="Vĩnh Phú", Evidence Frame=Doc[0]
    QASvc->>QASvc: Sinh mã nộp bài: QA-Vĩnh Phú-L21_V001-41880
    QASvc-->>Router: Kết quả đầy đủ {answer, evidence_frame, submission_code, candidate_frames}
    Router-->>User: 200 OK
```

---

## 5. Bài toán 3: Bài toán TRAKE Temporal Alignment (`POST /api/trake/align`)

* **Mục tiêu bài toán**: Người dùng nhập chuỗi sự kiện nối tiếp nhau $[E_1, E_2, E_3, E_4]$, hệ thống thực hiện 2 giai đoạn:
  - **Giai đoạn 1**: Tìm ra đúng **1 video duy nhất** chứa toàn bộ các sự kiện.
  - **Giai đoạn 2**: Căn chỉnh chọn ra đúng 4 khung hình $(f_1, f_2, f_3, f_4)$ sao cho thời gian diễn ra luôn tiến về phía trước: $\text{Time}(f_1) < \text{Time}(f_2) < \text{Time}(f_3) < \text{Time}(f_4)$.

### 5.1. Activity Diagram (Sơ đồ Hoạt động)

```mermaid
stateDiagram-v2
    [*] --> ReceiveTRAKE: Nhận danh sách sự kiện [E1, E2, E3, E4]
    
    state Stage1_Video_Retrieval {
        ReceiveTRAKE --> EncodeAllEvents: Encode trực tiếp từng sự kiện tiếng Việt thành vector 1280/1024d
        EncodeAllEvents --> SearchQdrantEachEvent: Tìm kiếm Top-100 frames ứng viên trên Qdrant cho từng sự kiện E1..E4
        SearchQdrantEachEvent --> GroupCandidatesByVideo: Gom nhóm kết quả theo từng video_id
        
        GroupCandidatesByVideo --> CalculateCoverageRatio: Tính Coverage Ratio (Số lượng sự kiện xuất hiện trong video / Tổng số sự kiện)
        CalculateCoverageRatio --> CalculateAverageScore: Tính điểm tương đồng trung bình của các sự kiện
        CalculateAverageScore --> ComputeTotalVideoScore: Điểm tổng hợp = (Coverage x 0.6) + (AvgScore x 0.4)
        ComputeTotalVideoScore --> SelectTop1Video: Chọn 1 Video ID duy nhất có điểm cao nhất
    }

    state Stage2_Temporal_Alignment {
        SelectTop1Video --> FetchAllVideoKeyframes: Lấy toàn bộ danh sách keyframe của video đã chọn từ MongoDB
        FetchAllVideoKeyframes --> SortFramesChronological: Sắp xếp các khung hình theo thứ tự thời gian tăng dần (frame_stamp)
        
        SortFramesChronological --> BuildSimilarityMatrix: Tính ma trận tương đồng Similarity[Event_i, Frame_j]
        BuildSimilarityMatrix --> MonotonicForwardSearch: Thuật toán tìm kiếm tiến tuần tự (Forward Search):
        
        state Monotonic_Constraint {
            MonotonicForwardSearch --> PickFrame1: Chọn Frame 1 tối ưu cho E1 (Vùng: 0 -> N-3)
            PickFrame1 --> PickFrame2: Chọn Frame 2 tối ưu cho E2 (Vùng: Frame1+1 -> N-2)
            PickFrame2 --> PickFrame3: Chọn Frame 3 tối ưu cho E3 (Vùng: Frame2+1 -> N-1)
            PickFrame3 --> PickFrame4: Chọn Frame 4 tối ưu cho E4 (Vùng: Frame3+1 -> N)
        }
    }

    PickFrame4 --> FormatAlignedEventsData: Trích xuất thông tin frame_id, timestamp_ms, đường dẫn ảnh
    FormatAlignedEventsData --> BuildTRAKESubmissionCode: Tạo mã nộp bài: TR-[video_id]-[f1,f2,f3,f4]
    BuildTRAKESubmissionCode --> ReturnTRAKEResponse: Trả về JSON kết quả
    ReturnTRAKEResponse --> [*]
```

#### Giải thích luồng hoạt động dễ hiểu:
1. **Giai đoạn 1 (Truy xuất Video)**:
   - Hệ thống chuyển đổi các câu mô tả hành động (ví dụ: *1. Chạy đà $\rightarrow$ 2. Giậm nhảy $\rightarrow$ 3. Bay qua xà $\rightarrow$ 4. Tiếp đất*) thành các vector đặc trưng.
   - Tìm kiếm trên Qdrant và tính điểm độ phủ (**Coverage Score**): Video nào chứa được càng nhiều hành động trong chuỗi thì điểm càng cao $\rightarrow$ Chọn ra **1 Video xuất sắc nhất**.
2. **Giai đoạn 2 (Căn chỉnh thời gian)**:
   - Lấy toàn bộ các khung hình của video đã chọn theo trục thời gian từ đầu đến cuối video.
   - Thuật toán căn chỉnh sẽ lần lượt chọn ra khung hình đẹp nhất cho Sự kiện 1, sau đó tìm khung hình cho Sự kiện 2 ở **các giây tiếp theo**, đảm bảo **thời gian của chuỗi sự kiện không bao giờ bị nhảy lùi về quá khứ** ($f_1 < f_2 < f_3 < f_4$).
3. **Mã nộp bài**: Tự động sinh mã `TR-L21_V005-120,245,360,480`.

---

### 5.2. Sequence Diagram (Sơ đồ Tuần tự)

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng (Tab TRAKE)
    participant Router as router.py (POST /api/trake/align)
    participant TrakeSvc as TRAKEAlignmentService
    participant Encoders as Encoders (BEiT-3 / CLIP)
    participant Qdrant as Qdrant Vector Store
    participant MongoRepo as MongoMetadataRepository

    User->>Router: Gửi chuỗi sự kiện {event_descriptions: [E1, E2, E3, E4]}
    Router->>TrakeSvc: process_trake(event_descriptions)

    rect rgb(240, 255, 240)
        Note over TrakeSvc, Qdrant: GIAI ĐOẠN 1: TÌM 1 VIDEO TỐT NHẤT (VIDEO RETRIEVAL)
        TrakeSvc->>Encoders: encode_text([E1, E2, E3, E4])
        Encoders-->>TrakeSvc: [vec_E1, vec_E2, vec_E3, vec_E4]
        
        loop Với từng sự kiện E_i
            TrakeSvc->>Qdrant: vector_search(vec_E_i, k=100)
            Qdrant-->>TrakeSvc: Danh sách frame ứng viên kèm điểm tương đồng
        end
        
        TrakeSvc->>TrakeSvc: Gom nhóm theo video_id, tính Coverage Score & Avg Score
        TrakeSvc->>TrakeSvc: Chọn video có điểm cao nhất (Ví dụ: "L21_V005")
    end

    rect rgb(255, 245, 238)
        Note over TrakeSvc, MongoRepo: GIAI ĐOẠN 2: CĂN CHỈNH THỜI GIAN (TEMPORAL ALIGNMENT)
        TrakeSvc->>MongoRepo: get_by_indices(candidate keyframe indices)
        MongoRepo-->>TrakeSvc: Metadata của các keyframe ứng viên
        
        TrakeSvc->>TrakeSvc: Sắp xếp frame theo thời gian tăng dần
        TrakeSvc->>TrakeSvc: Tính ma trận Similarity[Event_i, Frame_j]
        TrakeSvc->>TrakeSvc: Căn chỉnh tuần tự đảm bảo: Frame_1 < Frame_2 < Frame_3 < Frame_4
    end

    TrakeSvc->>TrakeSvc: Sinh mã nộp bài: TR-L21_V005-120,245,360,480
    TrakeSvc-->>Router: Kết quả {stage1_retrieval, stage2_alignment, submission}
    Router-->>User: 200 OK
```

---

## 6. Các Endpoint Tiện ích & Quản trị Hệ thống

### 6.1. GET /api/videos (Lấy danh sách Video)
```mermaid
sequenceDiagram
    autonumber
    actor Client as Frontend Web
    participant Router as router.py
    participant MongoRepo as MongoMetadataRepository
    participant DB as MongoDB (Collection frames)

    Client->>Router: GET /api/videos
    Router->>MongoRepo: list_video_ids()
    MongoRepo->>DB: collection.distinct("video_id")
    DB-->>MongoRepo: ["L21_V001", "L21_V002", "L21_V003", ...]
    MongoRepo-->>Router: video_ids đã sắp xếp
    Router-->>Client: 200 OK {"video_ids": [...], "total": N}
```

---

### 6.2. POST /api/index (Nạp khung hình đơn)
```mermaid
sequenceDiagram
    autonumber
    actor Client as Client / Test Suite
    participant Router as router.py (POST /api/index)
    participant MongoRepo as MongoMetadataRepository
    participant Qdrant as Qdrant Vector Store
    participant DB as MongoDB

    Client->>Router: POST /api/index (doc payload có idx, video_id, frame_id, ocr_text, vector...)
    Router->>MongoRepo: upsert_frame(doc)
    MongoRepo->>DB: update_one({"idx": idx}, {"$set": doc}, upsert=True)
    DB-->>MongoRepo: Acknowledged
    MongoRepo-->>Router: True
    
    Router->>Qdrant: upsert_point(idx, vector, payload=doc)
    Qdrant-->>Router: True
    
    Router-->>Client: 200 OK {"ok": true, "idx": idx, "point_id": str(idx)}
```
