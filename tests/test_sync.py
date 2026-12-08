# 测试增量同步:用内存版 IndexStore,不碰 Azure
from datetime import UTC, datetime
from pathlib import Path

from app.services.documents import Document, load_document
from app.services.sync import apply_sync, plan_sync


class MemoryStore:
    # 模拟 index:chunks 是 {chunk_id: record}
    def __init__(self) -> None:
        self.chunks: dict[str, dict] = {}
        self.uploads = 0  # 记录上传了几次,用来验证 "没变化就跳过"

    def get_doc_hashes(self) -> dict[str, str]:
        return {r["doc_id"]: r["content_hash"] for r in self.chunks.values()}

    def delete_doc(self, doc_id: str) -> int:
        ids = [i for i, r in self.chunks.items() if r["doc_id"] == doc_id]
        for i in ids:
            del self.chunks[i]
        return len(ids)

    def upload_chunks(self, records: list[dict]) -> int:
        self.uploads += 1
        for r in records:
            self.chunks[r["id"]] = r
        return len(records)


def make_doc(doc_id: str, text: str) -> Document:
    import hashlib

    return Document(
        doc_id=doc_id,
        title=doc_id,
        source_path=f"data/docs/{doc_id}.md",
        last_modified=datetime.now(UTC).isoformat(),
        content_hash=hashlib.sha256(text.encode()).hexdigest(),
        text=text,
    )


def test_plan_has_four_categories() -> None:
    docs = [make_doc("new", "n"), make_doc("same", "s"), make_doc("edit", "e2")]
    index = {
        "same": make_doc("same", "s").content_hash,
        "edit": make_doc("edit", "e1").content_hash,
        "gone": "x",
    }
    plan = plan_sync(docs, index)
    assert plan.added == ["new"]
    assert plan.updated == ["edit"]
    assert plan.unchanged == ["same"]
    assert plan.deleted == ["gone"]


def test_new_document_is_uploaded() -> None:
    store = MemoryStore()
    apply_sync([make_doc("a", "# A\nhello")], store)
    assert "a-0" in store.chunks


def test_unchanged_document_is_skipped() -> None:
    store = MemoryStore()
    docs = [make_doc("a", "# A\nhello")]
    apply_sync(docs, store)
    assert store.uploads == 1
    apply_sync(docs, store)
    assert store.uploads == 1  # 第二次没有上传,省 embedding 费用


def test_modified_document_replaces_old_chunks() -> None:
    store = MemoryStore()
    apply_sync([make_doc("a", "# A\nold text")], store)
    apply_sync([make_doc("a", "# A\nnew text")], store)
    assert store.chunks["a-0"]["content"].endswith("new text")


def test_shortened_document_leaves_no_stale_chunks() -> None:
    store = MemoryStore()
    long_text = "# A\none\n\n# B\ntwo\n\n# C\nthree"
    apply_sync([make_doc("a", long_text)], store)
    assert len(store.chunks) == 3
    apply_sync([make_doc("a", "# A\none")], store)
    assert set(store.chunks) == {"a-0"}  # 旧的 a-1、a-2 必须被删掉


def test_removed_document_is_deleted_from_index() -> None:
    store = MemoryStore()
    apply_sync([make_doc("a", "# A\nx"), make_doc("b", "# B\ny")], store)
    apply_sync([make_doc("a", "# A\nx")], store)
    assert all(r["doc_id"] == "a" for r in store.chunks.values())


def test_dry_run_changes_nothing() -> None:
    store = MemoryStore()
    plan = apply_sync([make_doc("a", "# A\nx")], store, dry_run=True)
    assert plan.added == ["a"]
    assert store.chunks == {}


def test_load_document_hash_is_stable_for_same_file(tmp_path: Path) -> None:
    path = tmp_path / "a.md"
    path.write_text("# A\nx", encoding="utf-8")
    assert load_document(path).content_hash == load_document(path).content_hash