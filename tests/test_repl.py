import os
from pathlib import Path
import select
import signal
import subprocess
import termios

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


@pytest.mark.interpreter
def test_large_submission(narai, tmp_path):
    mib = 1024 * 1024
    script = (b'41 let x\n"saved" let text\n:begin\n;' + b"x" * mib + b"\n"
              + b"1 drop " * (1 << 15) + b'\n:end\nx "saved" text = int64 + __builtin_print_int__\n:quit\n')
    result = subprocess.run([narai], cwd=tmp_path, input=script, capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert b"narai> 42\n" in result.stdout
    assert result.stderr == b""


@pytest.mark.interpreter
@pytest.mark.parametrize("load", [False, True], ids=["submission", "load"])
def test_interrupt(narai, tmp_path, load):
    with subprocess.Popen([narai], cwd=tmp_path, start_new_session=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as repl:
        repl.stdin.write(b"0 let n\n" + b"n 1 + let n\n" * 100)
        loop = b"0 let n 123 __builtin_print_int__ while 1 do end\n"
        if load:
            (tmp_path / "loop.nara").write_bytes(loop)
        repl.stdin.write(b":load loop.nara\n" if load else loop)
        repl.stdin.flush()

        output = b""
        while not output.endswith(b"123\n"):
            assert select.select([repl.stdout], [], [], 5)[0], output
            chunk = repl.stdout.read1()
            assert chunk, output
            output += chunk

        os.killpg(repl.pid, signal.SIGINT)
        result, _ = repl.communicate(b"n __builtin_print_int__\n:quit\n", timeout=5)
        assert repl.returncode == 0
        failure = b"narai: load failed, previous session retained\n" if load else b""
        assert result == b"narai: interrupted\n" + failure + b"narai> 100\nnarai> "


UP, DOWN, RIGHT, LEFT = b"\x1b[A", b"\x1b[B", b"\x1b[C", b"\x1b[D"
HOME, END, DELETE = b"\x1b[H", b"\x1b[F", b"\x1b[3~"
CTRL_A, CTRL_C, CTRL_D, CTRL_E = b"\x01", b"\x03", b"\x04", b"\x05"
CTRL_K, CTRL_L, CTRL_U, CTRL_W = b"\x0b", b"\x0c", b"\x15", b"\x17"


@pytest.fixture
def terminal(narai, tmp_path):
    master, slave = os.openpty()
    original = termios.tcgetattr(slave)
    repl = subprocess.Popen([narai], cwd=tmp_path, start_new_session=True,
                            stdin=slave, stdout=slave, stderr=slave)

    def send(keys, until=b"narai> "):
        if keys:
            os.write(master, keys)
        output = b""
        while not output.endswith(until):
            assert select.select([master], [], [], 5)[0], output
            output += os.read(master, 4096)
        return output

    try:
        send(b"")
        assert not termios.tcgetattr(slave)[3] & (termios.ICANON | termios.ECHO)
        yield send
        os.write(master, CTRL_D)
        assert repl.wait(timeout=5) == 0
        assert termios.tcgetattr(slave) == original
    finally:
        if repl.poll() is None:
            os.killpg(repl.pid, signal.SIGKILL)
            repl.wait()
        os.close(master)
        os.close(slave)


@pytest.mark.interpreter
def test_line_editing(terminal):
    keys = b"13" + LEFT + b"2" + RIGHT + b"4" + HOME + DELETE + END + b"\x7f __builtin_print_int__\r"
    assert b"\r\n23\r\n" in terminal(keys)
    keys = b"bad" + CTRL_U + b"42 wrong" + CTRL_W + b"__builtin_print_int__ junk" + LEFT * 5 + CTRL_K
    assert b"\r\n42\r\n" in terminal(keys + b"\r")
    assert b"\r\n9\r\n" in terminal("9é".encode() + LEFT + DELETE + b" __builtin_print_int__\r")
    assert b"\r\n9\r\n" in terminal(b"'\t' int64 __builtin_print_int__\r")
    assert b"\x1b[2J" in terminal(b"123" + CTRL_L + CTRL_C, b"^C\r\nnarai> ")
    terminal(b":begin\r", b"...> ")
    terminal(b"99\r", b"...> ")
    terminal(b"ignored" + CTRL_C)
    assert b"\r\n[]\r\n" in terminal(b":s\r")


@pytest.mark.interpreter
def test_line_history(terminal):
    terminal(b"1 __builtin_print_int__\r")
    terminal(b"2 __builtin_print_int__\r")
    terminal(b"2 __builtin_print_int__\r")
    terminal(b"\r")
    assert b"\r\n1\r\n" in terminal(UP + UP + b"\r")
    assert b"\r\n34\r\n" in terminal(b"3 __builtin_print_int__" + CTRL_A + RIGHT + UP + DOWN + b"4\r")
    assert b"division by zero" in terminal(b"6 0 /\r")
    keys = UP + CTRL_A + RIGHT * 2 + CTRL_D + b"2" + CTRL_E + b" __builtin_print_int__\r"
    assert b"\r\n3\r\n" in terminal(keys)


@pytest.mark.interpreter
def test_load_and_reload(terminal, tmp_path):
    lib = tmp_path / "lib"
    lib.mkdir()
    dependency = lib / "value.nara"
    dependency.write_text("const VALUE 3\n")
    root = lib / "my file.nara"
    root.write_text('include "value.nara"\nfunc value : int64 in VALUE end\nvalue\n')

    terminal(b"99 let scratch 42\r")
    assert b"Loaded lib/my file.nara" in terminal(b":load lib/my file.nara\r")
    assert b"unknown name: scratch" in terminal(b":info scratch\r")
    assert b"\r\n6\r\n" in terminal(b"value + __builtin_print_int__\r")

    terminal(b"10 let scratch 20\r")
    terminal(b"value __builtin_print_int__\r")
    dependency.write_text("const VALUE 7\n")
    root.write_text('include "value.nara"\nfunc value : int64 in VALUE 1 + end\nvalue __builtin_print_int__\n')
    assert b"\r\n8\r\nLoaded lib/my file.nara" in terminal(b":r\r")
    assert b"\r\n8\r\n" in terminal(UP * 2 + b"\r")
    assert b"unknown name: scratch" in terminal(b":info scratch\r")
    assert b"\r\n[]\r\n" in terminal(b":s\r")
    terminal(b":reset\r")
    assert b"no file loaded" in terminal(b":reload\r")


@pytest.mark.interpreter
def test_failed_load(terminal, tmp_path):
    root = tmp_path / "main.nara"
    root.write_text("var cell int64\ncell 1 !!\nfunc value : int64 in cell ?? end\n")
    assert b"Loaded main.nara" in terminal(b":l main.nara\r")
    terminal(b"cell 2 !! 10 let x 30\r")
    assert b"cannot open input" in terminal(b":load missing.nara\r")
    root.write_text("1 +\n")
    assert b"main.nara:1:3: type error" in terminal(b":reload\r")
    root.write_text("1 0 /\n")
    assert b"main.nara:1:5: runtime error" in terminal(b":reload\r")
    assert b"\r\n42\r\n" in terminal(b"x + value + __builtin_print_int__\r")
    root.write_text("123 __builtin_print_int__\n")
    assert b"\r\n123\r\nLoaded main.nara" in terminal(b":reload\r")


@pytest.mark.interpreter
def test_pedantic_load(narai, tmp_path):
    (tmp_path / "main.nara").write_text("1 2.0 +\n")
    result = subprocess.run([narai, "-p"], cwd=tmp_path, input=b":load main.nara\n1 2.0 +\n",
                            capture_output=True, check=True, timeout=10)
    assert b"main.nara:1:7: type error:" in result.stderr
    assert b"<narai>:1:7: type error:" in result.stderr
