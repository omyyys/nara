from pathlib import Path
import shutil
import subprocess

import pytest

SHARED = Path(__file__).parent / "shared"
pytestmark = pytest.mark.wasm


@pytest.fixture
def wasm(compiler, tmp_path, monkeypatch):
    if not shutil.which("wat2wasm") or not shutil.which("wasmtime"):
        pytest.skip("Wasm execution requires wat2wasm and wasmtime")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))

    def run(*args):
        return subprocess.run([compiler, "-s", "--target", "wasm", *args], cwd=tmp_path,
                              capture_output=True, check=True, timeout=10)

    return run


@pytest.mark.parametrize("source", sorted(SHARED.glob("*.nara")), ids=lambda p: p.stem)
def test_wasm_execution(source, wasm, tmp_path, expected_stderr):
    result = wasm("--run", "-o", "my program", source)
    assert result.stdout == source.with_suffix(".txt").read_bytes()
    assert result.stderr == expected_stderr
    assert (tmp_path / "my program").is_file()
    assert not (tmp_path / "my program.wat").exists()


def test_playground_square(wasm, tmp_path):
    source = tmp_path / "square.nara"
    source.write_text('''include "stdio.nara"

func square int64 : int64 in
    dup *
end

5 square println
''')
    wasm("--keep-asm", source.name)
    binary = source.with_suffix(".wasm")
    assert binary.read_bytes().startswith(b"\0asm")
    assert b"wasi_snapshot_preview1" in source.with_suffix(".wat").read_bytes()
    assert subprocess.check_output(["wasmtime", binary], timeout=10) == b"25\n"

    source.write_text(source.read_text() + '''
func unused : in argc __builtin_print_int__ end
-42 println 0 __builtin_print_int__ -9223372036854775808 __builtin_print_int__ 9223372036854775807 __builtin_print_int__
"error" eprint
''')
    result = wasm("--keep-asm", "--output", "custom.wasm", "-r", source.name)
    assert result.stdout == b"25\n-42\n0\n-9223372036854775808\n9223372036854775807\n"
    assert result.stderr == b"error"
    assert b"args_sizes_get" not in (tmp_path / "custom.wat").read_bytes()


def test_wasm_inputs(wasm, tmp_path):
    source = tmp_path / "inputs.nara"
    source.write_text('''include "stdio.nara"
argc println
1 let i
while i argc < do
    argv i + ?? println
    i 1 + let i
end
argv argc + ?? NULL = println
0 let j
while envp j + ?? NULL != do
    envp j + ?? println
    j 1 + let j
end
j println
''')
    assert wasm("-r", source.name).stdout == b"1\n1\n0\n"
    result = subprocess.run(["wasmtime", "run", "--env", "EXAMPLE=hello",
                             "inputs.wasm", "two words", "é"], cwd=tmp_path,
                            capture_output=True, check=True, timeout=10)
    assert result.stdout == "3\ntwo words\né\n1\nEXAMPLE=hello\n1\n".encode()


def test_wasm_dynamic_stack(wasm, tmp_path):
    source = tmp_path / "stack.nara"
    program = '''include "stdio.nara"
func order int64 int64 int64 : int64 int64 in reach drop swap end
100 1 2 3 order - +
0 while dup 5 < do
    1 +
    if dup 3 = then break end
end
+ println
[ 7 8 9 ] 1 - at?? println
STDOUT "ok\\n" 3 sys_write println
functype Order int64 int64 int64 : int64 int64 end
100 1 2 3 Order.order () - + println
'''
    source.write_text(program)
    expected = b"104\n9\nok\n3\n101\n"
    assert wasm("-r", "--keep-asm", source.name).stdout == expected
    assert b"$push" not in source.with_suffix(".wat").read_bytes()

    source.write_text(program + '''
func count int64 : in
    let n
    while n do
        n
        n 1 - let n
    end
end
4 count + + + __builtin_print_int__
''')
    assert wasm("--unsafe", "-r", source.name).stdout == expected + b"10\n"


