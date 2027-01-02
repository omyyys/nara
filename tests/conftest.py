from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]


def pytest_addoption(parser):
    parser.addoption("--update-golden", action="store_true",
                     help="Refresh expected stdout from the interpreter")


@pytest.fixture(scope="session")
def compiler():
    subprocess.run(["make", "all"], cwd=ROOT, check=True, timeout=120)
    return ROOT / "build" / "stage2"


@pytest.fixture
def expected_stderr(source):
    golden = source.with_suffix(".err")
    if not golden.exists():
        return b""
    prefix = str(source).encode() + b":"
    return b"".join(prefix + line for line in golden.read_bytes().splitlines(keepends=True))
