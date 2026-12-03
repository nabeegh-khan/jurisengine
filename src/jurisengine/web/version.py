"""What the deployed page reports about itself (DESIGN 5.12 step 3): the commit the deploy workflow
wrote into the bundle, and the region the function runs in. Nothing else from the environment is
read, and a value that is not of the expected form is reported as `unknown`, never echoed."""
import os
import re
from collections.abc import Mapping
from pathlib import Path

COMMIT_FILE = Path(__file__).with_name("deployed_commit.txt")  # written by deploy.yml; git-ignored
UNKNOWN = "unknown"
_COMMIT = re.compile(r"[0-9a-f]{40}")
_REGION = re.compile(r"[a-z]{3}[0-9]")  # the host's region codes, e.g. yul1


def deployed_commit(path: Path = COMMIT_FILE) -> str:
    try:
        text = path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        return UNKNOWN
    return text if _COMMIT.fullmatch(text) else UNKNOWN


def function_region(environ: Mapping[str, str] = os.environ) -> str:
    """The host's VERCEL_REGION runtime variable: the region the function runs in."""
    value = environ.get("VERCEL_REGION", "")
    return value if _REGION.fullmatch(value) else UNKNOWN


def version_info(commit_file: Path = COMMIT_FILE) -> dict[str, str]:
    return {"commit": deployed_commit(commit_file), "region": function_region()}
