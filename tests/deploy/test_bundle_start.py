"""DESIGN 5.12 step 3, test 3: the app starts from a copy of only the shipped files, through the
host's root entrypoint, and finds its page, records and locale there (the paths the code resolves
from its own location must hold in the bundle's layout). It also builds the Postgres parts the
first request builds, over a fake connection (their constructors run no query), so the data files
they read when built (topic rules, term pairs) must be found in the bundle too. No database and no
database variable."""
import csv
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from shipped import ROOT, generated_files, shipped_files

SHA = "0123456789abcdef0123456789abcdef01234567"

START = r"""
import json, pathlib, sys
root = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
import app
import jurisengine
from fastapi.testclient import TestClient
client = TestClient(app.app)
page, records, version = client.get("/"), client.get("/api/records"), client.get("/api/version")
prepared = client.get("/api/prepared")  # DESIGN 5.27: the demo's list ships in the bundle
from jurisengine.web import deployed
ports, _ = deployed.postgres_parts(object())
print(json.dumps({"package": str(pathlib.Path(jurisengine.__file__).resolve()),
                  "page": [page.status_code, page.text[:200]],
                  "records": [records.status_code, records.json()],
                  "version": [version.status_code, version.json()],
                  "prepared": [prepared.status_code, [p["id"] for p in prepared.json()]],
                  "term_pairs": [p.id for p in ports.term_pairs()]}))
"""


def _copy_shipped(target: Path) -> None:
    for rel in shipped_files():
        source = ROOT / rel
        if source.is_file():
            (target / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target / rel)
    for rel in generated_files():
        (target / rel).parent.mkdir(parents=True, exist_ok=True)
        (target / rel).write_text(SHA + "\n", encoding="ascii")


def test_the_app_starts_from_only_the_shipped_files(tmp_path):
    bundle = tmp_path / "bundle"
    _copy_shipped(bundle)
    env = {k: v for k, v in os.environ.items() if k != "JRAG_DATABASE_URL"}
    env["VERCEL_REGION"] = "yul1"
    out = subprocess.run([sys.executable, "-I", "-c", START, str(bundle)], cwd=bundle, env=env,
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout)
    assert Path(got["package"]).is_relative_to(bundle.resolve()), got["package"]
    assert got["page"][0] == 200 and "<html" in got["page"][1].lower()
    expected = [r["id"] for r in json.loads((bundle / "data" / "demo" / "employees.json").read_text(encoding="utf-8-sig"))]
    assert got["records"][0] == 200 and [r["id"] for r in got["records"][1]] == expected
    assert got["version"] == [200, {"commit": SHA, "region": "yul1"}]
    shipped = [p["id"] for p in json.loads((bundle / "data" / "demo" / "prepared.json").read_text(encoding="utf-8"))]
    assert got["prepared"][0] == 200 and got["prepared"][1] == shipped != []
    with (bundle / "data" / "terms" / "term_pair.csv").open(encoding="utf-8", newline="") as handle:
        assert got["term_pairs"] == [row["id"] for row in csv.DictReader(handle)] != []
