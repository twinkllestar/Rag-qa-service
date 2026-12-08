# Documents:读取 data/docs 里的文件,生成 metadata 和可以上传的 chunk records。
# 权限放在 xxx.meta.json 里,和内容分开。都是纯函数 (不碰 Azure),所以容易测试
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.auth import GROUP_PATTERN
from app.services.chunking import chunk_markdown, split_sections


@dataclass(frozen=True)
class Document:
    doc_id: str
    title: str
    source_path: str
    last_modified: str
    content_hash: str  # 内容 + 权限的 SHA-256,任何一个变了 hash 就变
    text: str
    allowed_groups: tuple[str, ...] = ()  # 空 = 没人能看 (fail closed)


def safe_id(name: str) -> str:
    # Azure Search 的 key 只允许字母、数字、_ -
    return re.sub(r"[^A-Za-z0-9_-]", "-", name)


def extract_title(text: str, fallback: str) -> str:
    for heading, _ in split_sections(text):
        if heading:
            return heading
    return fallback


def load_allowed_groups(doc_path: Path) -> tuple[str, ...]:
    # a.md 的权限在 a.meta.json。文件不存在、格式不对、内容不合法,一律返回 () = 没人能看
    meta_path = doc_path.with_suffix(".meta.json")
    if not meta_path.exists():
        return ()
    try:
        groups = json.loads(meta_path.read_text(encoding="utf-8"))["allowed_groups"]
    except (ValueError, KeyError, TypeError):
        return ()
    if not isinstance(groups, list):
        return ()
    valid = {g for g in groups if isinstance(g, str) and GROUP_PATTERN.match(g)}
    return tuple(sorted(valid))


def compute_hash(text: str, groups: tuple[str, ...]) -> str:
    # 权限也算进 hash:只改权限、不改内容,同步也会发现并更新
    payload = f"{text}\n--allowed_groups--\n{','.join(groups)}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_document(path: Path) -> Document:
    # read_text 会把 Windows 的 \r\n 统一成 \n,所以不同系统算出的 hash 一致
    text = path.read_text(encoding="utf-8")
    groups = load_allowed_groups(path)
    modified = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC).isoformat()
    return Document(
        doc_id=safe_id(path.stem),
        title=extract_title(text, path.stem),
        source_path=path.as_posix(),
        last_modified=modified,
        content_hash=compute_hash(text, groups),
        text=text,
        allowed_groups=groups,
    )


def load_documents(docs_dir: Path) -> list[Document]:
    return [load_document(p) for p in sorted(docs_dir.glob("*.md"))]


def build_chunk_records(doc: Document) -> list[dict[str, Any]]:
    # 每个 chunk 一条 record,权限继承自所属文档。embedding 在上传时才加。
    # content 前面拼上 section 标题,让 embedding 和 keyword 搜索都能用到标题信息
    records: list[dict[str, Any]] = []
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
                "allowed_groups": list(doc.allowed_groups),
                "content": content,
            }
        )
    return records