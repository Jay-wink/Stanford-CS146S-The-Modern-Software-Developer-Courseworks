from typing import Annotated

from pydantic import BaseModel
from pydantic.types import StringConstraints

NoteTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
NoteContent = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)
]


class NoteCreate(BaseModel):
    title: NoteTitle
    content: NoteContent


class NoteUpdate(BaseModel):
    title: NoteTitle
    content: NoteContent


class NoteRead(BaseModel):
    id: int
    title: str
    content: str

    class Config:
        from_attributes = True


class ActionItemCreate(BaseModel):
    description: str


class ActionItemRead(BaseModel):
    id: int
    description: str
    completed: bool

    class Config:
        from_attributes = True
