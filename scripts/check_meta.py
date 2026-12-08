# 检查每份文档是否都有合法的 meta 文件 (没有的话,这份文档会没人能看到)
# 运行:python -m scripts.check_meta
from pathlib import Path

from app.services.documents import load_documents

problems = 0
for doc in load_documents(Path("data/docs")):
    if not doc.allowed_groups:
        problems += 1
        print(f"NO ALLOWED GROUPS (nobody can see it): {doc.doc_id}")
print(f"\nChecked. {problems} document(s) need attention.")