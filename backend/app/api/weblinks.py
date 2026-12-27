"""The "Mis webs" bookmarks, authenticated."""

from __future__ import annotations

import base64
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.api.deps import CurrentUser, DbSession
from app.models.web_link import WebLink

router = APIRouter(prefix="/weblinks", tags=["weblinks"])


class WebLinkIn(BaseModel):
    name: str = Field(max_length=100)
    url: str = Field(max_length=2000)

    @field_validator("name", "url")
    @classmethod
    def _strip(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Falta un dato")
        return value.strip()

    @field_validator("url")
    @classmethod
    def _web_only(cls, value: str) -> str:
        # javascript: or data: would run inside LazyPlayer.
        parts = urlsplit(value)
        spaced = len(value.split()) != 1
        if spaced or parts.scheme not in ("http", "https") or not parts.netloc:
            raise ValueError("La dirección debe empezar por http:// o https://")
        return value


_JPEG_PREFIX = "data:image/jpeg;base64,"


class ThumbnailIn(BaseModel):
    # The browser shrinks the screenshot to a small JPEG before sending it.
    image: str = Field(max_length=300_000)

    @field_validator("image")
    @classmethod
    def _jpeg_only(cls, value: str) -> str:
        data = value.removeprefix(_JPEG_PREFIX)
        try:
            raw = base64.b64decode(data, validate=True)
        except ValueError:
            raw = b""
        if data == value or not raw.startswith(b"\xff\xd8\xff"):
            raise ValueError("Eso no parece una imagen")
        return value


def _payload(link: WebLink) -> dict:
    return {"id": link.id, "name": link.name, "url": link.url, "thumbnail": link.thumbnail}


@router.get("")
def list_links(user: CurrentUser, db: DbSession) -> list[dict]:
    return [_payload(link) for link in db.query(WebLink).order_by(WebLink.id)]


@router.post("", status_code=201)
def add_link(body: WebLinkIn, user: CurrentUser, db: DbSession) -> dict:
    link = WebLink(name=body.name, url=body.url)
    db.add(link)
    db.commit()
    db.refresh(link)
    return _payload(link)


@router.put("/{link_id}/thumbnail")
def set_thumbnail(link_id: int, body: ThumbnailIn, user: CurrentUser, db: DbSession) -> dict:
    link = db.get(WebLink, link_id)
    if link is None:
        raise HTTPException(status_code=404, detail="Esa web ya no existe")
    link.thumbnail = body.image
    db.commit()
    return _payload(link)


@router.delete("/{link_id}", status_code=204)
def delete_link(link_id: int, user: CurrentUser, db: DbSession) -> None:
    link = db.get(WebLink, link_id)
    if link is None:
        raise HTTPException(status_code=404, detail="Esa web ya no existe")
    db.delete(link)
    db.commit()