def test_wasm_frame_growth(wasm, tmp_path):
    source = tmp_path / "frames.nara"
    source.write_text('''func descend int64 : int64 in
    let n
    declare buf int64 10000
    buf 9999 + ?? __builtin_print_int__
    buf 9999 + n !!
    if n 0 = then 0 return end
    n 1 - descend buf 9999 + ?? +
end
4 descend __builtin_print_int__
2 descend __builtin_print_int__
''')
    assert wasm("-r", source.name).stdout == b"0\n0\n0\n0\n0\n10\n0\n0\n0\n3\n"


@pytest.mark.parametrize("operation", ["0 ptr@int64 ?? __builtin_print_int__", "64 ptr@char 'x' !!"])
def test_wasm_reserved_memory(operation, wasm, tmp_path):
    source = tmp_path / "reserved.nara"
    source.write_text(operation + "\n")
    wasm(source.name)
    result = subprocess.run(["wasmtime", "reserved.wasm"], cwd=tmp_path, capture_output=True, timeout=10)
    assert result.returncode != 0
    assert b"unreachable" in result.stderr


@pytest.mark.parametrize("pointer, error", [
    ("0", b"uninitialized element"),
    ("Unary.same", b"indirect call type mismatch"),
])
def test_wasm_function_pointer_traps(pointer, error, wasm, tmp_path):
    source = tmp_path / "pointer.nara"
    source.write_text(f'''functype Unary int64 : int64 end
functype Action : end
func same int64 : int64 in end
{pointer} ptr@Action ()
''')
    wasm(source.name)
    result = subprocess.run(["wasmtime", "pointer.wasm"], cwd=tmp_path, capture_output=True, timeout=10)
    assert result.returncode != 0
    assert error in result.stderr


def test_target_errors(compiler, tmp_path):
    source = tmp_path / "demo.nara"
    source.write_text("".join(f"declare a{i} char 1073741824\n" for i in range(4)))
    for flags, expected in [
        (["--target"], b"--target requires a target"),
        (["--target", "unknown"], b"unknown target"),
        (["--target", "wasm", "--target", "wasm"], b"target specified more than once"),
        (["--target", "wasm", "--interpret"], b"cannot be combined"),
        (["--target", "wasm"], b"WebAssembly data exceeds 4 GiB"),
    ]:
        result = subprocess.run([compiler, "-s", source.name, *flags], cwd=tmp_path,
                                capture_output=True, timeout=10)
        assert result.returncode == 1
        assert expected in result.stderr
    assert set(tmp_path.iterdir()) == {source}


def test_wasm_syscalls(wasm, tmp_path):
    source = tmp_path / "io.nara"
    source.write_text('''include "stdio.nara"
var t int64
t sys_time t ?? = println
time 0 > println
1 ptr@any sys_time println
NULL sys_brk let base
base 70000 + sys_brk base - println
base ptr@int64 42 !!
base sys_brk base = println
base 8 + sys_brk drop
base ptr@int64 ?? println
base 1073741824 + sys_brk base - println
declare buf char 8
STDIN buf 8 sys_read let n
STDOUT buf n sys_write println
STDIN buf 8 sys_read println
STDOUT NULL 0 sys_write println
STDOUT NULL 1 sys_write println
STDIN buf n sys_write println
sys_fork println
"error" eprint
263 exit
''')
    wasm(source.name)
    result = subprocess.run(["wasmtime", "io.wasm"], cwd=tmp_path, input=b"A\0B",
                            capture_output=True, timeout=10)
    assert result.returncode == 7
    assert result.stdout == b"1\n1\n-14\n70000\n1\n0\n8\nA\0B3\n0\n0\n-14\n-9\n-38\n"
    assert result.stderr == b"error"


def test_wasm_files(wasm, tmp_path):
    source = tmp_path / "files.nara"
    source.write_text('''include "stdio.nara"
"output" fopenw let fd
fd "hello" 5 sys_write println
fd sys_close println
"output" fopenr let input
declare buf char 5
input buf 5 sys_read println
input sys_close println
STDOUT buf 5 sys_write drop
"absent" fopenr println
''')
    (tmp_path / "output").write_text("truncate this")
    wasm(source.name)
    result = subprocess.run(["wasmtime", "run", "--dir=.", "files.wasm"], cwd=tmp_path,
                            capture_output=True, check=True, timeout=10)
    assert result.stdout == b"5\n0\n5\n0\nhello-2\n"
    assert (tmp_path / "output").read_bytes() == b"hello"


