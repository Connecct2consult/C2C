"""Write the API's OpenAPI description to a file, without starting a server.

    uv run python scripts/export_openapi.py ../web/openapi.json

The web app generates its TypeScript types from that file (`pnpm api:types` at the repo root), so
the website and the API cannot silently drift apart. CI fails if either file is out of date.
Contains API shapes only: no data, no secrets.
"""

import json
import sys
from pathlib import Path

from c2c_api.main import create_app


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: export_openapi.py OUTPUT.json")
    spec = create_app().openapi()
    Path(sys.argv[1]).write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
