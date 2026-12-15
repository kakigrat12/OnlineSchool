from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from onlineschool.domain import Submission


class Principal(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    user_id: str = Field(min_length=1)
    role: Literal["student", "teacher"]
    assignment_ids: tuple[str, ...] = ()

    def can_access(self, submission: Submission) -> bool:
        if self.role == "student":
            return submission.student_id == self.user_id
        return submission.assignment_id in self.assignment_ids


def load_principals(path: Path) -> dict[str, Principal]:
    if not path.is_file():
        raise RuntimeError("Создайте auth.local.json по образцу auth.example.json")
    try:
        principals = TypeAdapter(dict[str, Principal]).validate_json(path.read_bytes())
    except ValidationError:
        raise ValueError("Некорректный формат auth.local.json") from None

    if not principals or any(not key.strip() or key.startswith("<") for key in principals):
        raise ValueError("Укажите токены вместо заглушек в auth.local.json")
    return principals


bearer = HTTPBearer(auto_error=False)


async def get_principal(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal:
    token = credentials.credentials if credentials else None
    principal = request.app.state.principals.get(token)
    if principal is None:
        raise HTTPException(401, "Требуется авторизация", headers={"WWW-Authenticate": "Bearer"})
    return principal


CurrentUser = Annotated[Principal, Depends(get_principal)]
