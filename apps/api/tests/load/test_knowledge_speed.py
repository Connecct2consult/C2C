# ruff: noqa: S608, E501, S311 - SQL from fixed text in this file only; made-up numbers
"""Speed check of file search with a lot of made-up data (E7-3, E7-4). Not part of the normal tests.

    docker run -d --rm --name c2c-testpg -e POSTGRES_PASSWORD=postgres -p 127.0.0.1:55432:5432 pgvector/pgvector:pg17
    TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:55432/postgres \
      C2C_LOAD=1 C2C_LOAD_FILES=500 uv run pytest tests/load/test_knowledge_speed.py -s

One company with C2C_LOAD_FILES files (default 500; one in ten for managers only) of 100 search
pieces each, all with made-up meaning numbers, plus ten ordinary companies. Asks the search page
and the AI's search (the same query as the knowledge.search tool) as the owner, who may see every
file, and as a standard employee, who may not see the managers-only ones. Prints the usual and the
worst time of each and the table's size, and checks that the meaning ranking is exact for what is
stored: the same pieces, in the same order, as working it out directly over the pieces that person
may see. When the numbers are stored at half precision, it also prints how far that moves the
ranking and the distances compared with full precision, for questions near one topic and between
several (so that many pieces lie near the 0.55 cut-off).

C2C_LOAD_EARLIER=1 also measures the earlier wording of the access rules (before migration 0037).
"""

import hashlib
import os
import random
import statistics
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from sqlalchemy import text

from tests.conftest import TestUser, make_token

pytestmark = [
    pytest.mark.db,
    pytest.mark.skipif(not os.environ.get("C2C_LOAD"), reason="set C2C_LOAD=1 to run the speed check"),
]

FILES = int(os.environ.get("C2C_LOAD_FILES", "500"))
PIECES = 100  # a file
OTHERS = 10  # ordinary companies, 20 files of 50 pieces each
ROUNDS = 7
# Usual time allowed for each call, by the number of pieces: about twice the slowest usual time
# measured on 2026-12-26 on the laptop (docs/TESTING.md), with TEST_DATABASE_URL set to
# PostgreSQL 17 with pgvector 1.0 (image pgvector/pgvector:pg17; Supabase has 0.8). The built-in
# test database (pgserver, pgvector 0.6) is several times slower, so these limits do not apply there.
LIMIT_MS = {50_000: 1200, 5_000: 250, 1_000: 150}
WORDS = "invoice lease salary contract holiday budget supplier pension travel insurance".split()

ORG = "md5('korg-' || o)::uuid"
DOC = "md5('kdoc-' || o || '-' || f)::uuid"
OWNER = "md5('kuser-' || o || '-1')::uuid"


