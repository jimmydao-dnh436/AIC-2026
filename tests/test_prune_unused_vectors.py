# tests/test_prune_unused_vectors.py — Test logic cốt lõi của scripts/prune_unused_vectors.py
# (script mới, dọn dẹp named-vector beit3/clip không dùng nữa trong Qdrant để giảm dung lượng)
# bằng FakeQdrantClient, KHÔNG cần Qdrant thật. Test cả 2 phần: resolve_target_vectors() (lọc/an
# toàn tên vector) và run_prune() (logic scroll + batch delete_vectors thật).
import sys
import types

# scripts/prune_unused_vectors.py load .env qua python-dotenv và tạo QdrantClient thật ở module
# scope CHỈ trong main() (không phải ở import-time) - import module là an toàn, không kết nối gì.
from scripts.prune_unused_vectors import resolve_target_vectors, run_prune


class _FakePoint:
    def __init__(self, id_, payload):
        self.id = id_
        self.payload = payload


class FakeQdrantClient:
    def __init__(self, points):
        self._points = points  # list[_FakePoint], toàn bộ collection
        self.delete_vectors_calls = []  # list[{"vectors": [...], "points": [...]}]

    def scroll(self, collection_name, with_payload, with_vectors, limit, offset=None):
        start = offset or 0
        chunk = self._points[start:start + limit]
        next_offset = start + limit if start + limit < len(self._points) else None
        return chunk, next_offset

    def delete_vectors(self, collection_name, vectors, points):
        self.delete_vectors_calls.append({"vectors": list(vectors), "points": list(points)})


def _make_client(n=10, video_ids=None):
    video_ids = video_ids or ["N001-V001"] * n
    points = [_FakePoint(f"pid-{i}", {"video_id": video_ids[i]}) for i in range(n)]
    return FakeQdrantClient(points)


# ── resolve_target_vectors ──────────────────────────────────────────────────────────────────────

def test_resolve_target_vectors_keeps_only_existing_names():
    valid, missing = resolve_target_vectors(["beit3", "clip", "ghost"], {"beit3", "clip", "jina"})
    assert set(valid) == {"beit3", "clip"}
    assert missing == ["ghost"]


def test_resolve_target_vectors_drops_jina_by_default():
    valid, missing = resolve_target_vectors(["beit3", "jina"], {"beit3", "clip", "jina"})
    assert "jina" not in valid
    assert "beit3" in valid


def test_resolve_target_vectors_keeps_jina_when_allowed():
    valid, missing = resolve_target_vectors(["jina"], {"beit3", "clip", "jina"}, allow_jina=True)
    assert valid == ["jina"]


def test_resolve_target_vectors_empty_when_none_exist():
    valid, missing = resolve_target_vectors(["beit3", "clip"], {"jina"})
    assert valid == []
    assert set(missing) == {"beit3", "clip"}


# ── run_prune: dry-run mode (execute=False) ─────────────────────────────────────────────────────

def test_dry_run_never_calls_delete_vectors():
    qc = _make_client(n=25)
    stats = run_prune(qc, ["beit3", "clip"], video_prefix=None, batch_size=10, execute=False)
    assert qc.delete_vectors_calls == []
    assert stats["scanned"] == 25
    assert stats["matched"] == 25
    assert stats["processed"] == 25  # dry-run vẫn đếm sẽ xử lý bao nhiêu, chỉ không gọi API thật


# ── run_prune: execute mode ──────────────────────────────────────────────────────────────────────

def test_execute_calls_delete_vectors_in_correct_batches():
    qc = _make_client(n=25)
    stats = run_prune(qc, ["beit3", "clip"], video_prefix=None, batch_size=10, execute=True)
    # 25 điểm, batch_size=10 -> 2 batch đầy (10+10) + 1 batch lẻ (5) = 3 lần gọi
    assert len(qc.delete_vectors_calls) == 3
    assert [len(c["points"]) for c in qc.delete_vectors_calls] == [10, 10, 5]
    for call in qc.delete_vectors_calls:
        assert call["vectors"] == ["beit3", "clip"]
    all_deleted_ids = {pid for c in qc.delete_vectors_calls for pid in c["points"]}
    assert all_deleted_ids == {f"pid-{i}" for i in range(25)}
    assert stats["processed"] == 25
    assert stats["delete_calls"] == 3


def test_execute_respects_exact_batch_size_boundary():
    # 20 điểm, batch_size=10 -> đúng 2 batch, KHÔNG có batch lẻ thừa ở cuối.
    qc = _make_client(n=20)
    stats = run_prune(qc, ["beit3"], video_prefix=None, batch_size=10, execute=True)
    assert len(qc.delete_vectors_calls) == 2
    assert [len(c["points"]) for c in qc.delete_vectors_calls] == [10, 10]
    assert stats["processed"] == 20


def test_video_prefix_filters_before_batching():
    video_ids = ["M01_V001"] * 5 + ["N001-V001"] * 15
    qc = _make_client(n=20, video_ids=video_ids)
    stats = run_prune(qc, ["beit3", "clip"], video_prefix="N001", batch_size=100, execute=True)
    assert stats["scanned"] == 20   # vẫn quét hết collection
    assert stats["matched"] == 15   # nhưng chỉ khớp đúng 15 điểm N001
    assert stats["processed"] == 15
    assert len(qc.delete_vectors_calls) == 1
    assert len(qc.delete_vectors_calls[0]["points"]) == 15


def test_video_prefix_with_no_match_calls_delete_vectors_zero_times():
    qc = _make_client(n=10, video_ids=["M01_V001"] * 10)
    stats = run_prune(qc, ["beit3"], video_prefix="N999", batch_size=100, execute=True)
    assert stats["matched"] == 0
    assert stats["processed"] == 0
    assert qc.delete_vectors_calls == []


def test_run_prune_handles_empty_collection():
    qc = FakeQdrantClient(points=[])
    stats = run_prune(qc, ["beit3", "clip"], video_prefix=None, batch_size=100, execute=True)
    assert stats == {"scanned": 0, "matched": 0, "processed": 0, "delete_calls": 0}
    assert qc.delete_vectors_calls == []


def test_run_prune_paginates_across_multiple_scroll_calls():
    # scroll limit cố định 5000 trong code thật; ở đây limit truyền vào FakeQdrantClient.scroll()
    # đến từ run_prune() (hard-coded 5000) - test này chỉ xác nhận việc phân trang qua nhiều lần
    # scroll() (offset != None) vẫn gom đủ toàn bộ điểm, không bị bỏ sót/lặp ở ranh giới trang.
    qc = _make_client(n=12000)  # > 5000 -> chắc chắn cần >= 3 lần gọi scroll()
    stats = run_prune(qc, ["beit3"], video_prefix=None, batch_size=2000, execute=False)
    assert stats["scanned"] == 12000
    assert stats["processed"] == 12000