def test_wasm_heap_and_frames(wasm, tmp_path):
    source = tmp_path / "heap.nara"
    source.write_text('''include "malloc.nara"
func big : in
    declare bytes char 17000000
    bytes 16999999 + 'x' !!
    bytes 16999999 + ?? int64 println
end
64 1 calloc ptr@int64 let old
old 42 !!
8 malloc let small
8 malloc ptr@int64 let guard
guard 99 !!
small free
old 8 realloc ptr@int64 let p
big
p ?? println
guard ?? println
''')
    assert wasm("-r", source.name).stdout == b"120\n42\n99\n"


def test_embedded_compiler(wasm, tmp_path):
    root = SHARED.parents[1]
    shutil.copytree(root / "std", tmp_path / "std")
    shutil.copytree(root / "src", tmp_path / "src")
    driver = tmp_path / "src" / "compiler.nara"
    driver.write_text('''include "frontend.nara"
include "linux_runtime.nara"
include "codegen.nara"

var run_after bool
var keep_asm bool
var output_file string
var wasm_target bool

wasi_host true !!
silent true !!
wasm_target true !!
argv 1 + ?? load_program let count

; The playground calls these passes directly.
count program mark_reachable
count program bindings layout_frames
count program layout_wasm
asm_fd STDOUT !!
count program bindings generate_wat
flush_asm
''')
    wasm("-o", "compiler.wasm", driver)
    args = ["wasmtime", "run", "--dir=.", "compiler.wasm", "main.nara"]
    source = tmp_path / "main.nara"
    source.write_bytes((SHARED / "array_buffer.nara").read_bytes())
    result = subprocess.run(args, cwd=tmp_path, capture_output=True, check=True, timeout=15)
    assert result.stderr == b""
    assert not source.with_suffix(".wasm").exists()
    assert not source.with_suffix(".wat").exists()
    wasm("--keep-asm", source.name)
    assert result.stdout == source.with_suffix(".wat").read_bytes()

    source.write_text("1 + __builtin_print_int__\n")
    result = subprocess.run(args, cwd=tmp_path, capture_output=True, timeout=15)
    assert result.returncode == 1
    assert result.stdout == b""
    assert result.stderr.startswith(b"main.nara:1:3: type error:")


@pytest.mark.parametrize("entry", ["web_main", "nara"])
def test_wasm_interpreter(entry, wasm, tmp_path):
    root = SHARED.parents[1]
    shutil.copytree(root / "std", tmp_path / "std")
    wasm("--output", "nara.wasm", root / "src" / f"{entry}.nara")
    runner = ["wasmtime", "run", "--dir=.", "nara.wasm"]
    args = runner.copy()
    if entry == "nara":
        args += ["-s", "--interpret", "main.nara", "--"]
    else:
        args += ["main.nara"]

    source = tmp_path / "main.nara"
    source.write_text('''include "stdio.nara"
include "malloc.nara"
include "./std/stdio.nara"
argc println argv 1 + ?? println
getchar print
"main.nara" fopenr println
sys_fork println
3 NULL 0 sys_read println
time 0 > println
2 8 calloc ptr@int64 let p
p 1 + 42 !!
p 70000 realloc ptr@int64 let q
q 1 + ?? println
q free
"error" eprint 7 exit
''')
    result = subprocess.run([*args, "two words"], cwd=tmp_path, input=b"Z",
                            capture_output=True, timeout=15)
    assert result.returncode == 7
    assert result.stdout == b"2\ntwo words\nZ-38\n-38\n-9\n1\n42\n"
    assert result.stderr == b"error"

    source.write_text("42 __builtin_print_int__ 1 0 / __builtin_print_int__\n")
    result = subprocess.run(args, cwd=tmp_path, capture_output=True, timeout=10)
    assert result.returncode == 1
    assert result.stdout == b"42\n"
    assert result.stderr == b"main.nara:1:30: runtime error: division by zero\n"

    source.write_text("1 2.0 +\n")
    result = subprocess.run([*runner, "--pedantic", "main.nara"], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 1
    assert result.stderr.startswith(b"main.nara:1:7: type error:")
