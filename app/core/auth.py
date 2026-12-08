# 身份和用户组。用户组由服务端决定,前端传来的 groups 一律不信。
# 真实系统里:验证 Entra ID 的 token,从 claims 里读 groups。
# 这个项目只做检索侧的过滤机制,没有做身份集成,下面的 DEMO_USERS 只用于演示和 test
import re
from dataclasses import dataclass
from typing import Annotated

from fastapi import Header, HTTPException

# 组名只允许字母、数字、_ -,这样拼进 search filter 时不可能有注入
GROUP_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


@dataclass(frozen=True)
class User:
    user_id: str
    groups: tuple[str, ...]


# DEMO ONLY:固定 token 对应固定用户。dave 没有任何组,用来测试 fail closed
DEMO_USERS: dict[str, User] = {
    "demo-token-alice": User("alice", ("public", "staff")),
    "demo-token-bob": User("bob", ("public", "research")),
    "demo-token-carol": User("carol", ("public",)),
    "demo-token-dave": User("dave", ()),
}


def get_current_user(authorization: Annotated[str | None, Header()] = None) -> User:
    scheme, _, token = (authorization or "").partition(" ")
    user = DEMO_USERS.get(token) if scheme.lower() == "bearer" else None
    if user is None:
        # 没有凭证、凭证无效、格式不对,都是同一个笼统的 401
        raise HTTPException(status_code=401, detail="Invalid or missing credentials.")
    return user