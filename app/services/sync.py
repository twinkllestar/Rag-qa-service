# 增量同步:比较本地文档和 index 的状态,只处理变化的部分。
# plan_sync 是纯函数;IndexStore 是 Protocol,测试用内存版,真实运行用 Azure 版
from dataclasses import dataclass, field
from typing import Protocol

from app.services.documents import Document, build_chunk_records


@dataclass(frozen=True)
class SyncPlan:
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)


class IndexStore(Protocol):
    def get_doc_hashes(self) -> dict[str, str]:
        """index 里现在有的 {doc_id: content_hash}"""
        ...

    def delete_doc(self, doc_id: str) -> int:
        """删除某个 doc_id 的全部 chunk,返回删了几个"""
        ...

    def upload_chunks(self, records: list[dict]) -> int:
        """上传 chunk records (会在这里补上 embedding),返回成功几个"""
        ...


def plan_sync(docs: list[Document], index_hashes: dict[str, str]) -> SyncPlan:
    local = {d.doc_id: d.content_hash for d in docs}
    plan = SyncPlan()
    for doc_id, content_hash in local.items():
        if doc_id not in index_hashes:
            plan.added.append(doc_id)
        elif index_hashes[doc_id] != content_hash:
            plan.updated.append(doc_id)
        else:
            plan.unchanged.append(doc_id)
    for doc_id in index_hashes:
        if doc_id not in local:
            plan.deleted.append(doc_id)
    return plan


def apply_sync(
    docs: list[Document], store: IndexStore, dry_run: bool = False
) -> SyncPlan:
    plan = plan_sync(docs, store.get_doc_hashes())
    if dry_run:
        return plan
    by_id = {d.doc_id: d for d in docs}
    for doc_id in plan.deleted:
        store.delete_doc(doc_id)
    for doc_id in plan.updated:
        store.delete_doc(doc_id)  # 先删旧的,改短后才不会残留
    for doc_id in plan.added + plan.updated:
        store.upload_chunks(build_chunk_records(by_id[doc_id]))
    return plan