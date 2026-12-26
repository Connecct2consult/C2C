"""Storing, filling in and searching the pieces of company files (E7-3 to E7-5; migration 0038).

* ``store``: a file's pieces, in the same transaction as the file, so a file and its pieces are
  saved, replaced or deleted together. Deleting a file removes its pieces with it (the database
  does it, in the same transaction).
* ``fill``: the missing meaning numbers, a few at a time, when the free allowance allows. After an
  upload it runs once the answer has been sent; a search also starts it for what is still missing.
* ``search``: first only the pieces this person may see in this company (manager-only files only for
  managers), checked in the query itself and again by Row Level Security; then the ranking. Two
  rankings are combined: by meaning (when both the question and the piece have numbers from the
  same model) and by words (always, so search works while numbers are missing).
"""

from __future__ import annotations

import asyncio
import re
import uuid
from dataclasses import dataclass
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from c2c_api.core.db import get_sessionmaker, set_org_context, set_user_context
from c2c_api.modules.knowledge import chunks as chunking
from c2c_api.modules.knowledge.embed import BATCH, as_vector, get_embedder

log = structlog.get_logger()

# How close in meaning a piece must be to count (cosine distance, 0 = same, 2 = opposite). Pieces
# further away are found only by their words. Checked 2026-12-26 with the real Cloudflare model on a
# small sample (8 made-up passages, 14 questions): right passage 0.26 to 0.43, nearest one for a
# question with no answer 0.61 to 0.67; some wrong passages also within, ranked below. Tune with real use.
MAX_DISTANCE = 0.55
CANDIDATES = 40  # from each ranking, before combining
FILL_AT_ONCE = 400
_filling: set[uuid.UUID] = set()


@dataclass(frozen=True, slots=True)
class Hit:
    chunk_id: int
    document_id: uuid.UUID
    name: str
    folder: str
    label: str
    content: str
    score: float
    by_meaning: bool
    by_words: bool


async def store(s: AsyncSession, org_id: uuid.UUID, document_id: uuid.UUID, parts: list[tuple[str, str]]) -> int:
    """Replaces the file's pieces with ones cut from ``parts``. Call inside the file's transaction."""
    await s.execute(
        text("DELETE FROM c2c.knowledge_chunks WHERE document_id = :d AND org_id = :o"),
        {"d": document_id, "o": org_id},
    )
    pieces = chunking.split(parts)
    if pieces:
        await s.execute(
            text(
                "INSERT INTO c2c.knowledge_chunks (document_id, org_id, position, label, content)"
                " VALUES (:d, :o, :n, :label, :content)"
            ),
            [
                {"d": document_id, "o": org_id, "n": n, "label": p.label, "content": p.content}
                for n, p in enumerate(pieces)
            ],
        )
    return len(pieces)


async def fill(s: AsyncSession, org_id: uuid.UUID, user_id: uuid.UUID, limit: int = FILL_AT_ONCE) -> int:
    """Fills in missing numbers for pieces this person may see, within filling's own daily share.
    Each batch: read, end the transaction, ask Cloudflare, then write, so no transaction stays open
    while waiting. Work done before the allowance runs out is kept. Returns how many were filled."""
    embedder = get_embedder()
    done = 0
    while done < limit:
        rows = (
            await s.execute(
                text(
                    "SELECT id, label, content FROM c2c.knowledge_chunks"
                    " WHERE org_id = :o AND embedding IS NULL ORDER BY id LIMIT :n"
                ),
                {"o": org_id, "n": min(BATCH, limit - done)},
            )
        ).all()
        if not rows:
            break
        await s.commit()
        vectors = await embedder.embed([f"{label}\n{content}".strip() for _, label, content in rows], fill=True)
        await set_user_context(s, user_id)
        await set_org_context(s, org_id)
        if vectors is None:
            break
        await s.execute(
            text(
                "UPDATE c2c.knowledge_chunks SET embedding = CAST(:v AS extensions.halfvec), embedding_model = :m"
                " WHERE id = :id AND embedding IS NULL"
            ),
            [{"id": cid, "v": as_vector(v), "m": embedder.model} for (cid, _, _), v in zip(rows, vectors, strict=True)],
        )
        await s.commit()
        await set_user_context(s, user_id)
        await set_org_context(s, org_id)
        done += len(rows)
    return done


async def fill_later(user_id: uuid.UUID, org_id: uuid.UUID) -> None:
    """Run after an answer has gone: its own session, as the person who asked. Never raises. One at
    a time per company on this server, so several uploads together do not ask twice for the same."""
    if org_id in _filling:
        return
    _filling.add(org_id)
    try:
        async with get_sessionmaker()() as s:
            await set_user_context(s, user_id)
            await set_org_context(s, org_id)
            filled = await fill(s, org_id, user_id)
            await s.commit()
        if filled:
            log.info("knowledge.filled", org_id=str(org_id), pieces=filled)
    except Exception:  # noqa: BLE001 - a background step must not take the server down
        log.exception("knowledge.fill_failed", org_id=str(org_id))
    finally:
        _filling.discard(org_id)


