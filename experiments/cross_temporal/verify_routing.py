"""Read-only routing/lexical diagnostic. Does not claim video relevance or Recall/MRR.

python -X utf8 experiments/cross_temporal/verify_routing.py [--live]
"""
import argparse
import json
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.application.services.cross_temporal_service import resolve_cross_temporal_query
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Read local Mongo/Qdrant, no writes or model calls")
    args = parser.parse_args()
    source = (ROOT / "experiments/cross_temporal/query_set.md").read_text(encoding="utf-8-sig")
    queries = re.findall(r"(?m)^\s*> (Tìm .+)$", source)
    repo = MongoMetadataRepository.__new__(MongoMetadataRepository)
    repo._memory_store = {}
    repo._memory_asr_store = []
    repo.collection = repo.asr_collection = repo.db = None
    provider = None
    client = None
    store = None
    if args.live:
        from pymongo import MongoClient
        from qdrant_client import QdrantClient
        from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
        client = MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=3000)
        repo.collection = client["aic-2026"]["ocr"]
        repo.asr_collection = client["aic-2026"]["asr"]
        store = QdrantVectorStore.__new__(QdrantVectorStore)
        store.client = QdrantClient(url="http://127.0.0.1:6333", timeout=10)
        provider = store.keyframes_for_asr_span
    results = []
    try:
        for n, query in enumerate(queries, 1):
            started = time.monotonic()
            plan = resolve_cross_temporal_query(query, use_llm=False)
            row = {"query_id": f"Q{n:02}", "query": query, **plan}
            if args.live:
                hits = {}
                for entity in plan["historical_entities"]:
                    name = entity["designation"]
                    hits[name] = {}
                    for modality, docs in (("ocr", repo.search_ocr(name, limit=5)),
                                           ("asr", repo.search_asr(name, limit=5, keyframe_provider=provider))):
                        hits[name][modality] = [{k: d[k] for k in (
                            "idx", "video_id", "frame_id", "lexical_score", "ocr_text", "asr_text", "asr_span"
                        ) if k in d} for d in docs]
                row["lexical_hits_only"] = hits
            row["seconds"] = round(time.monotonic() - started, 3)
            results.append(row)
            print(row["query_id"], [e["designation"] for e in plan["historical_entities"]], row["seconds"], flush=True)
    finally:
        if client is not None:
            client.close()
        if store is not None:
            store.client.close()
    output = ROOT / "experiments/cross_temporal/output" / ("routing_live.json" if args.live else "routing_offline.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"scope": "Routing and lexical matches only; no verified event relevance or live visual inference",
                                 "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