def seed_sql(model: str, column: str) -> list[str]:
    """Statements that add company 0 (large) and the ordinary ones. Run without triggers. `column`
    is the stored numbers' type; kpieces keeps each piece's numbers at full precision too."""
    files = f"generate_series(0, {OTHERS}) AS o CROSS JOIN LATERAL generate_series(1, CASE WHEN o = 0 THEN {FILES} ELSE 20 END) AS f"
    pieces = f"{files} CROSS JOIN LATERAL generate_series(0, CASE WHEN o = 0 THEN {PIECES} ELSE 50 END - 1) AS p"
    vocabulary = "ARRAY['" + "','".join(WORDS) + "']"
    words = f"array_to_string(ARRAY(SELECT ({vocabulary})[1 + (p * 7 + f * 3 + k * k) % 10] FROM generate_series(1, 30) k), ' ')"
    return [
        # Ten made-up topics; every piece is near one of them (closeness about 0.15), far from the rest.
        "CREATE TEMP TABLE kcentres AS SELECT k, ARRAY(SELECT random() - 0.5 FROM generate_series(1, 1024 + 0 * k)) AS v"
        " FROM generate_series(0, 9) k",
        f"CREATE TEMP TABLE kpieces AS SELECT {DOC} AS document_id, p AS position,"
        " ARRAY(SELECT c.v[i] + (random() - 0.5) * 0.6 FROM generate_series(1, 1024) i ORDER BY i)::extensions.vector AS v"
        f" FROM {pieces} JOIN kcentres c ON c.k = (p + f) % 10",
        "CREATE UNIQUE INDEX ON kpieces (document_id, position)",
        "INSERT INTO c2c.users (id, email) SELECT md5('kuser-' || o || '-' || n)::uuid, 'k-' || o || '-' || n || '@example.com'"
        f" FROM generate_series(0, {OTHERS}) o, generate_series(1, 2) n",
        f"INSERT INTO c2c.organizations (id, name, slug, created_by) SELECT {ORG}, 'Files company ' || o, 'kfiles-' || o,"
        f" {OWNER} FROM generate_series(0, {OTHERS}) o",
        "INSERT INTO c2c.organization_members (id, org_id, user_id, role_id, status)"
        f" SELECT md5('kmember-' || o || '-' || n)::uuid, {ORG}, md5('kuser-' || o || '-' || n)::uuid, (SELECT id FROM c2c.roles WHERE key ="
        f" CASE WHEN n = 1 THEN 'org_owner' ELSE 'standard_employee' END), 'active' FROM generate_series(0, {OTHERS}) o,"
        " generate_series(1, 2) n",
        "INSERT INTO c2c.knowledge_documents (id, org_id, name, kind, size_bytes, sha256, storage_path, restricted,"
        " scan_status, text_status, created_by)"
        f" SELECT {DOC}, {ORG}, 'File ' || f || '.txt', 'txt', 1000, md5(f::text) || md5(o::text),"
        f" {ORG}::text || '/' || {DOC}::text, f % 10 = 0, 'not_scanned', 'ready', {OWNER} FROM {files}",
        "INSERT INTO c2c.knowledge_document_versions (document_id, org_id, version, size_bytes, sha256, created_by)"
        f" SELECT {DOC}, {ORG}, 1, 1000, md5(f::text) || md5(o::text), {OWNER} FROM {files}",
        "INSERT INTO c2c.knowledge_document_parts (document_id, org_id, position, label, content)"
        f" SELECT {DOC}, {ORG}, p, 'Page ' || (p + 1), {words} FROM {pieces}",
        "INSERT INTO c2c.knowledge_chunks (document_id, org_id, position, label, content, embedding, embedding_model)"
        f" SELECT {DOC}, {ORG}, p, 'Page ' || (p + 1), {words} || ' file ' || f || ' piece ' || p,"
        f" k.v::text::{column}, '{model}' FROM {pieces} JOIN kpieces k ON k.document_id = {DOC} AND k.position = p",
    ]


def _person(o: int, n: int) -> TestUser:
    who = TestUser("kload")
    who.id = uuid.UUID(hashlib.md5(f"kuser-{o}-{n}".encode()).hexdigest())  # noqa: S324 - made-up ids
    who.email = f"k-{o}-{n}@example.com"
    who.token = make_token(who.id, who.email)
    return who


async def _value(value: Any) -> Any:
    return value


class _NoRows:
    def all(self) -> list[Any]:
        return []


def _closest(stored: str, cast: str) -> str:
    """The closest pieces this person may see, worked out directly without any access rules."""
    return (
        "SELECT c.id FROM c2c.knowledge_chunks c JOIN c2c.knowledge_documents d ON d.id = c.document_id"
        " JOIN kpieces k ON k.document_id = c.document_id AND k.position = c.position"
        " WHERE c.org_id = $1 AND (NOT d.restricted OR $2) AND c.embedding_model = $3"
        f" AND {stored} OPERATOR(extensions.<=>) $4::text::{cast} <= $5"
        f" ORDER BY {stored} OPERATOR(extensions.<=>) $4::text::{cast}, c.id LIMIT $6"
    )


