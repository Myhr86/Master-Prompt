import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def default_puzzle_topology():
    from puzzlegen.config import load_config
    from puzzlegen.puzzle import Puzzle
    return Puzzle(load_config())


@pytest.fixture(scope="session")
def small_built():
    """test_small configuration, fully built (pieces + features)."""
    from puzzlegen.config import load_config
    from puzzlegen.puzzle import Puzzle
    p = Puzzle(load_config(ROOT / "configs" / "test_small.yaml"))
    p.build()
    return p
