"""Collections group documents, so a search can be limited to them."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response

from app.api.dependencies import Services
from app.api.errors import ErrorResponse
from app.core.container import Container
from app.core.errors import ConflictError, NotFoundError
from app.models.collections import CollectionIn, CollectionOut

router = APIRouter(prefix="/api/collections", tags=["collections"])


def _list(services: Container) -> list[CollectionOut]:
    return [
        CollectionOut(id=row.id, name=row.name, documents=count)
        for row, count in services.collections.list_all()
    ]


def _free_name(services: Container, name: str, but: str | None = None) -> str:
    name = " ".join(name.split())
    if any(c.name.casefold() == name.casefold() and c.id != but for c in _list(services)):
        raise ConflictError(f"There is already a collection named '{name}'.")
    return name


def _find(services: Container, collection_id: str) -> CollectionOut:
    for collection in _list(services):
        if collection.id == collection_id:
            return collection
    raise NotFoundError("This collection does not exist any more.")


@router.get("")
def list_collections(services: Services) -> list[CollectionOut]:
    return _list(services)


@router.post("", status_code=201, responses={409: {"model": ErrorResponse}})
def create_collection(body: CollectionIn, services: Services) -> CollectionOut:
    collection_id = uuid.uuid4().hex[:12]
    services.collections.create(collection_id, _free_name(services, body.name))
    return _find(services, collection_id)


@router.patch("/{collection_id}", responses={code: {"model": ErrorResponse} for code in (404, 409)})
def rename_collection(collection_id: str, body: CollectionIn, services: Services) -> CollectionOut:
    _find(services, collection_id)
    services.collections.rename(collection_id, _free_name(services, body.name, collection_id))
    return _find(services, collection_id)


@router.delete("/{collection_id}", status_code=204, responses={404: {"model": ErrorResponse}})
def delete_collection(collection_id: str, services: Services) -> Response:
    """The documents stay in the library."""
    _find(services, collection_id)
    services.collections.delete(collection_id)
    return Response(status_code=204)
