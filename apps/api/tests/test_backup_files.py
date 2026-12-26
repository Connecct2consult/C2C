"""The backup of company files (scripts/backup/files.py) against a stand-in storage server, with real gpg."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).parents[3] / "scripts" / "backup" / "files.py"
PREFIX = "/storage/v1/object/"
KEY = "sb_secret_" + "x" * 30
pytestmark = pytest.mark.skipif(shutil.which("gpg") is None, reason="gpg is not installed")


class Storage(BaseHTTPRequestHandler):
    stored: dict[str, bytes] = {}
    downloads = 0

    def reply(self, status: int, body: bytes = b"{}") -> None:
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        data = Storage.stored.get(self.path.removeprefix(PREFIX + "authenticated/company-files/"))
        if self.headers["apikey"] != KEY or data is None:
            return self.reply(404)
        Storage.downloads += 1
        self.reply(200, data)

    def do_POST(self) -> None:
        data = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/storage/v1/bucket":
            assert json.loads(data)["public"] is False
            return self.reply(409, b'{"message":"The resource already exists"}')
        Storage.stored[self.path.removeprefix(PREFIX + "company-files/")] = data
        self.reply(200)

    def log_message(self, format: str, *args: Any) -> None:
        pass


@pytest.fixture
def server() -> Iterator[str]:
    Storage.stored, Storage.downloads = {}, 0
    httpd = HTTPServer(("127.0.0.1", 0), Storage)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


@pytest.fixture
def keys() -> Iterator[Path]:
    # A short path: gpg's socket refuses long ones.
    with tempfile.TemporaryDirectory(prefix="g", ignore_cleanup_errors=True) as home:
        yield Path(home)


def gnupg_home(home: Path) -> str:
    if sys.platform != "win32":
        return str(home)
    drive = home.as_posix()  # Git for Windows' gpg wants /c/... here
    return f"/{drive[0].lower()}{drive[2:]}"


def new_key(home: Path, name: str) -> Path:
    env = {**os.environ, "GNUPGHOME": gnupg_home(home)}
    gpg = ["gpg", "--batch", "--quiet", "--passphrase", "", "--pinentry-mode", "loopback"]
    subprocess.run([*gpg, "--quick-gen-key", name, "default", "default", "never"], env=env, check=True)  # noqa: S603
    export = ["gpg", "--armor", "--export", name]
    out = subprocess.run(export, env=env, check=True, capture_output=True).stdout  # noqa: S603
    (home / f"{name}.asc").write_bytes(out)
    return home / f"{name}.asc"


def test_files_are_copied_once_checked_and_restored(server: str, keys: Path, tmp_path: Path) -> None:
    public = new_key(keys, "first")
    folder, keep = tmp_path / "out", tmp_path / "keep"
    folder.mkdir()
    org = uuid.uuid4()
    contents = {f"{org}/{uuid.uuid4()}": text for text in (b"leave policy", b"\x00\xff" * 50_000)}
    contents[f"{org}/{uuid.uuid4()}/v2"] = b"costs"  # a file replaced once (migration 0038)
    Storage.stored = dict(contents)

    def listing(files: dict[str, bytes]) -> None:
        lines = [f"{path}\t{hashlib.sha256(data).hexdigest()}\n" for path, data in files.items()]
        (folder / "files.tsv").write_text("".join(lines), encoding="utf-8")

    def run(command: str, key: Path = public, storage_key: str = KEY) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            "GNUPGHOME": gnupg_home(keys),
            "IN_DIR": str(folder),
            "KEEP_DIR": str(keep),
            "PUBLIC_KEY_FILE": key.as_posix(),
            "STORAGE_URL": server,
            "STORAGE_KEY": storage_key,
        }
        script = [sys.executable, str(SCRIPT), command]
        return subprocess.run(script, env=env, capture_output=True, text=True)  # noqa: S603

    listing(contents)
    first = run("fetch")
    assert first.returncode == 0, first.stderr
    assert "3 of 3 in the backup, 3 new" in first.stdout
    assert not any(b"leave policy" in f.read_bytes() for f in folder.rglob("*.gpg"))
    assert str(org) not in first.stdout + first.stderr  # the workflow's log is public

    # The next night nothing is downloaded again, and a damaged kept copy is replaced.
    assert "3 of 3 in the backup, 0 new" in run("fetch").stdout
    assert Storage.downloads == 3
    next(keep.glob("*.gpg")).write_bytes(b"damaged")
    assert "3 of 3 in the backup, 1 new" in run("fetch").stdout
    assert "3 of 3 opened and checked" in run("check").stdout

    # A file its company deleted leaves the backup.
    gone = next(iter(contents))
    del contents[gone], Storage.stored[gone]
    listing(contents)
    assert "2 of 2 in the backup, 0 new" in run("fetch").stdout
    assert len(list((folder / "files").iterdir())) == 2

    # A new backup key: everything is copied again, for that key.
    second = new_key(keys, "second")
    assert "2 of 2 in the backup, 2 new" in run("fetch", second).stdout

    # Rebuilding a lost project.
    Storage.stored = {}
    uploaded = run("upload")
    assert uploaded.returncode == 0, uploaded.stderr
    assert Storage.stored == contents

    # A missing or changed file is reported and fails, and the good one is still kept.
    broken = next(iter(contents))
    Storage.stored[broken] = b"changed"
    shutil.rmtree(keep)
    bad = run("fetch")
    assert bad.returncode == 1
    assert "1 of 2 in the backup" in bad.stdout and "1 failed" in bad.stdout
    assert run("check").returncode == 1

    # A wrong key is explained without showing any of it.
    for wrong, reason in {
        "postgresql://user:pass@host/db": "database address",
        "sb_publishable_abc": "publishable key",
        "sb_secret_abcde\u00b7\u00b7\u00b7\u00b7": "partly hidden",
        KEY + " ": "a space or line break",
        "hello": "does not start with",
    }.items():
        refused = run("fetch", storage_key=wrong)
        assert refused.returncode == 1
        assert "1 of 2 in the backup" in refused.stdout  # the file kept from before is still there
        assert reason in refused.stdout
        assert wrong not in refused.stdout + refused.stderr
