# AIC 2026 Video Retrieval

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Multi-modal video retrieval system for the AIC 2026 contest: FastAPI, Qdrant, MongoDB and a React UI.

## Table of Contents

- [Background](#background)
- [Features](#features)
- [Architecture](#architecture)
- [Install](#install)
- [Usage](#usage)
- [Testing](#testing)
- [Documentation](#documentation)
- [Known limitations](#known-limitations)
- [Maintainers](#maintainers)
- [Acknowledgments](#acknowledgments)
- [Contributing](#contributing)
- [License](#license)

## Background

This repository is a team's entry for the AI Challenge TP.HCM 2026 (AIC 2026) video retrieval contest. The system searches keyframes extracted from contest videos and supports the three contest tasks:

1. **Textual KIS (Known-Item Search)**: find one exact frame from a natural-language description, optionally combined with text seen on screen (OCR) and spoken text (ASR).
2. **Video Q&A**: retrieve evidence frames for a question and show the ASR transcript around each frame so the user can read off the answer. The backend returns candidate frames and a submission code; it does not generate the answer itself.
3. **TRAKE (temporal event alignment)**: given an ordered list of events, select one frame per event so that frame times strictly increase.

The backend can embed text queries with three models, selected by the `ACTIVE_MODEL` setting:

| `ACTIVE_MODEL` | Model | Vector size | Query language handling |
| --- | --- | --- | --- |
| `jina` (default) | Jina Embeddings v5 Omni Small | 1024 | Multilingual, used directly on Vietnamese |
| `clip` | OpenCLIP PE-Core-bigG-14-448 | 1280 | Vietnamese is translated to English first |
| `beit3` | BEiT-3 Large (ITC, patch16, 224) | 1024 | Vietnamese is translated to English first |

Why three models: the Qdrant collection stores one named vector per model for every keyframe, and each team machine loads only the model named in its `.env`, so the models can be compared and swapped without re-ingesting data. The repository contains no quantitative comparison of the three models. `SYSTEM_ARCHITECTURE_CURRENT.md` (section 6) proposes keeping only `jina` for the final round; the code still supports all three.

## Features

- Search modes `text`, `ocr`, `asr`, `similar` and `hybrid` behind `POST /api/search`, plus dedicated `/api/v1/search/*` routes.
- Hybrid ranking that fuses visual, OCR and ASR result lists with reciprocal rank fusion (`app/application/services/hybrid_search_service.py`).
- Q&A evidence retrieval with ASR segments within 15 seconds of the frame (`app/application/services/qa_answering_service.py`).
- TRAKE alignment by dynamic programming with a running prefix maximum (`app/application/services/trake_alignment_service.py`).
- Cross-temporal query routing for queries that mention places or entities under historical names. It uses an optional LLM (Gemini or an OpenAI-compatible provider) and falls back to local rules when no key is configured. See `docs/cross_temporal/README.md`.
- MongoDB Atlas Search for fuzzy OCR/ASR matching, with a regex fallback on plain MongoDB.
- React and Vite web UI with one tab per task, video preview, and submission-code helpers. The UI can submit to a DRES server (`frontend/src/api.js`).

## Architecture

```mermaid
flowchart LR
    UI["frontend/src: React + Vite, port 3000"] -->|"/api proxy"| API["app/main.py + app/engine.py: FastAPI, port 8000"]
    API --> H["app/handler: router.py, resolution_files.py"]
    H --> C["app/container.py: dependency injection"]
    H --> S["app/application/services"]
    C --> S
    S --> D["app/domain: entities, enums, ports, lexical matching"]
    C --> E["app/infrastructure/embedding/encoders.py: jina, clip, beit3"]
    C --> Q["app/infrastructure/qdrant/qdrant_vector_store.py"]
    C --> M["app/infrastructure/mongodb/mongo_repository.py"]
    E -.->|implements ports| D
    Q -.->|implements ports| D
    M -.->|implements ports| D
    S -.-> L["LLM providers, optional"]
    Q --> QD[("Qdrant")]
    M --> MG[("MongoDB")]
```

| Path | Role |
| --- | --- |
| `app/main.py`, `app/engine.py` | Entry point; `create_app()` builds the FastAPI app, enables CORS, and warms up the active model at start-up. |
| `app/handler/` | HTTP routes (`router.py`) and the saved-resolution routes (`resolution_files.py`). |
| `app/container.py` | Wires services and infrastructure with `dependency-injector`. |
| `app/application/` | Search, reranking, Q&A, TRAKE and cross-temporal services. |
| `app/domain/` | Entities, enums, lexical matching, and the abstract ports in `app/domain/ports/`: `VectorStorePort`, `MetadataRepositoryPort` (`metadata_repository_port.py`), `EmbeddingPort` and `QueryEncodingPort`. |
| `app/infrastructure/` | Concrete encoders, Qdrant store, MongoDB repository. |
| `scripts/` | Data ingestion and index-creation scripts. |
| `frontend/` | Web UI. |
| `tests/` | Backend tests. |

Dependency rules (enforced by `tests/unit/test_architecture.py`, an AST scan that fails on any violation):

1. `app/domain` imports nothing from `application`, `infrastructure`, `handler` or the container.
2. `app/application` imports only `domain`; it never imports a database or model driver.
3. `app/infrastructure` imports only `domain`; its adapters implement the ports.
4. `app/handler` imports `application`, `domain` and the container (for wiring), never `infrastructure`.
5. Only `app/container.py`, `app/engine.py` and `app/main.py` may import concrete infrastructure classes. Services receive their collaborators through constructors, typed against the ports.

## Install

### Prerequisites

| Requirement | Version | Source in this repository |
| --- | --- | --- |
| Python | 3.12 | `Dockerfile` (`python:3.12-slim`); no other version is pinned |
| Node.js and npm | 20 | `frontend/Dockerfile` (`node:20-alpine`); `frontend/package-lock.json` is committed |
| Docker with Compose | any recent | `docker-compose.yml` (Qdrant `qdrant/qdrant:latest`, MongoDB `mongo:7.0`) |

A GPU is optional: the encoders use CUDA when `torch.cuda.is_available()` is true and the CPU otherwise. `requirements.txt` does not list `torch` directly; it is installed as a dependency of `open_clip_torch`.

The contest dataset (keyframe embeddings, OCR and ASR metadata) is not part of this repository, and the repository does not document where to download it.

### Steps

```bash
git clone <repository-url>
cd <repository-directory>

# Databases: Qdrant on 6333/6334, MongoDB on 27017
docker compose up -d qdrant mongodb

# Backend dependencies
python -m venv .venv
# activate the virtual environment, then:
pip install -r requirements.txt

# Configuration: copy the template and edit it (see the comments inside)
cp .env.example .env            # Windows: copy .env.example .env

# Frontend dependencies
cd frontend
npm ci
cp .env.example .env.local      # optional; Windows: copy .env.example .env.local
```

`.env` and `.env.local` are templates for local settings; keep real keys out of version control. Every variable is documented in `.env.example` and `frontend/.env.example`, and all of them are optional for a local run with the default Docker setup.

### Model weights

- `jina` and `clip` are downloaded from Hugging Face on first use (`jinaai/jina-embeddings-v5-omni-small` and `hf-hub:timm/PE-Core-bigG-14-448`). They go to the default Hugging Face and PyTorch cache, or to the directories set by `HF_HOME`, `TRANSFORMERS_CACHE` and `TORCH_HOME` in `.env`.
- `beit3` needs the checkpoint file `weights/beit3_large_itc_patch16_224.pth`. The `weights/` directory is git-ignored and the repository does not say where to download the file. The tokenizer `beit3.spm` is in the repository root.

## Usage

### Start the backend and frontend

```bash
# Backend, from the repository root (same command as run_backend.bat)
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Frontend, in a second terminal (same command as run_frontend.bat)
cd frontend
npm run dev
```

- Web UI: http://localhost:3000. The Vite dev server proxies `/api` to http://localhost:8000.
- Swagger UI: http://localhost:8000/docs
- Qdrant dashboard: http://localhost:6333/dashboard

On Windows, `start_all.bat` runs `docker compose up -d qdrant mongodb` and opens the backend and frontend in two windows. `docker-compose.yml` defines only the two databases; the `Dockerfile` builds a backend-only image and is not used by Compose.

At start-up the backend loads the active model into memory, so the first start can take a while.

### Load data

The scripts read the dataset from a directory with these sub-directories (see the top of `scripts/ingest_data.py`): `embedding-26` (BEiT-3 vectors), `embeddings/pe_core` or `pe_core` (CLIP vectors), `jina` (Jina vectors), `metadata`, `ocr/metadata` or `metadata_ocr`, and `metadata_asr_clean`. They look in a few fixed Windows directories first and then in `data/` under the current working directory.

```bash
# Ingest one batch (add --drop to recreate the collections first)
python scripts/ingest_data.py --batch L21

# Update OCR or ASR for one batch or one video (details in GUIDE.md)
python scripts/update_data.py --ocr --batch L25
python scripts/update_data.py --asr --video L21_V001

# Atlas Search indexes; only for a MongoDB Atlas cluster, not the local container
python scripts/create_search_indexes.py
```

`scripts/local_ingest.py` extracts the contest `.zip` files and then ingests them; pass `--zip-dir` and `--data-dir` to point it at your directories.

### Main API routes

Most routes are also available without the `/api` prefix. The full request and response reference is in [API_DOCS.md](API_DOCS.md); the route definitions are in `app/handler/router.py`.

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Liveness check |
| GET | `/api/videos` | List video IDs |
| POST | `/api/search` | Main search: `text`, `ocr`, `asr`, `similar`, `hybrid` |
| POST | `/api/search/resolve` | Show the cross-temporal resolution plan for a query |
| POST | `/api/v1/search/text`, `/ocr`, `/asr`, `/similar` | Single-mode search |
| POST | `/api/qa/answer` | Evidence frames for Video Q&A |
| POST | `/api/trake/align` | TRAKE alignment |
| GET | `/api/trake/span-keyframes` | Keyframes around an aligned event span |
| POST | `/api/index` | Add one keyframe to MongoDB and Qdrant |
| GET, POST | `/api/search/resolutions` | List or save resolution plans as JSON files |
| GET | `/api/search/resolutions/{filename}` | Load a saved resolution plan |

Example:

```bash
curl -X POST http://localhost:8000/api/search \
  -H "Content-Type: application/json" \
  -d '{"mode": "text", "task_type": "kis", "query_text": "two news anchors in a studio", "top_k": 10}'
```

## Testing

```bash
pip install -r requirements-dev.txt     # includes requirements.txt
python -m pytest
```

`pytest.ini` sets the test path to `tests/` and skips two files, `tests/test_ingest_traffic_detections.py` and `tests/test_prune_unused_vectors.py`, because the scripts they import are not in this repository.

| Tests | Services needed |
| --- | --- |
| `tests/unit/` and the other `tests/test_*.py` files | None. `tests/conftest.py` stubs `torch`, `transformers`, `peft`, `open_clip_torch` and `einops` unless `AIC_TESTS_NO_STUB=1`; database access uses fakes. |
| `tests/integration/` | None by default (in-memory Qdrant). If `QDRANT_URL` is set in the environment or in `.env`, the Qdrant fixture connects to that server instead. |
| `tests/test_integration_live.py` | A running backend, Qdrant and MongoDB. The module is skipped when `GET /api/health` on `AIC_BASE_URL` (default `http://localhost:8000`) does not answer. Write tests run only with `AIC_INTEGRATION_ALLOW_WRITE=1`. |

Without a MongoDB or Qdrant server, tests that construct the real repository classes wait for the connection timeout (5 seconds in `mongo_repository.py`), so the full run is slow.

The frontend has one test file that uses Node's built-in runner and has no npm script:

```bash
cd frontend
node --test src/resolution.test.js
```

## Documentation

Most documents are written in Vietnamese.

- [API_DOCS.md](API_DOCS.md): endpoint reference with request and response examples.
- [SYSTEM_ARCHITECTURE_CURRENT.md](SYSTEM_ARCHITECTURE_CURRENT.md): models, databases, fusion and TRAKE flows, and the data sizes quoted below.
- [DIAGRAMS.md](DIAGRAMS.md): activity and sequence diagrams for each task.
- [GUIDE.md](GUIDE.md): how to update OCR, ASR and full data with `scripts/update_data.py`.
- [docs/cross_temporal/README.md](docs/cross_temporal/README.md): cross-temporal routing, comparison modes, tests, and operating limits.
- [docs/cross_temporal/SAVED_JSON.md](docs/cross_temporal/SAVED_JSON.md): saving and reloading resolution plans in the UI.
- [docs/cross_temporal/PROVINCE_EXPANSION.md](docs/cross_temporal/PROVINCE_EXPANSION.md): the `province_expansion` mode, which searches new province names in videos that carry old names.
- [docs/cross_temporal/CODE_REVIEW_2026-10-26.md](docs/cross_temporal/CODE_REVIEW_2026-10-26.md): comparison of the cross-temporal code against the contest paper PDF.
- [experiments/cross_temporal/README.md](experiments/cross_temporal/README.md): experiment scripts and reports.
- [docs/api_reference.md](docs/api_reference.md): an older, shorter API reference; see the limitations below.
- [UPDATE_M10_VIDEO_URL.md](UPDATE_M10_VIDEO_URL.md): a data-patching note that refers to a script not in this repository.

Data sizes documented in `SYSTEM_ARCHITECTURE_CURRENT.md` (sections 1 and 3): 317,961 keyframes and OCR documents, 25,168 ASR segments, about 600 MB of RAM for the Jina model, and 4.67 GB of Qdrant storage with all three vectors.

## Known limitations

- No retrieval-quality figures (Recall@5, MRR) have been measured. `docs/cross_temporal/README.md` states that these were not run.
- The default local MongoDB container has no Atlas Search, so OCR and ASR search falls back to regex matching. `docs/cross_temporal/README.md` reports about 0.2 to 18 seconds per name-bearing query on a local database.
- The `clip` and `beit3` models translate Vietnamese queries through Google Translate (`deep_translator`), which needs internet access.
- The API has no authentication, and CORS allows every origin (`app/engine.py`). Run it only on a trusted network.
- Documentation is not fully consistent with the code. `API_DOCS.md` lists `beit3` as the default `model`, but `app/handler/router.py` defaults to `jina`. `docs/api_reference.md` describes an older API. When they disagree, trust `app/handler/router.py`.
- Some files named in documents or tests are absent: `scripts/update_m10_video_url.py`, `scripts/ingest_traffic_detections.py` and `scripts/prune_unused_vectors.py`.
- Ingestion scripts first search fixed Windows directories for the dataset. Use `--data-dir` (`local_ingest.py`) or place the data under `data/`.
- `docker-compose.yml` uses the unpinned `qdrant/qdrant:latest` image, and `requirements.txt` uses lower-bound version ranges, so installs are not reproducible.
- The Qdrant collection name `aic2026_keyframes` is fixed in the code.
- The contest dataset and the BEiT-3 checkpoint are not included.

## Maintainers

[jimmydao-dnh436](https://github.com/jimmydao-dnh436)

## Acknowledgments

Models and tools used by this project:

- Jina Embeddings v5 Omni Small (`jinaai/jina-embeddings-v5-omni-small`) by Jina AI.
- PE-Core-bigG-14-448 (`timm/PE-Core-bigG-14-448` on Hugging Face), loaded through OpenCLIP (`open_clip_torch`).
- BEiT-3 Large from Microsoft (checkpoint `beit3_large_itc_patch16_224`).
- Whisper ASR transcript files (`GUIDE.md` mentions them) and OCR metadata, ingested from the data directories described under Usage.
- Qdrant, MongoDB, FastAPI, React, Vite and Ant Design.
- Google Gemini through `google-genai` for optional query resolution and augmentation.

Data: the contest keyframe batches (L21 onward) are supplied by the AI Challenge TP.HCM 2026 organisers (`GUIDE.md` refers to batches the organisers provide). The repository does not say who produced the OCR and ASR metadata. The submission flow targets the contest's DRES evaluation server.

## Contributing

There is no contribution guide or commit convention in this repository yet. Open an issue to discuss a change, then send a pull request that:

- keeps secrets, `.env` files and model weights out of the commit;
- passes `python -m pytest`;
- updates `API_DOCS.md` when an endpoint changes.

By submitting a pull request you agree that your contribution is licensed under the [MIT License](LICENSE).

## License

The source code in this repository is released under the [MIT License](LICENSE).

The MIT License covers this repository's code only. The model weights, the contest dataset and the third-party libraries listed under [Acknowledgments](#acknowledgments) keep their own licenses and terms of use; check each one before you redistribute it or use it commercially.
