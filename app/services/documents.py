# Documents:读取 data/docs 里的文件,生成 metadata 和可以上传的 chunk records。
# 都是纯函数 (不碰 Azure),所以容易测试。增量同步 (Step B) 也会复用它
import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.services.chunking import chunk_markdown, split_sections


@dataclass(frozen=True)
class Document:
    doc_id: str
    title: str
    source_path: str
    last_modified: str
    content_hash: str  # SHA-256,内容变了 hash 就变,增量同步靠它判断
    text: str


def safe_id(name: str) -> str:
    # Azure Search 的 key 只允许字母、数字、_ -
    return re.sub(r"[^A-Za-z0-9_-]", "-", name)


def extract_title(text: str, fallback: str) -> str:
    for heading, _ in split_sections(text):
        if heading:
            return heading
    return fallback


def load_document(path: Path) -> Document:
    # read_text 会把 Windows 的 \r\n 统一成 \n,所以不同系统算出的 hash 一致
    text = path.read_text(encoding="utf-8")
    modified = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC).isoformat()
    return Document(
        doc_id=safe_id(path.stem),
        title=extract_title(text, path.stem),
        source_path=path.as_posix(),
        last_modified=modified,
        content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        text=text,
    )


def load_documents(docs_dir: Path) -> list[Document]:
    return [load_document(p) for p in sorted(docs_dir.glob("*.md"))]


def build_chunk_records(doc: Document) -> list[dict[str, str]]:
    # 每个 chunk 一条 record。embedding 以后再加。
    # content 前面拼上 section 标题,让 embedding 和 keyword 搜索都能用到标题信息
    records: list[dict[str, str]] = []
    for i, chunk in enumerate(chunk_markdown(doc.text)):
        content = f"{chunk.section}\n\n{chunk.text}" if chunk.section else chunk.text
        records.append(
            {
                "id": f"{doc.doc_id}-{i}",
                "doc_id": doc.doc_id,
                "title": doc.title,
                "source_path": doc.source_path,
                "section": chunk.section,
                "last_modified": doc.last_modified,
                "content_hash": doc.content_hash,
                "content": content,
            }
        )
    return records