import sys
from pathlib import Path

# The converters are standalone scripts (standard library only), not part of the package.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
