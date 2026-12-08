# 测试 documents.py:用 pytest 自带的 tmp_path (临时文件夹),不碰真实数据
from pathlib import Path

from app.services.documents import build_chunk_records, load_document, load_documents

SAMPLE = "# My Doc\nhello\n\n## Sub\nworld"


def write(folder: Path, name: str, text: str) -> Path:
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path


def test_load_document_extracts_metadata(tmp_path: Path) -> None:
    doc = load_document(write(tmp_path, "my doc.md", SAMPLE))
    assert doc.doc_id == "my-doc"
    assert doc.title == "My Doc"
    assert len(doc.content_hash) == 64
    assert doc.source_path.endswith("my doc.md")


def test_hash_changes_when_content_changes(tmp_path: Path) -> None:
    path = write(tmp_path, "a.md", SAMPLE)
    before = load_document(path).content_hash
    write(tmp_path, "a.md", SAMPLE + "\n\nmore")
    assert load_document(path).content_hash != before


def test_chunk_records_carry_metadata(tmp_path: Path) -> None:
    doc = load_document(write(tmp_path, "my doc.md", SAMPLE))
    records = build_chunk_records(doc)
    assert [r["id"] for r in records] == ["my-doc-0", "my-doc-1"]
    assert records[1]["section"] == "Sub"
    assert records[1]["content"] == "Sub\n\nworld"
    assert all(r["doc_id"] == "my-doc" for r in records)
    assert all(r["content_hash"] == doc.content_hash for r in records)


def test_load_documents_sorted_and_only_markdown(tmp_path: Path) -> None:
    write(tmp_path, "b.md", "# B\nx")
    write(tmp_path, "a.md", "# A\nx")
    write(tmp_path, "notes.txt", "ignored")
    assert [d.doc_id for d in load_documents(tmp_path)] == ["a", "b"]