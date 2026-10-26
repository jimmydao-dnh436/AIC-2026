"""Read-only corpus probe and controlled replay of the existing fusion code.

Run from the repository root: python -X utf8 experiments/cross_temporal/run_probe.py
No models, network, database writes, or invented video ground truth.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# Manual query plans inferred from the supplied scenarios, NOT a learned resolver.
# Geographic relations below are hypotheses supplied by the document.
PLANS = [
    ("Khánh Hòa", "Ninh Thuận", "nghệ nhân Chăm tạo hình bình nồi đất bằng tay xoay quanh khối đất nung gốm ngoài trời", ["gốm", "bàu trúc", "nghệ nhân"]),
    ("Khánh Hòa", "Ninh Thuận", "khảo sát địa điểm quy hoạch xây dựng nhà máy điện hạt nhân ven biển", ["hạt nhân", "nhà máy điện"]),
    ("Đắk Lắk", "Phú Yên", "bờ biển đá bazan nhiều cạnh xếp như tổ ong người dẫn mua ghẹ ở điểm bán hải sản", ["gành", "ghềnh", "ghẹ", "bazan"]),
    ("Đà Nẵng", "Quảng Nam", "người dân chăm sóc luống rau xanh nghệ nhân làm đèn lồng nhiều màu tại Hội An", ["trà quế", "đèn lồng", "làng nghề", "hội an"]),
    ("Đồng Nai", "Bình Phước", "hiện trường vườn điều bị cháy bản tin người đàn ông đốt lá dọn rác được phát hiện tử vong", ["vườn điều", "đốt", "cháy"]),
    ("TP.HCM", "Bình Dương", "quy hoạch mở rộng nhà máy khu công nghiệp dây chuyền sản xuất", ["công nghiệp", "nhà máy", "sản xuất"]),
    ("TP.HCM", "Vũng Tàu", "đi bộ dọc bờ biển ki ốt nhà hàng ven biển người dân dạo biển di chuyển giữa các bãi tắm", ["bãi sau", "bãi trước", "bờ biển", "bãi tắm"]),
    ("Cần Thơ", "Hậu Giang", "phóng sự 15 năm phát triển kinh tế hạ tầng và đời sống nông thôn", ["15 năm", "hạ tầng", "phát triển"]),
    ("Cà Mau", "Bạc Liêu", "hàng chục tua bin gió màu trắng gần mặt nước trải dài theo bờ biển nhìn từ xa", ["điện gió", "tua bin", "tuabin"]),
    ("Vĩnh Long", "Bến Tre", "người dân thu hoạch dừa chế biến giới thiệu sản phẩm vật dụng nghề truyền thống từ dừa", ["dừa"]),
    ("An Giang", "Kiên Giang", "đảo du lịch khách quốc tế cơ sở lưu trú khu nghỉ dưỡng ven biển phát triển nhanh", ["phú quốc", "du lịch", "nghỉ dưỡng"]),
    ("TP.HCM", "Sài Gòn", "phim tư liệu đô thị thập niên 1960 1970 đường phố đông xe máy hàng quán người đi bộ mặt tiền cửa hàng", ["1960", "1970", "1975", "tư liệu"]),
    ("Hội trường Thống Nhất", "Dinh Độc Lập", "khách tham quan chụp ảnh trước cổng di tích xe tăng tiến vào khuôn viên ngày 30 tháng 4 năm 1975", ["xe tăng", "30 tháng 4", "1975", "tham quan"]),
    ("TP.HCM", "TP.HCM", "doanh nghiệp sản xuất linh kiện công nghiệp hỗ trợ dây chuyền máy móc kỹ sư công nhân vận hành", ["công nghiệp hỗ trợ", "linh kiện"]),
]


def read_queries(path):
    source = path.read_text(encoding="utf-8-sig")
    sections = re.split(r"(?m)^### (Q\d+) [—–-] ", source)
    queries = []
    for i in range(1, len(sections), 2):
        qid, body = sections[i:i + 2]
        quote = re.search(r"(?m)^\s*> (.+)$", body)
        link = re.search(r"\[([^\]]+)\]\((https?://[^)]+)\)", body)
        if not quote or not link:
            raise ValueError(f"Missing query or URL: {qid}")
        queries.append(dict(query_id=qid, title=body.splitlines()[0],
                            query=quote[1], candidate_title=link[1], candidate_url=link[2]))
    if [q["query_id"] for q in queries] != [f"Q{i:02d}" for i in range(1, 15)]:
        raise ValueError("Expected the supplied Q01–Q14 document in order")
    return queries


def load_class(relative_path, class_name):
    """Execute the original class body, without heavyweight module imports.

    Future annotations postpone repository/encoder type hints. Constructors that
    connect to services are never invoked. Method bodies are not rewritten.
    """
    path = ROOT / relative_path
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), node], type_ignores=[])
    import logging
    namespace = dict(re=re, logger=logging.getLogger(class_name), Any=Any, Optional=Optional)
    exec(compile(ast.fix_missing_locations(module), str(path), "exec"), namespace)
    return namespace[class_name]


def memory_repo(frames, segments):
    cls = load_class("app/infrastructure/mongodb/mongo_repository.py", "MongoMetadataRepository")
    repo = cls.__new__(cls)
    repo.client = repo.db = repo.collection = repo.ocr_collection = repo.asr_collection = None
    repo._memory_store = {d["idx"]: d for d in frames}
    repo._memory_asr_store = segments
    return repo


def video_key(url):
    parsed = urlparse(url or "")
    if "youtube.com" in parsed.netloc:
        return parse_qs(parsed.query).get("v", [url])[0]
    if parsed.netloc == "youtu.be":
        return parsed.path.strip("/")
    return (url or "").rstrip("/")


def payload(query, ocr=None, asr=None):
    return dict(mode="hybrid", task_type="kis", query_text=query,
                ocr_query=ocr, asr_query=asr, top_k=100, augment=False, temporal_fuzzy=-1)


def replay_fusion():
    cls = load_class("app/application/services/hybrid_search_service.py", "HybridSearchService")
    scenarios = []
    # idx=7 is an arbitrary SYNTHETIC target; no link to a real video.
    for name, visual, ocr, asr in [
        ("visual_only", list(range(1, 9)), [], []),
        ("same_frame_ocr_asr", list(range(1, 9)), [7], [7]),
        ("target_missing_from_visual", [1, 2, 3, 4, 5, 6, 8, 9], [7], [7]),
        ("asr_on_different_frame_same_video", list(range(1, 9)), [], [9]),
        ("lexical_only", [], [7], [7]),
        ("wrong_lexical_match", list(range(1, 9)), [2], [2]),
    ]:
        trace = []

        class Store:
            def get_payload_by_indices(self, indices):
                return [dict(idx=i, video_id="synthetic_target" if i in (7, 9) else f"synthetic_{i}") for i in indices]

        class Vector:
            qdrant_store = Store()

            def search(self, **kwargs):
                trace.append({"branch": "visual", "k": kwargs["k"]})
                return [(i, 0.9 - r * 0.01) for r, i in enumerate(visual)][:kwargs["k"]]

        class Lexical:
            def fuzzy_search(self, **kwargs):
                branch = "ocr" if kwargs.get("text") else "asr"
                trace.append({"branch": branch, "k": kwargs["k"]})
                return (ocr if branch == "ocr" else asr)[:kwargs["k"]]

        service = cls(Lexical(), Store(), Vector())
        result = service.search(query1="synthetic visual scene" if visual else None,
                                text="synthetic old name" if ocr else None,
                                asr_text="synthetic old name" if asr else None, k=5)
        ids = [d["idx"] for d in result]
        scenarios.append(dict(scenario=name, visual_input=visual, ocr_input=ocr, asr_input=asr,
                              top5=ids, synthetic_target_rank=ids.index(7) + 1 if 7 in ids else None,
                              results=result, trace=trace))
    expected = [None, 1, None, None, 1, None]
    assert [s["synthetic_target_rank"] for s in scenarios] == expected
    return scenarios


def run(source, output):
    queries = read_queries(source)
    frames_path = ROOT / "data/local_cache/frames.json"
    asr_path = ROOT / "data/local_cache/asr.json"
    frames = json.loads(frames_path.read_text(encoding="utf-8"))
    segments = json.loads(asr_path.read_text(encoding="utf-8"))
    repo = memory_repo(frames, segments)
    urls = {video_key(d.get("video_url")): d.get("video_id") for d in frames if d.get("video_url")}
    by_video = {}
    for frame in frames:
        by_video.setdefault(frame["video_id"], []).append(frame)
    for group in by_video.values():
        group.sort(key=lambda f: f.get("frame_id", 0))
    rows, requests = [], []
    for q, (current, historical, visual, topics) in zip(queries, PLANS):
        is_control = q["query_id"] == "Q14"
        # The control must have exactly identical payloads across configurations.
        original = payload(q["query"])
        expanded = payload(q["query"] + " " + historical, historical, historical)
        routed = payload(visual, historical, historical)
        requests.append(dict(**q, plan_source="manual_from_document_not_automatic_resolution",
                             relation_type="control" if is_control else "historical-alias" if q["query_id"] in ("Q12", "Q13") else "merged-into",
                             original=original, global_expansion=original if is_control else expanded,
                             entity_routing=original if is_control else routed))
        lexical = {}
        for label, term in [("current", current), ("historical", historical)]:
            ocr = repo.search_ocr(term, limit=len(frames) + 1)
            asr = repo.search_asr(term, limit=len(frames) + 1)
            # Separate raw-cache diagnosis, explicitly NOT the search_asr output.
            raw = [s for s in segments if term.casefold() in s.get("text", "").casefold()]
            raw.sort(key=lambda s: -sum(t.casefold() in s.get("text", "").casefold() for t in topics))
            examples = []
            for s in raw[:3]:
                matching = [f for f in by_video.get(s["video_id"], [])
                            if s.get("frame_start", 0) <= f["frame_id"] <= s.get("frame_end", 0)]
                first = matching[0] if matching else {}
                examples.append(dict(video_id=s["video_id"], t_start=s.get("t_start"), t_end=s.get("t_end"),
                                     frame_id=first.get("frame_id"), idx=first.get("idx"), video_url=first.get("video_url"),
                                     topic_hits=[t for t in topics if t.casefold() in s.get("text", "").casefold()],
                                     text=s.get("text"), evidence="raw_ASR_cache_unverified_audio"))
            lexical[label] = dict(term=term, code_ocr_frames=len(ocr), code_asr_frames=len(asr),
                                  raw_asr_segments=len(raw), raw_asr_videos=len({s["video_id"] for s in raw}),
                                  topic_cooccurrence_segments=sum(any(t.casefold() in s.get("text", "").casefold() for t in topics) for s in raw),
                                  examples=examples)
        rows.append(dict(**q, lexical=lexical,
                         candidate_in_cache_by_url=urls.get(video_key(q["candidate_url"])),
                         ground_truth_verified=False))
    files = [source, frames_path, asr_path, ROOT / "app/application/services/hybrid_search_service.py",
             ROOT / "app/infrastructure/mongodb/mongo_repository.py"]
    result = dict(mode="offline_existing_code_plus_labeled_synthetic_fusion",
                  frames=len(frames), videos=len(by_video), asr_segments=len(segments),
                  frames_with_ocr=sum(bool(d.get("ocr_text")) for d in frames),
                  sha256={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
                  real_retrieval_metrics=None, metrics_reason="No verified external corpus or temporal ground truth",
                  queries=rows, fusion_replays=replay_fusion())
    output.mkdir(parents=True, exist_ok=True)
    (output / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (output / "requests.json").write_text(json.dumps(requests, ensure_ascii=False, indent=2), encoding="utf-8")
    write_report(result, output)
    print(json.dumps({k: result[k] for k in ["frames", "videos", "asr_segments", "frames_with_ocr"]}, ensure_ascii=False))
    for r in rows:
        old = r["lexical"]["historical"]
        print(r["query_id"], old["term"], "OCR/code_ASR/raw_ASR/topic:", old["code_ocr_frames"], old["code_asr_frames"], old["raw_asr_segments"], old["topic_cooccurrence_segments"])
    print("Wrote", output)


def write_report(result, output):
    lines = ["# Kết quả mô phỏng và tìm kiếm cross-temporal theo code hiện có", "",
             "Chạy ngoại tuyến trên cache thật; dùng nguyên thân hàm MongoMetadataRepository và HybridSearchService. "
             "Bộ nạp AST chỉ bỏ import/khởi tạo model và kết nối database. Không chạy embedding Jina/CLIP/BEiT3, Atlas Search hay API HTTP.", "",
             f"Corpus kiểm tra: **{result['frames']:,} keyframe, {result['videos']} video, {result['asr_segments']:,} đoạn ASR**. "
             f"Keyframe có ocr_text: **{result['frames_with_ocr']:,}**.", "",
             "Các video cache chỉ dùng chẩn đoán code; không được đưa vào benchmark video công khai trong tài liệu. "
             "Tên cũ–mới lấy từ giả thuyết của tài liệu, chưa xây resolver tự động hay xác minh quan hệ hành chính độc lập.", "",
             "## Tìm kiếm thực tế trong cache", "",
             "`OCR code`/`ASR code` là số frame do code hiện có trả về khi tìm cụm tên cũ. "
             "`ASR thô mới/cũ` là số đoạn chứa nguyên cụm tên, không phải kết quả backend. "
             "`Cùng chủ đề` chỉ là đồng xuất hiện từ khóa trong cùng đoạn ASR, chưa xác minh hình ảnh. "
             "Không chuẩn hóa dấu/viết tắt; TP.HCM có thể khác ‘thành phố hồ chí minh’.", "",
             "| Query | Tên cũ/định danh | OCR code | ASR code | ASR thô mới/cũ | Cùng chủ đề tên cũ | URL ứng viên trong cache |",
             "|---|---|---:|---:|---:|---:|---|"]
    for row in result["queries"]:
        old, new = row["lexical"]["historical"], row["lexical"]["current"]
        lines.append(f"| {row['query_id']} | {old['term']} | {old['code_ocr_frames']} | {old['code_asr_frames']} | {new['raw_asr_segments']}/{old['raw_asr_segments']} | {old['topic_cooccurrence_segments']} | {row['candidate_in_cache_by_url'] or 'Không thấy'} |")
    lines += ["", "## Dẫn chứng ASR tìm được", "",
              "Các mốc dưới đây thuộc cache của dự án, không phải timestamp của 14 URL trong tài liệu. "
              "Đoạn chép ASR có thể nhận dạng sai. Link video và frame chỉ là điểm bắt đầu kiểm tra."]
    for row in result["queries"]:
        examples = row["lexical"]["historical"]["examples"]
        if not examples:
            continue
        s = examples[0]
        lines += ["", f"### {row['query_id']} — {row['lexical']['historical']['term']}", "",
                  f"Video `{s['video_id']}`, {s['t_start']}–{s['t_end']} giây; frame `{s['frame_id']}`, idx `{s['idx']}`. "
                  f"Từ khóa chủ đề: {', '.join(s['topic_hits']) or 'không có'}. "
                  + (f"[Mở video]({s['video_url']})" if s['video_url'] else "Không có URL trong cache."), "",
                  "> " + s['text'].replace("\n", " ")]
    lines += ["", "## Mô phỏng có kiểm soát bằng hàm fusion thật", "",
              "Các danh sách xếp hạng đầu vào dưới đây được dựng nhân tạo, không phải điểm embedding đã đo. "
              "idx=7 là mục tiêu giả lập; idx=9 là frame khác cùng video giả lập. k=5. "
              "Bảng này kiểm tra hành vi code, không chứng minh routing tốt hơn global expansion.", "",
              "| Kịch bản | Top-5 output | Hạng mục tiêu trong Top-5 |", "|---|---|---|"]
    for s in result["fusion_replays"]:
        lines.append(f"| {s['scenario']} | {s['top5']} | {s['synthetic_target_rank'] or 'Không vào Top-5'} |")
    lines += ["", "## Kết luận từ code và lần chạy", "",
              "1. `/api/search` nhận `query_text`, `ocr_query`, `asr_query` riêng. Chỉ nhập mô tả chính thì nhánh OCR/ASR không tự được kích hoạt. `parse_query_with_llm` chưa được gọi trong route này và không có quy tắc phân giải tên theo thời gian.",
              "2. `search_asr` trả `[]` ở fallback bộ nhớ; `connect` chỉ đọc frames.json. Ngay cả khi đưa asr.json vào `_memory_asr_store`, tìm ASR vẫn rỗng. Đây là kết quả đã thực thi, không phải thiếu từ khóa trong tất cả dữ liệu.",
              "3. Khi có visual, KIS dùng nền 1.4/(60+r), thưởng OCR 0.8×1.5/(60+r), ASR 0.7×1.2/(60+r), r bắt đầu từ 0. Frame chỉ khớp chữ/lời thoại nhận hệ số 0.35. Vì thế thêm tên cũ chưa bảo đảm cứu được frame không nằm trong visual candidates.",
              "4. Fusion ghép theo cùng idx. Lời nói tên tỉnh ở frame khác cùng video không tự thưởng cho frame hành động. `temporal_fuzzy` giải quyết chuỗi sự kiện; không phải bộ phân giải tên địa danh lịch sử.",
              "5. Chưa có ground truth xác minh và chưa chạy visual retrieval trên 14 video ứng viên; Recall@5/MRR thật để null. Không coi không thấy URL trong cache là video không tồn tại ngoài Internet.", "",
              "## Payload để chạy với hệ thống đầy đủ", "",
              "`requests.json` chứa 14 × 3 cấu hình: original, global_expansion, entity_routing. "
              "Đây là kế hoạch routing soạn thủ công từ tài liệu. Baseline global_expansion dùng query+định danh cho visual, cùng định danh cho OCR/ASR; routing dùng mô tả cảnh riêng. "
              "Q14 giữ nguyên cả ba payload. Không gửi các payload này trong lần chạy ngoại tuyến.", "",
              "Ví dụ Q01: query_text mô tả nghệ nhân tạo hình/nung gốm; ocr_query và asr_query là ‘Ninh Thuận’; temporal_fuzzy=-1. "
              "Cần index chính video công khai, xác minh ASR/OCR và khoảng thời gian, rồi chạy cả ba cấu hình trên cùng corpus trước khi tính metric.", "",
              "Chạy lại từ thư mục gốc:", "", "```powershell", "python -X utf8 experiments/cross_temporal/run_probe.py", "```", "",
              "`results.json` chứa mọi đếm, tối đa 3 dẫn chứng mỗi tên, trace fusion và SHA-256 của code/dữ liệu đầu vào để đối chiếu."]
    (output / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).with_name("query_set.md"))
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("output"))
    args = parser.parse_args()
    run(args.source, args.output)
