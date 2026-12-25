"""Searching company files (Phase 7, backlog E7-3 and E7-4; tables in migration 0033).

  GET /v1/orgs/{org}/knowledge/search?q=...   pieces of files that answer a question (knowledge.read)

Only files this person may see are searched: manager-only files only for people who manage files.
Each result says which file and where in it (page, sheet), for citing. Missing meaning numbers are
filled in after the answer has gone, while the free AI allowance lasts.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import BaseModel

from c2c_api.core.deps import OrgContext, require
from c2c_api.modules.knowledge import index

router = APIRouter(prefix="/v1/orgs/{org_id}/knowledge", tags=["knowledge"])
READ = Depends(require("knowledge.read"))


class SearchHit(BaseModel):
    document_id: uuid.UUID
    name: str
    folder: str
    label: str
    content: str
    score: float
    by_meaning: bool
    by_words: bool


class SearchResult(BaseModel):
    items: list[SearchHit]
    # Pieces of this company's files still without meaning numbers: found by their words only.
    pending: int


@router.get("/search", response_model=SearchResult)
async def search(
    background: BackgroundTasks,
    q: Annotated[str, Query(min_length=1, max_length=1000)],
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
    ctx: OrgContext = READ,
) -> SearchResult:
    hits = await index.search(ctx.session, ctx.org_id, q, manager="knowledge.manage" in ctx.permissions, limit=limit)
    pending = await index.missing(ctx.session, ctx.org_id)
    if pending:
        background.add_task(index.fill_later, ctx.actor.user.id, ctx.org_id)
    return SearchResult(
        items=[SearchHit(**{k: getattr(h, k) for k in SearchHit.model_fields}) for h in hits], pending=pending
    )
