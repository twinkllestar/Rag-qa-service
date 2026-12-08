# Retriever:根据 question 和用户的组,找出用户有权看的相关文档片段 (chunks)
from typing import Protocol

from azure.search.documents import SearchClient
from azure.search.documents.models import VectorFilterMode, VectorizedQuery
from openai import OpenAI

from app.core.auth import GROUP_PATTERN
from app.schemas.ask import Source

# 只取需要的字段 (不取 embedding,体积大而且用不到)
SELECT_FIELDS = ["id", "content", "doc_id", "title", "source_path", "section"]


class Retriever(Protocol):
    # groups 由服务端从用户身份得出,不是前端传的
    def search(self, question: str, groups: list[str]) -> list[Source]: ...


def _fake_source(chunk_id: str, doc_id: str, title: str, text: str) -> Source:
    return Source(
        chunk_id=chunk_id,
        doc_id=doc_id,
        title=title,
        source_path=f"data/docs/{doc_id}.md",
        section="Overview",
        text=text,
        score=0.9,
    )


# (chunk, 允许的组)。三份 chunk 分属不同的组,用来测试权限过滤
_FAKE_CORPUS: list[tuple[Source, set[str]]] = [
    (_fake_source("pub-0", "public-doc", "Public", "A public fact."), {"public"}),
    (_fake_source("staff-0", "staff-doc", "Staff", "A staff-only fact."), {"staff"}),
    (_fake_source("research-0", "research-doc", "Research", "A research-only fact."), {"research"}),
]


class FakeRetriever:
    # 假的版本:不看 question,只按组过滤,用于开发和 test
    def search(self, question: str, groups: list[str]) -> list[Source]:
        allowed = set(groups)
        return [source for source, doc_groups in _FAKE_CORPUS if doc_groups & allowed]


def build_group_filter(groups: list[str]) -> str | None:
    # 只保留合法的组名 (防止注入),没有合法的组就返回 None
    safe = sorted({g for g in groups if GROUP_PATTERN.match(g)})
    if not safe:
        return None
    return f"allowed_groups/any(g: search.in(g, '{','.join(safe)}'))"


class AzureSearchRetriever:
    def __init__(
        self,
        search_client: SearchClient,
        openai_client: OpenAI,
        embedding_deployment: str,
        top_k: int = 5,
    ) -> None:
        # 两个 client 都从外面传进来 (dependency injection),方便 test 时换成 fake
        self._search = search_client
        self._openai = openai_client
        self._embedding_deployment = embedding_deployment
        self._top_k = top_k

    def search(self, question: str, groups: list[str]) -> list[Source]:
        group_filter = build_group_filter(groups)
        if group_filter is None:
            return []  # fail closed:没有组就什么都查不到,连 embedding 都不调用

        embedding = (
            self._openai.embeddings.create(
                model=self._embedding_deployment, input=question
            )
            .data[0]
            .embedding
        )
        vector_query = VectorizedQuery(
            vector=embedding, k_nearest_neighbors=self._top_k, fields="embedding"
        )
        # filter 对 keyword 和 vector 两路都生效;PRE_FILTER = 先过滤再做向量检索
        results = self._search.search(
            search_text=question,
            vector_queries=[vector_query],
            filter=group_filter,
            vector_filter_mode=VectorFilterMode.PRE_FILTER,
            top=self._top_k,
            select=SELECT_FIELDS,
        )
        return [
            Source(
                chunk_id=r["id"],
                text=r["content"],
                score=float(r["@search.score"]),
                doc_id=r.get("doc_id") or "",
                title=r.get("title") or "",
                source_path=r.get("source_path") or "",
                section=r.get("section") or "",
            )
            for r in results
        ]