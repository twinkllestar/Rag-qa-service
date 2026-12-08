# 测试 chunking 的边界情况
from app.services.chunking import chunk_markdown, chunk_text


def test_short_text_is_single_chunk() -> None:
    assert chunk_text("hello world") == ["hello world"]


def test_empty_text_gives_no_chunks() -> None:
    assert chunk_text("   \n\n  ") == []


def test_paragraphs_are_merged_up_to_limit() -> None:
    text = "aaaa\n\nbbbb\n\ncccc"
    chunks = chunk_text(text, max_chars=10)
    assert chunks == ["aaaa\n\nbbbb", "cccc"]


def test_long_paragraph_is_split() -> None:
    chunks = chunk_text("x" * 25, max_chars=10)
    assert all(len(c) <= 10 for c in chunks)
    assert "".join(chunks) == "x" * 25

def test_markdown_headings_become_sections() -> None:
    text = "Intro line\n\n# Title\nbody one\n\n## Part A\nbody two"
    chunks = chunk_markdown(text)
    assert [(c.section, c.text) for c in chunks] == [
        ("", "Intro line"),
        ("Title", "body one"),
        ("Part A", "body two"),
    ]


def test_pilcrow_headings_from_web_copy_are_sections() -> None:
    text = "Dependencies¶\nFastAPI is great\n\nWhat is DI¶\nIt means X"
    chunks = chunk_markdown(text)
    assert [(c.section, c.text) for c in chunks] == [
        ("Dependencies", "FastAPI is great"),
        ("What is DI", "It means X"),
    ]


def test_hash_inside_code_fence_is_not_a_heading() -> None:
    chunks = chunk_markdown("```python\n# just a comment\n```\ntext")
    assert len(chunks) == 1
    assert chunks[0].section == ""


def test_long_section_is_split_but_keeps_its_heading() -> None:
    chunks = chunk_markdown("# Big\n" + "x" * 25, max_chars=10)
    assert len(chunks) == 3
    assert all(c.section == "Big" for c in chunks)