"""Prepare the browser demo: pack the package and save the ready-made example.

Writes demo/py/vanplanner.zip (the same code the tests run, for Pyodide) and
demo/example.json (the planner's answers for examples/morning.json, shown before
Python has loaded). Needs only the standard library.
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from vanplanner import web  # noqa: E402


def pack(target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for source in sorted((ROOT / "src" / "vanplanner").glob("*.py")):
            # A fixed date, so that the same code gives the same file.
            entry = zipfile.ZipInfo(f"vanplanner/{source.name}", (2027, 1, 1, 0, 0, 0))
            archive.writestr(entry, source.read_bytes(), zipfile.ZIP_DEFLATED)


def example() -> dict[str, object]:
    problem = json.loads((ROOT / "examples" / "morning.json").read_text())
    planned = json.loads(web.plan(json.dumps(problem)))
    reasons = {
        rider: json.loads(
            web.why(json.dumps(planned["problem"]), json.dumps(planned["plan"]), rider)
        )
        for rider in planned["plan"]["unserved"]
    }
    town = json.loads(web.town(planned["problem"]["town"]["seed"]))
    del planned["seconds"]
    return {"town": town, **planned, "reasons": reasons}


def main() -> None:
    pack(ROOT / "demo" / "py" / "vanplanner.zip")
    out = ROOT / "demo" / "example.json"
    out.write_text(json.dumps(example(), separators=(",", ":")) + "\n")
    print(f"demo built: {out.stat().st_size // 1024} KB example")


if __name__ == "__main__":
    main()
