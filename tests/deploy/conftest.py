import sys
from pathlib import Path

# The deploy scripts are standalone (standard library only), run by the workflow, not part of
# the package (DESIGN 5.12 step 3).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "deploy"))
