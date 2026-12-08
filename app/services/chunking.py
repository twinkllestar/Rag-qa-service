# Chunking:把长文档切成小段。
# chunk_text:按长度切。chunk_markdown:先按标题切成 sections,再按长度兜底
import re
from dataclasses import dataclass

# 标题:Markdown 的 "# Title",或者网页复制过来的 "Title¶"
HEADING = re.compile(r"^(?:#{1,6}\s+(?P<md>\S.*?)|(?P<pilcrow>\S.*?)¶)\s*$")


@dataclass(frozen=True)
class Chunk:
    section: str  # 这个 chunk 所属的最近标题,没有标题就是 ""
    text: str


def chunk_text(text: str, max_chars: int = 800) -> list[str]:
    # 先按空行切成 paragraphs,过长的 paragraph 再硬切
    pieces: list[str] = []
    for paragraph in text.split("\n\n"):
        paragraph = paragraph.strip()
        while len(paragraph) > max_chars:
            pieces.append(paragraph[:max_chars])
            paragraph = paragraph[max_chars:]
        if paragraph:
            pieces.append(paragraph)

    # 再把相邻的短 paragraphs 合并,直到快超过 max_chars
    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + len(piece) + 2 > max_chars:
            chunks.append(current)
            current = piece
        else:
            current = f"{current}\n\n{piece}" if current else piece
    if current:
        chunks.append(current)
    return chunks


def split_sections(text: str) -> list[tuple[str, str]]:
    # 返回 [(标题, 正文), ...]。第一个 section 的标题可能是 "" (标题之前的内容)
    sections: list[tuple[str, str]] = []
    heading = ""
    buffer: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence  # 代码块里的 "# comment" 不是标题
        match = None if in_fence else HEADING.match(line.strip())
        if match:
            sections.append((heading, "\n".join(buffer)))
            heading = (match.group("md") or match.group("pilcrow")).strip()
            buffer = []
        else:
            buffer.append(line)
    sections.append((heading, "\n".join(buffer)))
    return sections


def chunk_markdown(text: str, max_chars: int = 800) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section, body in split_sections(text):
        for piece in chunk_text(body, max_chars):
            chunks.append(Chunk(section=section, text=piece))
    return chunks