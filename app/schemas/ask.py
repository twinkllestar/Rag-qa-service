# Request / response 的数据格式。FastAPI 用它们做 validation 和生成 /docs
from pydantic import BaseModel, ConfigDict, Field


class AskRequest(BaseModel):
    # str_strip_whitespace:先去掉前后空白,再检查长度。所以 "   " 会变成 "",被 min_length 挡掉
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=1000)


class Source(BaseModel):
    chunk_id: str  # 引用用的 id,例如 fastapi-dependencies-3
    text: str
    score: float
    doc_id: str = ""  # 所属文档
    title: str = ""
    source_path: str = ""  # 原始文件位置,用来追溯来源
    section: str = ""  # 所属的最近标题


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]