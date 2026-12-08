# 增量 ingestion:比较本地文档和 index,只处理新增/修改/删除的文档。
# 运行 (项目根目录):
#   python -m scripts.ingest --dry-run   只打印计划,不改 index
#   python -m scripts.ingest             真正执行
import argparse
import time
from pathlib import Path

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    SearchableField,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)
from openai import OpenAI

from app.core.config import settings
from app.services.documents import load_documents
from app.services.sync import apply_sync

EMBEDDING_DIMENSIONS = 1536  # text-embedding-3-small 的 vector 长度
DOCS_DIR = Path("data/docs")
BATCH_SIZE = 10  # 每次 embedding request 只发 10 个 chunks,避免超过 TPM 限额


def build_index() -> SearchIndex:
    fields = [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True),
        # doc_id 要 filterable,才能按文档查 / 删
        SimpleField(name="doc_id", type=SearchFieldDataType.String, filterable=True),
        SearchableField(name="title", type=SearchFieldDataType.String),
        SimpleField(name="source_path", type=SearchFieldDataType.String),
        SearchableField(name="section", type=SearchFieldDataType.String),
        SimpleField(name="last_modified", type=SearchFieldDataType.String),
        SimpleField(name="content_hash", type=SearchFieldDataType.String),
                SimpleField(name="content_hash", type=SearchFieldDataType.String),
        SimpleField(
            name="allowed_groups",
            type=SearchFieldDataType.Collection(SearchFieldDataType.String),
            filterable=True,  # 必须 filterable,检索时才能按组过滤
        ),
        SearchableField(name="content", type=SearchFieldDataType.String),
        SearchField(
            name="embedding",
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True,
            vector_search_dimensions=EMBEDDING_DIMENSIONS,
            vector_search_profile_name="vec-profile",
        ),
    ]
    vector_search = VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name="hnsw")],
        profiles=[
            VectorSearchProfile(
                name="vec-profile", algorithm_configuration_name="hnsw"
            )
        ],
    )
    return SearchIndex(
        name=settings.azure_search_index, fields=fields, vector_search=vector_search
    )


class AzureIndexStore:
    def __init__(self, search: SearchClient, openai: OpenAI) -> None:
        self._search = search
        self._openai = openai

    def get_doc_hashes(self) -> dict[str, str]:
        # 以 index 为准:读出每个 chunk 的 doc_id 和 content_hash
        hashes: dict[str, str] = {}
        results = self._search.search(
            search_text="*", select=["doc_id", "content_hash"], top=10000
        )
        for r in results:
            hashes[r["doc_id"]] = r["content_hash"]
        return hashes

    def delete_doc(self, doc_id: str) -> int:
        results = self._search.search(
            search_text="*", filter=f"doc_id eq '{doc_id}'", select=["id"], top=10000
        )
        keys = [{"id": r["id"]} for r in results]
        if keys:
            self._search.delete_documents(keys)
        return len(keys)

    def upload_chunks(self, records: list[dict]) -> int:
        texts = [r["content"] for r in records]
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            response = self._openai.embeddings.create(
                model=settings.azure_openai_embedding_deployment,
                input=texts[start : start + BATCH_SIZE],
            )
            vectors.extend(item.embedding for item in response.data)
            time.sleep(1)  # 稍微放慢,避免 rate limit
        documents = [
            {**r, "embedding": v} for r, v in zip(records, vectors, strict=True)
        ]
        result = self._search.upload_documents(documents)
        return sum(1 for r in result if r.succeeded)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="只打印计划")
    args = parser.parse_args()

    credential = AzureKeyCredential(settings.azure_search_api_key)
    SearchIndexClient(settings.azure_search_endpoint, credential).create_or_update_index(
        build_index()
    )
    store = AzureIndexStore(
        SearchClient(
            settings.azure_search_endpoint, settings.azure_search_index, credential
        ),
        OpenAI(
            base_url=settings.azure_openai_endpoint,
            api_key=settings.azure_openai_api_key,
            max_retries=6,
        ),
    )

    plan = apply_sync(load_documents(DOCS_DIR), store, dry_run=args.dry_run)
    prefix = "[dry-run] would " if args.dry_run else ""
    print(f"{prefix}add:       {plan.added}")
    print(f"{prefix}update:    {plan.updated}")
    print(f"{prefix}delete:    {plan.deleted}")
    print(f"unchanged: {plan.unchanged}")


if __name__ == "__main__":
    main()