"""Collections and tags."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class CollectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name


class CollectionOut(BaseModel):
    id: str
    name: str
    documents: int


class OrganizeRequest(BaseModel):
    """Changes the collections and tags of several documents at once."""

    model_config = ConfigDict(extra="forbid")

    document_ids: list[str] = Field(min_length=1, max_length=1000)
    add_collections: list[str] = Field(default_factory=list, max_length=100)
    remove_collections: list[str] = Field(default_factory=list, max_length=100)
    add_tags: list[Tag] = Field(default_factory=list, max_length=50)
    remove_tags: list[Tag] = Field(default_factory=list, max_length=50)
