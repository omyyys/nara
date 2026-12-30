from pathlib import Path
import subprocess

import pytest

REPL = Path(__file__).parent / "repl"


@pytest.fixture(scope="session")
def narai(compiler):
    subprocess.run(["make", "build/narai"], cwd=compiler.parent.parent, check=True, timeout=120)
    return compiler.with_name("narai")


@pytest.mark.interpreter
@pytest.mark.parametrize("script", sorted(REPL.glob("*.in")), ids=lambda p: p.stem)
def test_session(script, narai, tmp_path):
    result = subprocess.run([narai], cwd=tmp_path, input=script.read_bytes(),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10)
    assert result.returncode == 0, result.stdout
    assert result.stdout == script.with_suffix(".txt").read_bytes() + b"narai> "
