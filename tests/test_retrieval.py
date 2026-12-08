# 测试 AzureSearchRetriever:用 fake client,不碰真实 Azure
from types import SimpleNamespace

from app.services.retrieval import AzureSearchRetriever, build_group_filter


class FakeOpenAI:
    def __init__(self) -> None:
        self.embedding_calls: list[dict] = []
        self.embeddings = SimpleNamespace(create=self._create)

    def _create(self, **kwargs) -> SimpleNamespace:
        self.embedding_calls.append(kwargs)
        return SimpleNamespace(data=[SimpleNamespace(embedding=[0.1, 0.2, 0.3])])


class FakeSearchClient:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def search(self, **kwargs) -> list[dict]:
        self.calls.append(kwargs)
        return [{"id": "doc-0", "content": "some text", "@search.score": 0.5}]


def test_retriever_does_hybrid_search_and_maps_results() -> None:
    search = FakeSearchClient()
    openai = FakeOpenAI()
    retriever = AzureSearchRetriever(search, openai, "embedding")  # type: ignore[arg-type]

    sources = retriever.search("what is x?", ["public"])

    assert openai.embedding_calls[0]["model"] == "embedding"
    assert search.calls[0]["search_text"] == "what is x?"  # keyword 部分
    assert len(search.calls[0]["vector_queries"]) == 1  # vector 部分
    assert sources[0].chunk_id == "doc-0"
    assert sources[0].text == "some text"
    assert sources[0].score == 0.5


def test_retriever_maps_metadata_fields() -> None:
    class RichSearch:
        def search(self, **kwargs) -> list[dict]:
            return [
                {
                    "id": "a-0",
                    "content": "c",
                    "@search.score": 0.1,
                    "doc_id": "a",
                    "title": "A",
                    "source_path": "data/docs/a.md",
                    "section": "Intro",
                }
            ]

    retriever = AzureSearchRetriever(RichSearch(), FakeOpenAI(), "embedding")  # type: ignore[arg-type]
    source = retriever.search("q", ["public"])[0]
    assert (source.doc_id, source.title, source.source_path, source.section) == (
        "a",
        "A",
        "data/docs/a.md",
        "Intro",
    )


def test_group_filter_is_applied_to_the_search_call() -> None:
    search = FakeSearchClient()
    retriever = AzureSearchRetriever(search, FakeOpenAI(), "embedding")  # type: ignore[arg-type]
    retriever.search("q", ["staff", "public"])
    assert search.calls[0]["filter"] == (
        "allowed_groups/any(g: search.in(g, 'public,staff'))"
    )


def test_group_filter_drops_unsafe_group_names() -> None:
    assert build_group_filter(["staff", "x') or true or ('", "staff"]) == (
        "allowed_groups/any(g: search.in(g, 'staff'))"
    )
    assert build_group_filter(["x') or true or ('"]) is None


def test_no_groups_fails_closed_without_calling_azure() -> None:
    search = FakeSearchClient()
    openai = FakeOpenAI()
    retriever = AzureSearchRetriever(search, openai, "embedding")  # type: ignore[arg-type]
    assert retriever.search("q", []) == []
    assert search.calls == []
    assert openai.embedding_calls == []