# ruff: noqa: S608, E501, S311 - SQL from fixed text in this file only; made-up numbers
"""Speed check of file search with a lot of made-up data (E7-3, E7-4). Not part of the normal tests.

    C2C_LOAD=1 uv run pytest tests/load/test_knowledge_speed.py -s

One company with 500 files (one in ten for managers only) and 50,000 search pieces, all with
made-up meaning numbers, plus ten ordinary companies. Asks the search page and the AI's search
(the same query as the knowledge.search tool) as the owner, who may see every file, and as a
standard employee, who may not see the managers-only ones. Prints the usual and the worst time of
each, and checks that the meaning ranking is still exact without an index: the same pieces, in the
same order, as working it out directly over the pieces that person may see.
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

FILES = 500
PIECES = 100  # a file
OTHERS = 10  # ordinary companies, 20 files of 50 pieces each
ROUNDS = 7
# Measured 2026-12-26 on the laptop: 3 to 4.5 s with the faster wording (12 to 20 s with the earlier
# one). Nearly all of it is reading the 45,000 sets of meaning numbers for the exact ranking; the
# limit guards against the earlier wording coming back until that is decided.
LIMIT_MS = 7000
WORDS = "invoice lease salary contract holiday budget supplier pension travel insurance".split()

ORG = "md5('korg-' || o)::uuid"
DOC = "md5('kdoc-' || o || '-' || f)::uuid"
OWNER = "md5('kuser-' || o || '-1')::uuid"


def seed_sql(model: str) -> list[str]:
    """Statements that add company 0 (large) and the ordinary ones. Run without triggers."""
    files = f"generate_series(0, {OTHERS}) AS o CROSS JOIN LATERAL generate_series(1, CASE WHEN o = 0 THEN {FILES} ELSE 20 END) AS f"
    pieces = f"{files} CROSS JOIN LATERAL generate_series(0, CASE WHEN o = 0 THEN {PIECES} ELSE 50 END - 1) AS p"
    vocabulary = "ARRAY['" + "','".join(WORDS) + "']"
    words = f"array_to_string(ARRAY(SELECT ({vocabulary})[1 + (p * 7 + f * 3 + k * k) % 10] FROM generate_series(1, 30) k), ' ')"
    # Ten made-up topics, 300 slightly different numbers for each; every piece gets one of them, so it
    # is near its topic (closeness about 0.15) and far from the others.
    numbers = "(SELECT v FROM kvariants WHERE n = (p * 31 + f * 7 + o) % 3000)"
    return [
        "CREATE TEMP TABLE kcentres AS SELECT k, ARRAY(SELECT random() - 0.5 FROM generate_series(1, 1024 + 0 * k)) AS v"
        " FROM generate_series(0, 9) k",
        "CREATE TEMP TABLE kvariants AS SELECT k * 300 + j AS n, ARRAY(SELECT c.v[i] + (random() - 0.5) * 0.6"
        " FROM generate_series(1, 1024) i ORDER BY i)::extensions.vector AS v FROM kcentres c, generate_series(0, 299) j",
        "CREATE UNIQUE INDEX ON kvariants (n)",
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
        f" SELECT {DOC}, {ORG}, p, 'Page ' || (p + 1), {words} || ' file ' || f || ' piece ' || p, {numbers},"
        f" '{model}' FROM {pieces}",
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


async def test_file_search_speed_and_exact_ranking(client, admin_conn, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from c2c_api.core.db import get_sessionmaker, set_org_context, set_user_context
    from c2c_api.modules.knowledge import index
    from c2c_api.modules.knowledge.embed import get_embedder

    model = get_embedder().model
    started = time.perf_counter()
    await admin_conn.execute("SET session_replication_role = replica")
    for sql in seed_sql(model):
        await admin_conn.execute(sql)
    await admin_conn.execute("SET session_replication_role = origin")
    await admin_conn.execute("ANALYZE")
    org = uuid.UUID(await admin_conn.fetchval("SELECT md5('korg-0')"))
    assert (
        await admin_conn.fetchval("SELECT count(*) FROM c2c.knowledge_chunks WHERE org_id = $1", org) == FILES * PIECES
    )
    print(f"\nmade-up files ready in {time.perf_counter() - started:.0f} s")

    rng = random.Random(7)
    centre = await admin_conn.fetchval("SELECT v FROM kcentres WHERE k = 0")
    question = [x + (rng.random() - 0.5) * 0.2 for x in centre]  # a question about topic 0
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

            async def explain(statement: Any, params: Any = None, **kw: Any) -> Any:
                statement = text("EXPLAIN (ANALYZE, BUFFERS, COSTS OFF) " + str(statement))
                lines = [r[0] for r in await run(statement, params, **kw)]
                plans.append("\n".join(lines))
                return _NoRows()

            s.execute = explain  # type: ignore[method-assign]
            plans: list[str] = []
            await index.search(s, org, "lease contract", manager=manager, vector=question, embed=False)
            return plans[0]

    for wording in ("faster", "earlier"):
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
            # Exact ranking: a question with no words ranks by meaning only. It must give the
            # closest pieces this person may see, worked out directly without any access rules.
            ranked = await tool(who, manager, "?", question, limit=index.CANDIDATES)
            nearest = await admin_conn.fetch(
                "SELECT c.id FROM c2c.knowledge_chunks c JOIN c2c.knowledge_documents d ON d.id = c.document_id"
                " WHERE c.org_id = $1 AND (NOT d.restricted OR $2) AND c.embedding_model = $3"
                " AND c.embedding OPERATOR(extensions.<=>) $4::extensions.vector <= $5"
                " ORDER BY c.embedding OPERATOR(extensions.<=>) $4::extensions.vector, c.id LIMIT $6",
                org,
                manager,
                model,
                index.as_vector(question),
                index.MAX_DISTANCE,
                index.CANDIDATES,
            )
            assert [h.chunk_id for h in ranked] == [r["id"] for r in nearest], (wording, name)
            assert len(ranked) == index.CANDIDATES  # the check compares a full list
            if not manager:
                assert not {h.chunk_id for h in ranked} & restricted
        print(f"\n--- {wording} wording: the search query as the employee ---\n{await plan(employee, False)}")

    print(f"{'usual ms':>9} {'worst ms':>9}  call")
    for label, usual, worst in results:
        print(f"{usual:9.0f} {worst:9.0f}  {label}")
    slow = [
        f"{label}: {usual:.0f} ms" for label, usual, _ in results if label.startswith("faster") and usual > LIMIT_MS
    ]
    assert slow == [], f"over {LIMIT_MS} ms"
