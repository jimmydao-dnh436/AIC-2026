"""Read-only live search using existing repository methods; no model loading."""
import json
from pathlib import Path
import re
from pymongo import MongoClient

from run_probe import PLANS, load_class, read_queries

HERE = Path(__file__).resolve().parent


def main():
    client = MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=4000,
                         connectTimeoutMS=3000, socketTimeoutMS=30000)
    db = client["aic-2026"]
    cls = load_class("app/infrastructure/mongodb/mongo_repository.py", "MongoMetadataRepository")
    repo = cls.__new__(cls)
    repo.client, repo.db = client, db
    repo.collection = repo.ocr_collection = db["ocr"]
    repo.asr_collection = db["asr"]
    repo._memory_store, repo._memory_asr_store = {}, []
    result = dict(mode="live_local_mongo_existing_search_methods",
                  collection_counts={n: db[n].estimated_document_count() for n in ("ocr", "asr")},
                  real_retrieval_metrics=None, rows=[])
    queries = read_queries(HERE / "query_set.md")
    for q, (current, historical, visual, topics) in zip(queries, PLANS):
        row = dict(query_id=q["query_id"], candidate_url=q["candidate_url"], historical=historical,
                   verified_relevant=False, searches={})
        for label, term in [("current", current), ("historical", historical)]:
            ocr = repo.search_ocr(term, limit=100)
            asr = repo.search_asr(term, limit=100)
            row["searches"][label] = dict(term=term, ocr_returned=len(ocr), asr_returned=len(asr),
                ocr_exact_phrase=sum(term.casefold() in d.get("ocr_text", "").casefold() for d in ocr),
                asr_exact_phrase=sum(term.casefold() in d.get("asr_text", "").casefold() for d in asr),
                ocr_top5=ocr[:5], asr_top5=asr[:5])
        # Stronger diagnostic, not a replacement for the existing search methods:
        # same segment must contain the historical phrase AND at least one topic.
        condition = {"$and": [
            {"text": {"$regex": re.escape(historical), "$options": "i"}},
            {"text": {"$regex": "|".join(re.escape(t) for t in topics), "$options": "i"}},
        ]}
        row["diagnostic_topic_segments"] = db["asr"].count_documents(condition, maxTimeMS=20000)
        candidates = list(db["asr"].find(condition, {"_id": 0}).limit(5))
        for segment in candidates:
            segment["topic_hits"] = [t for t in topics if t.casefold() in segment["text"].casefold()]
            segment["evidence_frame"] = db["ocr"].find_one({
                "video_id": segment["video_id"],
                "frame_id": {"$gte": segment["frame_start"], "$lte": segment["frame_end"]},
            }, {"_id": 0}, sort=[("frame_id", 1)])
        row["diagnostic_candidates"] = candidates
        result["rows"].append(row)
        print(q["query_id"], "code OCR/ASR", row["searches"]["historical"]["ocr_returned"],
              row["searches"]["historical"]["asr_returned"],
              "same-segment topic", row["diagnostic_topic_segments"], flush=True)
    out = HERE / "output"
    out.mkdir(exist_ok=True)
    (out / "live_mongo_results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    lines = ["# Tìm kiếm trực tiếp MongoDB bằng code của dự án", "",
        f"Kho cục bộ `aic-2026`: {result['collection_counts']['ocr']:,} OCR, {result['collection_counts']['asr']:,} ASR (estimated_document_count). "
        "Chỉ đọc; không gọi constructor tạo index; không sửa DB. Chạy nguyên thân search_ocr/search_asr. "
        "Không chạy embedding/Qdrant hay API HTTP.", "",
        "Số trả về bị giới hạn bởi limit=100 và giới hạn nội bộ của code (50 đoạn ASR, ánh xạ tối đa 30 span). "
        "Không phải tổng số bản ghi khớp. `Đúng cụm` kiểm tra nguyên tên trong kết quả, không xác nhận nội dung video liên quan. "
        "`Tên+chủ đề` là truy vấn chẩn đoán bổ sung AND hai điều kiện trong cùng đoạn ASR; khác thuật toán tìm kiếm gốc.", "",
        "| Query | Tên cũ | OCR trả về/đúng cụm | ASR trả về/đúng cụm | Đoạn tên+chủ đề |",
        "|---|---|---:|---:|---:|"]
    for row in result["rows"]:
        s = row["searches"]["historical"]
        lines.append(f"| {row['query_id']} | {row['historical']} | {s['ocr_returned']}/{s['ocr_exact_phrase']} | {s['asr_returned']}/{s['asr_exact_phrase']} | {row['diagnostic_topic_segments']} |")
    lines += ["", "## Các đoạn ứng viên để kiểm tra", "",
        "Đây là video trong DB hiện có, chưa chứng minh trùng 14 URL công khai của tài liệu. "
        "Chỉ là dấu vết ASR, có thể sai nhận dạng hoặc nói về một sự kiện khác. Không gán nhãn positive/ground truth."]
    for row in result["rows"]:
        lines += ["", f"### {row['query_id']} — {row['historical']}", ""]
        if not row["diagnostic_candidates"]:
            lines.append("Không thấy đồng xuất hiện nguyên tên và từ khóa chủ đề trong cùng đoạn ASR theo điều kiện đã chạy.")
        for s in row["diagnostic_candidates"]:
            f = s.get("evidence_frame") or {}
            lines += [f"- Video `{s['video_id']}`, **{s.get('t_start')}–{s.get('t_end')} s**, "
                      f"frame `{f.get('frame_id')}`, idx `{f.get('idx')}`; từ khóa: {', '.join(s['topic_hits'])}.", "",
                      "> " + s["text"].replace("\n", " "), ""]
    lines += ["## Cách diễn giải", "",
        "Nhánh MongoDB đang kết nối có thể trả ASR, khác fallback bộ nhớ luôn rỗng. "
        "Trong code, fallback regex ASR tách tên thành từ, nối OR, lấy 50 đoạn trước khi xếp hạng; "
        "vì vậy truy vấn ‘Bình Dương’ có thể lấy đoạn chứa ‘Bình’ hoặc ‘Dương’ nhưng thiếu toàn bộ tên. "
        "Xem cột đúng cụm và JSON để kiểm tra tác động thực tế; không xem mọi kết quả là đúng địa danh.", "",
        "Chưa có đánh giá visual hay timestamp ground truth của video ứng viên, nên Recall@5/MRR để null. "
        "Payload 14×3 nằm trong requests.json; mô phỏng fusion riêng nằm trong REPORT.md.", "",
        "Chạy lại: `python -X utf8 experiments/cross_temporal/probe_local_mongo.py`."]
    (out / "LIVE_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    client.close()


if __name__ == "__main__":
    main()