async def missing(s: AsyncSession, org_id: uuid.UUID) -> int:
    return int(
        (
            await s.execute(
                text("SELECT count(*) FROM c2c.knowledge_chunks WHERE org_id = :o AND embedding IS NULL"),
                {"o": org_id},
            )
        ).scalar_one()
    )


def _words_query(question: str) -> str | None:
    """Any of the question's words, as a safe search expression (letters and digits only)."""
    words = list(dict.fromkeys(w for w in re.findall(r"\w+", question.lower()) if len(w) > 1))[:20]
    return " | ".join(words) or None


QUESTION_WAIT = 5.0  # seconds to wait for a question's numbers before searching by words alone


async def question_vector(question: str) -> list[float] | None:
    """The question's meaning numbers, or None when they cannot be had quickly (refused, used up,
    slow): search then goes by words. Call it with no database transaction open."""
    question = question.strip()[:1000]
    if not question:
        return None
    try:
        vectors = await asyncio.wait_for(get_embedder().embed([question]), QUESTION_WAIT)
    except TimeoutError:
        log.warning("knowledge.question_slow")
        return None
    return vectors[0] if vectors else None


async def search(
    s: AsyncSession,
    org_id: uuid.UUID,
    question: str,
    *,
    manager: bool,
    limit: int = 5,
    vector: list[float] | None = None,
    embed: bool = True,
) -> list[Hit]:
    """The pieces of this company's files that best answer ``question``, among those this person
    may see. ``manager`` = may see manager-only files (knowledge.manage). ``vector``: the question's
    numbers if already known; with ``embed`` False they are not asked for here."""
    question = question.strip()[:1000]
    words = _words_query(question)
    if vector is None and embed:
        vector = await question_vector(question)
    vectors = [vector] if vector is not None else None
    if words is None and vectors is None:
        return []
    args: dict[str, Any] = {"o": org_id, "manager": manager, "k": CANDIDATES, "limit": limit}
    rankings = []
    if vectors is not None:
        args |= {"v": as_vector(vectors[0]), "m": get_embedder().model, "far": MAX_DISTANCE}
        rankings.append(
            "by_meaning AS (SELECT id, row_number() OVER (ORDER BY dist, id) AS r FROM ("
            " SELECT id, embedding OPERATOR(extensions.<=>) CAST(:v AS extensions.halfvec) AS dist"
            " FROM visible WHERE embedding_model = :m) x WHERE dist <= :far ORDER BY dist, id LIMIT :k)"
        )
    else:
        rankings.append("by_meaning AS (SELECT NULL::bigint AS id, NULL::bigint AS r WHERE false)")
    if words is not None:
        args["q"] = words
        rankings.append(
            "by_words AS (SELECT id, row_number() OVER (ORDER BY rank DESC, id) AS r FROM ("
            " SELECT id, ts_rank_cd(words, to_tsquery('english', :q)) AS rank FROM visible"
            " WHERE words @@ to_tsquery('english', :q)) x ORDER BY rank DESC, id LIMIT :k)"
        )
    else:
        rankings.append("by_words AS (SELECT NULL::bigint AS id, NULL::bigint AS r WHERE false)")
    sql = (
        # MATERIALIZED: the permission filter is applied to every piece first, then ranked.
        "WITH visible AS MATERIALIZED ("  # noqa: S608 - fixed text only; values are bound
        " SELECT c.id, c.document_id, c.label, c.content, c.words, c.embedding, c.embedding_model,"
        " d.name, d.folder FROM c2c.knowledge_chunks c"
        " JOIN c2c.knowledge_documents d ON d.id = c.document_id AND d.org_id = c.org_id"
        " WHERE c.org_id = :o AND d.org_id = :o AND (NOT d.restricted OR :manager)), "
        + ", ".join(rankings)
        + " SELECT v.id, v.document_id, v.name, v.folder, v.label, v.content,"
        " coalesce(1.0 / (60 + m.r), 0) + coalesce(1.0 / (60 + w.r), 0) AS score,"
        " m.id IS NOT NULL AS by_meaning, w.id IS NOT NULL AS by_words"
        " FROM visible v LEFT JOIN by_meaning m ON m.id = v.id LEFT JOIN by_words w ON w.id = v.id"
        " WHERE m.id IS NOT NULL OR w.id IS NOT NULL ORDER BY score DESC, v.id LIMIT :limit"
    )
    rows = (await s.execute(text(sql), args)).all()
    return [
        Hit(
            chunk_id=r[0],
            document_id=r[1],
            name=r[2],
            folder=r[3],
            label=r[4],
            content=r[5],
            score=float(r[6]),
            by_meaning=r[7],
            by_words=r[8],
        )
        for r in rows
    ]
