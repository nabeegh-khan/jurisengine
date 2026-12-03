"""After the deploy: the public URL must report the commit just deployed and the function region,
so a later check (and the step 4 smoke run) can never pass on the previous deployment answering
(DESIGN 5.12 "Deploy", "Smoke run", "Rollback"). Reads `GET <url>/api/version`, retrying while the
new deployment takes over the URL. Standard library only.

    python scripts/deploy/check_version.py https://<public-url> <commit> yul1
"""
import argparse
import http.client
import json
import sys
import time
import urllib.request
from collections.abc import Callable

PROMOTE_HINT = ("If production was rolled back with the host's Instant Rollback, the host does not "
                "assign new production deployments to the public URL until one is promoted: run "
                "`vercel promote <deployment-url>` for this deployment, then re-run this workflow "
                "(DESIGN 5.12 Rollback).")


def parse_version(body: bytes) -> dict:
    """The JSON object of a version answer; ValueError for anything else (an HTML page, a list)."""
    info = json.loads(body.decode("utf-8"))
    if not isinstance(info, dict):
        raise ValueError(f"the version answer is a JSON {type(info).__name__}, not an object")
    return info


def fetch_json(url: str, timeout: float) -> dict:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # https only, see main
        return parse_version(response.read())


def problems(info: dict, commit: str, region: str) -> list[str]:
    found = []
    if info.get("commit") != commit:
        found.append(f"the public URL serves commit {info.get('commit')!r}, not {commit}")
    if info.get("region") != region:
        found.append(f"the function ran in region {info.get('region')!r}, not {region}")
    return found


def run(url: str, commit: str, region: str, tries: int, wait: float,
        fetch: Callable[[str, float], dict] = fetch_json,
        sleep: Callable[[float], None] = time.sleep) -> tuple[bool, list[str]]:
    endpoint = url.rstrip("/") + "/api/version"
    last: list[str] = []
    for attempt in range(1, tries + 1):
        try:
            last = problems(fetch(endpoint, 10.0), commit, region)
        # URLError is an OSError; bad JSON, bad UTF-8 or a non-object a ValueError;
        # IncompleteRead and other protocol errors an HTTPException.
        except (OSError, ValueError, http.client.HTTPException) as error:
            last = [f"no version answer from the public URL ({type(error).__name__})"]
        if not last:
            return True, [f"the public URL serves {commit} from {region}"]
        if attempt < tries:
            sleep(wait)
    return False, last + [PROMOTE_HINT]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("url", help="the public URL (repository variable DEPLOY_URL)")
    parser.add_argument("commit", help="the full commit hash just deployed")
    parser.add_argument("region", help="the function region the page must report")
    parser.add_argument("--tries", type=int, default=12)
    parser.add_argument("--wait", type=float, default=10.0, help="seconds between tries")
    args = parser.parse_args(argv)
    if not args.url.startswith("https://"):
        print("the public URL must start with https://", file=sys.stderr)
        return 2
    ok, messages = run(args.url, args.commit, args.region, args.tries, args.wait)
    for line in messages:
        print(line)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