async def test_file_search_speed_and_exact_ranking(client, admin_conn, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from c2c_api.core.db import get_sessionmaker, set_org_context, set_user_context
    from c2c_api.modules.knowledge import index
    from c2c_api.modules.knowledge.embed import get_embedder

    model = get_embedder().model
    column = await admin_conn.fetchval(
        "SELECT format_type(atttypid, atttypmod) FROM pg_attribute"
        " WHERE attrelid = 'c2c.knowledge_chunks'::regclass AND attname = 'embedding'"
    )
    column = column if column.startswith("extensions.") else f"extensions.{column}"
    started = time.perf_counter()
    await admin_conn.execute("SET session_replication_role = replica")
    for sql in seed_sql(model, column):
        await admin_conn.execute(sql)
    await admin_conn.execute("SET session_replication_role = origin")
    await admin_conn.execute("ANALYZE")
    org = uuid.UUID(await admin_conn.fetchval("SELECT md5('korg-0')"))
    pieces = await admin_conn.fetchval("SELECT count(*) FROM c2c.knowledge_chunks WHERE org_id = $1", org)
    assert pieces == FILES * PIECES
    print(f"\n{pieces} pieces stored as {column}; made-up files ready in {time.perf_counter() - started:.0f} s")
    # The table with its side storage (TOAST), without indexes; and the same rows at full precision.
    await admin_conn.execute(
        "CREATE TEMP TABLE kfull AS SELECT c.id, c.document_id, c.org_id, c.position, c.label, c.content, c.words,"
        " k.v AS embedding, c.embedding_model FROM c2c.knowledge_chunks c"
        " JOIN kpieces k ON k.document_id = c.document_id AND k.position = c.position"
    )
    total = await admin_conn.fetchval("SELECT count(*) FROM c2c.knowledge_chunks")
    sizes = [
        f"{name} {await admin_conn.fetchval('SELECT pg_table_size($1::regclass) / 1048576.0', table):.1f} MB"
        for name, table in ((column, "c2c.knowledge_chunks"), ("extensions.vector(1024)", "kfull"))
    ]
    print(f"size with side storage, without indexes, {total} pieces in all: {', '.join(sizes)}")

    rng = random.Random(7)
    centres = [r["v"] for r in await admin_conn.fetch("SELECT v FROM kcentres ORDER BY k")]

    def mix(*ks: int) -> list[float]:
        """A question about these topics together; with three or four, many pieces lie near 0.55."""
        return [sum(centres[k][i] for k in ks) / len(ks) + (rng.random() - 0.5) * 0.2 for i in range(1024)]

    questions = {"one topic": mix(0), "two topics": mix(0, 1), "three topics": mix(0, 1, 2)}
    questions |= {"four topics": mix(0, 1, 2, 3), "three others": mix(4, 5, 6), "four others": mix(5, 6, 7, 8)}
    question = questions["one topic"]
    monkeypatch.setattr(index, "question_vector", lambda q: _value(question))
    monkeypatch.setattr(index, "fill_later", lambda *a: _value(None))
    owner, employee = _person(0, 1), _person(0, 2)
    results: list[tuple[str, float, float]] = []
    restricted = {
        r["id"]
        for r in await admin_conn.fetch(
            "SELECT c.id FROM c2c.knowledge_chunks c JOIN c2c.knowledge_documents d ON d.id = c.document_id"
            " WHERE d.restricted AND c.org_id = $1",
            org,
        )
    }

    async def timed(label: str, call: Callable[[], Awaitable[Any]]) -> Any:
        took, out = [], None
        for _ in range(ROUNDS + 1):
            t = time.perf_counter()
            out = await call()
            took.append((time.perf_counter() - t) * 1000)
            if sum(took) > 8000 and len(took) > 2:
                break  # slow enough to know
        took = took[1:]  # the first also opens connections and plans the query
        results.append((label, statistics.median(took), max(took)))
        return out

    async def tool(who: TestUser, manager: bool, words: str, vector: list[float] | None, limit: int = 5) -> Any:
        async with get_sessionmaker()() as s:
            await set_user_context(s, who.id)
            await set_org_context(s, org)
            return await index.search(s, org, words, manager=manager, limit=limit, vector=vector, embed=False)

    async def plan(who: TestUser, manager: bool) -> str:
        """The database's own account of the search query, as this person."""
        async with get_sessionmaker()() as s:
            await set_user_context(s, who.id)
            await set_org_context(s, org)
            run = s.execute
            plans: list[str] = []

            async def explain(statement: Any, params: Any = None, **kw: Any) -> Any:
                statement = text("EXPLAIN (ANALYZE, BUFFERS, COSTS OFF) " + str(statement))
                plans.append("\n".join(r[0] for r in await run(statement, params, **kw)))
                return _NoRows()

            s.execute = explain  # type: ignore[method-assign]
            await index.search(s, org, "lease contract", manager=manager, vector=question, embed=False)
            return plans[0]

    wordings = ("faster", "earlier") if os.environ.get("C2C_LOAD_EARLIER") else ("faster",)
    for wording in wordings:
        if wording == "earlier":
            from tests.test_knowledge_access_db import EARLIER

            await admin_conn.execute(EARLIER)  # this database is thrown away after the check
        for name, who in (("owner", owner), ("employee", employee)):
            for q in ("lease contract", "zzz nothing matches"):

                async def page(who: TestUser = who, q: str = q) -> Any:
                    r = await client.get(f"/v1/orgs/{org}/knowledge/search", params={"q": q}, headers=who.headers)
                    assert r.status_code == 200, r.text
                    return r.json()

                await timed(f"{wording}: GET search ?q={q} ({name})", page)
        for name, who, manager in (("owner", owner, True), ("employee", employee, False)):
            await timed(
                f"{wording}: knowledge.search tool, meaning + words ({name})",
                lambda w=who, m=manager: tool(w, m, "lease contract", question),
            )
            await timed(
                f"{wording}: knowledge.search tool, words only ({name})",
                lambda w=who, m=manager: tool(w, m, "lease contract", None),
            )
            # Exact for what is stored: a question with no words ranks by meaning only.
            for qname, q in questions.items():
                ranked = [h.chunk_id for h in await tool(who, manager, "?", q, limit=index.CANDIDATES)]
                args = (org, manager, model, index.as_vector(q), index.MAX_DISTANCE, index.CANDIDATES)
                nearest = [r["id"] for r in await admin_conn.fetch(_closest("c.embedding", column), *args)]
                assert ranked == nearest, (wording, name, qname)
                if not manager:
                    assert not set(ranked) & restricted
        print(f"\n--- {wording} wording: the search query as the employee ---\n{await plan(employee, False)}")

    print(f"{'usual ms':>9} {'worst ms':>9}  call ({pieces} pieces, {column})")
    for label, usual, worst in results:
        print(f"{usual:9.0f} {worst:9.0f}  {label}")

    if "halfvec" in column:  # what half precision changes, against the same numbers at full precision
        print("\nhalf against full precision (the employee's pieces; top 40 by meaning):")
        for qname, q in questions.items():
            args = (org, False, model, index.as_vector(q), index.MAX_DISTANCE, index.CANDIDATES)
            by_half = [r["id"] for r in await admin_conn.fetch(_closest("c.embedding", column), *args)]
            by_full = [r["id"] for r in await admin_conn.fetch(_closest("k.v", "extensions.vector"), *args)]
            moved = await admin_conn.fetchrow(
                "SELECT max(abs(h - f)) AS most, count(*) FILTER (WHERE (h <= $3) <> (f <= $3)) AS crossed,"
                " count(*) FILTER (WHERE f BETWEEN $3 - 0.02 AND $3 + 0.02) AS near,"
                " count(*) FILTER (WHERE f <= $3) AS within"
                " FROM (SELECT c.embedding OPERATOR(extensions.<=>) $2::text::extensions.halfvec AS h,"
                " k.v OPERATOR(extensions.<=>) $2::text::extensions.vector AS f"
                " FROM c2c.knowledge_chunks c JOIN c2c.knowledge_documents d ON d.id = c.document_id"
                " JOIN kpieces k ON k.document_id = c.document_id AND k.position = c.position"
                " WHERE c.org_id = $1 AND NOT d.restricted) x",
                org,
                index.as_vector(q),
                index.MAX_DISTANCE,
            )
            places = sum(1 for a, b in zip(by_half, by_full, strict=False) if a != b)
            print(
                f"  {qname:13} same 40: {set(by_half) == set(by_full)}, {places} places differ in order;"
                f" largest distance change {moved['most']:.6f}; within 0.55: {moved['within']},"
                f" within 0.02 of it: {moved['near']}, changed sides: {moved['crossed']}"
            )

    limit = LIMIT_MS.get(pieces)
    if limit is not None and os.environ.get("TEST_DATABASE_URL"):
        slow = [f"{label}: {u:.0f} ms" for label, u, _ in results if label.startswith("faster") and u > limit]
        assert slow == [], f"over {limit} ms"
