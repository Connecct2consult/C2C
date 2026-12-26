#!/usr/bin/env python3
"""Back up the files companies add (Supabase Storage), next to the database copy (backlog E7-1).

  files.py fetch    download files the backup does not have yet, check them, encrypt them
  files.py check    open every file with the private key and compare it with the database's checksum
  files.py upload   the same check, then put every file into a (new) Supabase project

Settings (environment):
  IN_DIR          folder with files.tsv from dump.sh; the encrypted files are in IN_DIR/files
  STORAGE_KEY     Supabase secret key (fetch, upload)
  STORAGE_URL     https://<project-ref>.supabase.co; fetch works it out from SOURCE_URL if unset
  KEEP_DIR        fetch: encrypted files kept from the last run, so only new files are downloaded
                  (the free plan allows about 5 GB of downloads a month)
  PUBLIC_KEY_FILE fetch: the founder's backup public key

Files never change once stored (a new version is a new file), so a kept copy stays right. Each is
encrypted on its own because the nightly job has no key to open yesterday's backup.
Prints only totals: the workflow log of a public repository is public. Standard library only.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

BUCKET = "company-files"
UUID = "[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def listed(folder: Path) -> dict[str, str]:
    """storage path -> checksum, for every file the database lists."""
    listing = folder / "files.tsv"
    if not listing.exists():  # a backup from before migration 0030
        return {}
    files = dict(line.split("\t") for line in listing.read_text(encoding="utf-8").splitlines())
    for path in files:
        if not re.fullmatch(f"{UUID}/{UUID}(?:/v[1-9][0-9]*)?", path):
            sys.exit("files.tsv has a path that is not <company id>/<file id> or <company id>/<file id>/v<n>")
    return files


def storage_url() -> str:
    if url := os.environ.get("STORAGE_URL"):
        return url.rstrip("/")
    user = urlsplit(os.environ.get("SOURCE_URL", "")).username or ""
    match = re.fullmatch(r"postgres\.([a-z0-9]+)", user)
    if not match:
        sys.exit("Set STORAGE_URL: the project could not be worked out from SOURCE_URL")
    return f"https://{match[1]}.supabase.co"


def key_problem(key: str) -> str:
    """What is wrong with the key, in words; never any part of the key itself. Empty = looks right."""
    if key.startswith("eyJ") or re.fullmatch(r"sb_secret_[A-Za-z0-9_-]{20,}", key):
        return ""
    if key.startswith("postgres"):
        return "it holds the database address, not the storage key"
    if key.startswith("sb_publishable_"):
        return "it holds the publishable key; the secret key is needed"
    if key.strip() != key:
        return "it has a space or line break before or after the key"
    if key.startswith("sb_secret_"):
        return "it is cut off or partly hidden; use the copy button in Supabase, not the text on the screen"
    return "it does not start with sb_secret_"


def call(method: str, path: str, data: bytes | None = None, headers: dict[str, str] | None = None) -> bytes:
    key = os.environ["STORAGE_KEY"]
    request = urllib.request.Request(  # noqa: S310 (our own project's address)
        f"{storage_url()}/storage/v1{path}",
        data=data,
        method=method,
        headers={"apikey": key, "Authorization": f"Bearer {key}", **(headers or {})},
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code < 500 or attempt == 2:
                raise
        except OSError:
            if attempt == 2:
                raise
        time.sleep(2**attempt)
    raise AssertionError("unreachable")


def gpg(args: list[str], data: bytes) -> bytes:
    done = subprocess.run(["gpg", "--batch", "--yes", "--quiet", *args], input=data, capture_output=True)  # noqa: S603, S607
    if done.returncode != 0:
        raise OSError("gpg failed: " + done.stderr.decode(errors="replace").strip()[:300])
    return done.stdout


def fetch(folder: Path) -> int:
    files = listed(folder)
    bad_key = False  # files kept from earlier nights still go into this backup
    if files and (problem := key_problem(os.environ["STORAGE_KEY"])):
        print(f"::error::New company files cannot be copied. BACKUP_STORAGE_KEY is wrong: {problem}.")
        bad_key = True
    keep = Path(os.environ["KEEP_DIR"])
    keep.mkdir(parents=True, exist_ok=True)
    public_key = Path(os.environ["PUBLIC_KEY_FILE"]).read_bytes()
    recipient = ["--trust-model", "always", "--recipient-file", os.environ["PUBLIC_KEY_FILE"], "--encrypt"]
    index_file = keep / "index.json"
    known: dict[str, str] = {}
    if index_file.exists():
        index = json.loads(index_file.read_text(encoding="utf-8"))
        if index["key"] == sha(public_key):  # a changed backup key means encrypting everything again
            known = index["files"]

    def kept_name(path: str) -> Path:
        return keep / (path.replace("/", "_") + ".gpg")

    good: dict[str, str] = {}
    new = failed = new_bytes = 0
    for path, checksum in files.items():
        target = kept_name(path)
        if path in known and target.exists() and sha(target.read_bytes()) == known[path]:
            good[path] = known[path]
            continue
        if bad_key:
            failed += 1
            continue
        try:
            data = call("GET", f"/object/authenticated/{BUCKET}/{path}")
            if sha(data) != checksum:
                raise OSError("the contents do not match the database's checksum")
            sealed = gpg(recipient, data)
        except OSError as exc:  # includes every HTTP error
            failed += 1
            print(f"A file could not be copied: {exc}", file=sys.stderr)  # never the file's path
            if isinstance(exc, urllib.error.HTTPError) and b"Invalid Compact JWS" in exc.read():
                print(
                    "::error::Supabase does not know the key in BACKUP_STORAGE_KEY. Copy it again, or make a new one."
                )
                bad_key = True
            continue
        target.write_bytes(sealed)
        good[path] = sha(sealed)
        new += 1
        new_bytes += len(data)
    # Files deleted by their company leave the backup too (older backups go after 30 days).
    wanted = {kept_name(path).name for path in good}
    for old in keep.glob("*.gpg"):
        if old.name not in wanted:
            old.unlink()
    index_file.write_text(json.dumps({"key": sha(public_key), "files": good}), encoding="utf-8")
    shutil.rmtree(folder / "files", ignore_errors=True)
    shutil.copytree(keep, folder / "files", ignore=shutil.ignore_patterns("index.json"))
    print(f"Company files: {len(good)} of {len(files)} in the backup, {new} new ({new_bytes} bytes), {failed} failed")
    return 1 if failed else 0


def restore(folder: Path, upload: bool) -> int:
    files = listed(folder)
    failed = 0
    if upload and files:
        try:
            body = json.dumps({"id": BUCKET, "name": BUCKET, "public": False}).encode()
            call("POST", "/bucket", body, {"Content-Type": "application/json"})
        except urllib.error.HTTPError as exc:
            if b"already exists" not in exc.read().lower():
                raise
    for path, checksum in files.items():
        try:
            data = gpg(["--decrypt"], (folder / "files" / (path.replace("/", "_") + ".gpg")).read_bytes())
            if sha(data) != checksum:
                raise OSError("the contents do not match the database's checksum")
            if upload:
                headers = {"Content-Type": "application/octet-stream", "x-upsert": "true"}
                call("POST", f"/object/{BUCKET}/{path}", data, headers)
        except OSError as exc:
            failed += 1
            print(f"FAILED {path}: {exc}", file=sys.stderr)
    done = "checked and uploaded" if upload else "opened and checked"
    print(f"Company files: {len(files) - failed} of {len(files)} {done}")
    return 1 if failed else 0


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) == 2 else ""
    source = Path(os.environ["IN_DIR"])
    if command == "fetch":
        sys.exit(fetch(source))
    if command in ("check", "upload"):
        sys.exit(restore(source, upload=command == "upload"))
    sys.exit(__doc__)
