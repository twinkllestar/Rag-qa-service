# 临时检查:打印每份文档切出的 sections,确认标题识别正确
from pathlib import Path

from app.services.documents import build_chunk_records, load_documents

for doc in load_documents(Path("data/docs")):
    records = build_chunk_records(doc)
    print(f"\n{doc.doc_id}  title={doc.title!r}  chunks={len(records)}")
    for r in records:
        print(f"  {r['id']:<32} section={r['section']!r}")