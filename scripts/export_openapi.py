"""Export FastAPI OpenAPI schema into packages/contracts/openapi.json."""

import json
from pathlib import Path

from skyguard_api.main import app


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    out_path = repo_root / "packages" / "contracts" / "openapi.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    schema = app.openapi()
    out_path.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
    print(f"Exported OpenAPI schema to {out_path}")


if __name__ == "__main__":
    main()
