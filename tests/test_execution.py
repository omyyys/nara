import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / "tests" / "shared"


@pytest.fixture(params=[
    pytest.param(["--interpret"], marks=pytest.mark.interpreter, id="interpreter"),
    pytest.param(["--run", "-o", "program"], marks=pytest.mark.native, id="native"),
])
def backend(request):
    return request.param


@pytest.mark.parametrize("source", sorted(SHARED.glob("*.nara")), ids=lambda p: p.stem)
def test_execution(source, compiler, tmp_path, pytestconfig, backend, expected_stderr):
    result = subprocess.run([compiler, "--silent", *backend, source], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert result.stderr == expected_stderr

    if "--run" in backend:
        assert (tmp_path / "program").is_file()
        assert not (tmp_path / "program.asm").exists()

    golden = source.with_suffix(".txt")
    if pytestconfig.getoption("--update-golden") and "--interpret" in backend:
        golden.write_bytes(result.stdout)
    else:
        assert result.stdout == golden.read_bytes()


def test_stdio_input(compiler, tmp_path, backend):
    (tmp_path / "input").write_bytes(b"Axy\nwide\nz")
    source = tmp_path / "read.nara"
    source.write_text('''include "stdio.nara"
declare raw char 6
raw 'L' !!
raw 5 + 'R' !!
raw 1 + let buf

"input" fopenr let fd
fd getc print
getchar print getchar print
fd buf 4 fgets println buf println
fd buf 4 fgets println buf println
fd buf 4 fgets println buf println
fd buf 4 fgets println buf println
fd getc int64 println
fd sys_close drop
fd buf 4 fgets println buf println

buf 'T' !!
buf 0 gets buf ?? print
buf 1 gets buf println
buf 4 gets buf println
buf 4 gets buf println
buf 4 gets buf println
buf 4 gets buf println
buf 4 gets buf println
raw ?? print raw 5 + ?? print
''')
    result = subprocess.run([compiler, "-s", *backend, source], cwd=tmp_path,
                            input=b"XY\nabcdef\nend\nok", capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert result.stdout == b"AXY2\nxy\n3\nwid\n1\ne\n1\nz\n0\n-9\n\nT\n\nabc\nend\nok\n\nLR"
    assert result.stderr == b""


def test_stdio_output(compiler, tmp_path, backend):
    source = tmp_path / "write.nara"
    source.write_text('''include "stdio.nara"
"output" fopenw let fd
fd -1 uint64 fprint
fd ' ' fprint
fd -2.5 fprintln
fd 0xabc ptr@char ptr@any fprintln
fd sys_close drop
"limit " eprint i64::MIN eprintln
"done" println
''')
    result = subprocess.run([compiler, "-s", *backend, source], cwd=tmp_path,
                            capture_output=True, check=True, timeout=10)
    assert (tmp_path / "output").read_bytes() == b"18446744073709551615 -2.5000000000\n0xabc\n"
    assert result.stderr == b"limit -9223372036854775808\n"
    assert result.stdout == b"done\n"


def test_system_status(compiler, tmp_path, backend):
    source = tmp_path / "status.nara"
    source.write_text('include "prelude.nara"\n"exit 42" system __builtin_print_int__\n"kill -TERM $$" system __builtin_print_int__\n')
    result = subprocess.run([compiler, "-s", *backend, source], cwd=tmp_path,
                            capture_output=True, check=True, timeout=10)
    assert result.stdout == b"42\n143\n"
    assert result.stderr == b""


@pytest.mark.parametrize("library,expression,error", [
    ("assert", "false assert", b"assertion failed"),
    ("assert", 'false "bad size" assert_msg', b"assertion failed: bad size"),
    ("buffer", "var b Buffer b NULL -1 Buffer.append", b"assertion failed: Buffer.append: invalid size"),
    ("array", "var a Array@int64 a 0 Array.& drop", b"assertion failed: array: index out of bounds"),
    ("array", "var a Array@int64 a NULL 2305843009213693953 Array.append",
     b"assertion failed: Array.append: invalid count"),
    ("set", "var a Set@int64 a NULL -1 Set.append", b"assertion failed: Set.append: invalid count"),
    ("set", "var a Set@int64 a NULL 1 Set.append", b"assertion failed: Set.append: null source"),
    ("set", "var a Set@int64 var b Set@int64 a b b Set.union",
     b"assertion failed: set: destination must differ from both inputs"),
    ("math", "0.0 math::ln drop", b"ln requires a positive number"),
    ("math", "-1.0 math::ln drop", b"ln requires a positive number"),
    ("math", "1e300 math::floor drop", b"assertion failed: floor: result does not fit in int64"),
    ("math", "0.0 0.0 / math::ceil drop", b"assertion failed: ceil: result does not fit in int64"),
    ("math", "1e300 math::roundtoi64 drop", b"assertion failed: roundtoi64: result does not fit in int64"),
    ("math", "21 math::factorial drop", b"assertion failed: factorial: argument must be between 0 and 20"),
    ("math", "34 68 math::ncr drop", b"assertion failed: ncr: result does not fit in int64"),
    ("string", '"bad" stoi drop', b"stoi: invalid or out-of-range int64"),
    ("string", '"9223372036854775808" stoi drop', b"stoi: invalid or out-of-range int64"),
    ("extras/bigint", 'var n BigInt "12x" n BigInt.parse', b"assertion failed: bigint: expected decimal digits"),
    ("extras/bigint", "var n BigInt n n n b/", b"assertion failed: bigint: division by zero"),
    ("extras/linalg", "0 3 Matrix.new drop", b"assertion failed: matrix: dimensions must be positive"),
    ("extras/linalg", "4294967296 4294967296 Matrix.new drop", b"assertion failed: matrix: dimensions too large"),
    ("extras/linalg", "[ 1.0 2.0 3.0 ] 2 2 Matrix.from_array drop",
     b"assertion failed: Matrix.from_array: number of entries must equal rows * cols"),
    ("extras/linalg", "2 3 Matrix.new 0 3 Matrix.?? drop", b"assertion failed: matrix: column out of bounds"),
    ("extras/linalg", "2 3 Matrix.new 3 2 Matrix.new Matrix.add_new drop", b"assertion failed: Matrix.add: incompatible shapes"),
    ("extras/linalg", "2 3 Matrix.new dup Matrix.mul_new drop", b"assertion failed: Matrix.mul: incompatible shapes"),
    ("extras/linalg", "2 Matrix.identity dup dup Matrix.mul", b"assertion failed: Matrix.mul: result cannot be an operand"),
    ("extras/linalg", "2 2 Matrix.new Matrix.inverse_new drop", b"assertion failed: Matrix.inverse: matrix is singular"),
    ("extras/linalg", "2 3 Matrix.new Matrix.det drop", b"assertion failed: Matrix.det: matrix must be square"),
    ("extras/linalg", "[ 1.0 2.0 3.0 4.0 ] 2 2 Matrix.from_array Matrix.eig_new drop drop",
     b"assertion failed: Matrix.eig: matrix must be symmetric"),
])
def test_stdlib_error(library, expression, error, compiler, tmp_path, backend):
    source = tmp_path / "error.nara"
    source.write_text(f'include "{library}.nara"\n{expression}\n')
    result = subprocess.run([compiler, "-s", *backend, source], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 1
    assert result.stderr == b"error: " + error + b"\n"
    assert result.stdout == b""


def test_large_source(compiler, tmp_path, backend):
    mib = 1024 * 1024
    name = "x" * mib
    (tmp_path / "binding.nara").write_text(f"41 let {name}\n")
    source = tmp_path / "main.nara"
    source.write_text(f'include "binding.nara"\n{name} 1 + __builtin_print_int__\n;' + "x" * mib)

    result = subprocess.run([compiler, "-s", *backend, source], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert result.stdout == b"42\n"
    assert result.stderr == b""


def test_large_program(compiler, tmp_path, backend):
    old_limit = 1 << 16
    source = tmp_path / "main.nara"
    source.write_text(
        "namespace large in\n"
        "const answer 42\n"
        "func identity@T T : T in\n"
        + "dup drop " * (old_limit + 1)
        + "\nend\nend\n"
        "large::answer large::identity let result\n"
        "if result 42 = then result __builtin_print_int__ end\n"
    )
    result = subprocess.run([compiler, "-s", *backend, source], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert result.stdout == b"42\n"
    assert result.stderr == b""


@pytest.mark.interpreter
def test_large_declaration_tables(compiler, tmp_path):
    old_limit = 1 << 16
    source = tmp_path / "functions.nara"
    source.write_text("".join(f"func f{i} : int64 in {i} end\n" for i in range(old_limit + 1))
                      + f"f0 __builtin_print_int__ f{old_limit} __builtin_print_int__\n")
    result = subprocess.run([compiler, "-s", "--interpret", source], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"0\n{old_limit}\n".encode()
    assert result.stderr == b""


@pytest.mark.interpreter
def test_include_search(compiler, tmp_path):
    binary = shutil.copy(compiler, tmp_path)
    std = tmp_path / "std"
    local = tmp_path / "project"
    std.mkdir()
    local.mkdir()
    (std / "value.nara").write_text("1 __builtin_print_int__\n")
    (local / "value.nara").write_text("2 __builtin_print_int__\n")
    (std / "extra.nara").write_text("3 __builtin_print_int__\n")
    (local / "extra.nara").mkdir()
    (local / "alias.nara").symlink_to(std / "extra.nara")
    (local / "main.nara").write_text(
        'include "value.nara"\ninclude "extra.nara"\ninclude "alias.nara"\n'
    )

    result = subprocess.run([binary, "--interpret", "--silent", "project/main.nara"],
                            cwd=tmp_path, capture_output=True, timeout=10, check=True)
    assert result.stdout == b"2\n3\n"
    assert result.stderr == b""


@pytest.mark.interpreter
def test_guest_write(compiler, tmp_path):
    source = tmp_path / "write.nara"
    source.write_text(r'''
include "stdio.nara"

func expired : int64 in
    var c char
    c int64
end

STDOUT "A\0B" 3 sys_write println
STDERR "error" 5 sys_write println
STDOUT NULL 0 sys_write println
STDOUT NULL 1 sys_write println
STDOUT "abc" 5 sys_write println
STDOUT expired ptr@char 1 sys_write println
STDOUT "abc" -1 sys_write println
99 NULL 1 sys_write println
SYS_WRITE __syscall0__ println
''')
    result = subprocess.run([compiler, "--silent", "--interpret", source], cwd=tmp_path,
                            capture_output=True, timeout=10, check=True)
    assert result.stdout == b"A\x00B3\n5\n0\n-14\n-14\n-14\n-14\n-9\n-38\n"
    assert result.stderr == b"error"


@pytest.mark.native
def test_linux_syscalls(compiler, tmp_path):
    (tmp_path / "input").write_bytes(b"\0" * 4096 + b"abcd")
    source = tmp_path / "linux_calls.nara"
    source.write_text('''include "assert.nara"

sys_gettid sys_getpid = assert
var now Timespec
1 now sys_clock_gettime 0 = assert
now Timespec.tv_nsec ?? 1000000000 < assert

struct PollFd in fd int32 events int16 revents int16 end
var watch PollFd
declare fds int32 2
fds 0 sys_pipe2 0 = assert
watch PollFd.fd fds ?? !!
watch PollFd.events 1 int16 !!
watch 1 0 sys_poll 0 = assert
fds 1 + ?? int64 "x" 1 sys_write 1 = assert
watch 1 0 sys_poll 1 = assert
watch PollFd.revents ?? 1 int16 = assert
fds ?? int64 sys_close 0 = assert
fds 1 + ?? int64 sys_close 0 = assert

"missing" O_RDONLY 0 sys_open -2 = assert
"input" O_RDONLY 0 sys_open let fd
fd 0 >= assert
fd sys_dup let copy
copy 0 >= assert
fd sys_close 0 = assert

declare buf char 4
copy buf 2 4097 sys_pread64 2 = assert
buf "bc" 2 memeq? assert
copy 0 1 sys_lseek 0 = assert

[ buf int64 2 buf 2 + int64 2 ] drop let iov
copy iov 2 4096 0 sys_preadv 4 = assert
buf "abcd" 4 memeq? assert

NULL 4096 PROT_READ MAP_PRIVATE copy 4096 sys_mmap let page
page int64 0 > assert
copy sys_close 0 = assert
page "abcd" 4 memeq? assert
page 4096 sys_munmap 0 = assert
''')
    subprocess.run([compiler, "-s", "--run", source.name], cwd=tmp_path,
                   check=True, timeout=10)


@pytest.mark.native
def test_network_loopback(compiler, tmp_path):
    source = tmp_path / "loopback.nara"
    source.write_text(r'''include "net.nara"
include "assert.nara"

var addr net::IPv4Addr
var local net::IPv4Addr
var peer net::IPv4Addr
declare buf char 4

"127.0.0.1" argv 1 + ?? stoi addr net::IPv4Addr.parse assert
addr 1 net::tcp_listen -98 = "address already in use" assert_msg

"127.0.0.1" 0 addr net::IPv4Addr.parse assert
addr 1 net::tcp_listen let listener
listener 0 >= "listen" assert_msg
listener local net::local_addr 0 = local net::IPv4Addr.port_number 0 > && assert
local net::tcp_connect let client
client 0 >= "connect" assert_msg
listener peer net::tcp_accept let server
server 0 >= "accept" assert_msg
client local net::local_addr 0 = assert
peer local sizeof@net::IPv4Addr memeq? "accepted peer" assert_msg
listener sys_close 0 = assert

client "A\0BC" 4 net::tcp_send_all 4 = assert
client net::SHUT_WR sys_shutdown 0 = assert
client "x" 1 net::tcp_send -32 = "broken pipe" assert_msg
0 let i
while i 4 < do
    server buf i + 1 net::tcp_recv 1 = assert
    i 1 + let i
end
buf "A\0BC" 4 memeq? assert
server buf 4 net::tcp_recv 0 = "end of stream" assert_msg
client sys_close 0 = assert
server sys_close 0 = assert

addr net::udp_bind let receiver
receiver 0 >= "bind" assert_msg
receiver local net::local_addr 0 = assert
net::udp_socket let sender
sender 0 >= "udp socket" assert_msg
sender NULL 0 local net::udp_sendto 0 = assert
sender "D\0EF" 4 local net::udp_sendto 4 = assert
receiver buf 4 NULL net::udp_recvfrom 0 = "empty datagram" assert_msg
receiver buf 4 peer net::udp_recvfrom 4 = assert
buf "D\0EF" 4 memeq? assert
receiver "ok" 2 peer net::udp_sendto 2 = assert
sender buf 4 NULL net::udp_recvfrom 2 = assert
buf "ok" 2 memeq? assert
receiver sys_close 0 = assert
sender sys_close 0 = assert
''')
    subprocess.run([compiler, "-s", source.name], cwd=tmp_path, check=True, timeout=10)
    try:
        occupied = socket.socket()
    except PermissionError:
        pytest.skip("IPv4 sockets are disabled")
    with occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        subprocess.run([source.with_suffix(""), str(occupied.getsockname()[1])],
                       cwd=tmp_path, check=True, timeout=10)


@pytest.mark.native
def test_native_driver(compiler, tmp_path):
    source = tmp_path / "test 1.2.nara"
    source.write_text('include "linux.nara"\nvar c char\nc 321 !!\nc ?? int64 sys_exit drop\n')
    args = [compiler, "--unsafe", "--keep-asm", "-s", source.name]
    subprocess.run(args, cwd=tmp_path, timeout=10, check=True)
    binary = source.with_suffix("")
    asm = source.with_suffix(".asm")
    assert asm.read_bytes()
    assert subprocess.run([binary], timeout=10).returncode == 65
    assert subprocess.run([*args, "-r"], cwd=tmp_path, timeout=10).returncode == 65

    failed = subprocess.run(args, cwd=tmp_path, env={"PATH": str(tmp_path)},
                            capture_output=True, timeout=10)
    assert failed.returncode != 0
    assert set(tmp_path.iterdir()) == {source, binary, asm}
    assert subprocess.run([binary], timeout=10).returncode == 65


@pytest.mark.native
@pytest.mark.parametrize("expression", ["1 0 /", "1 0 %", "-9223372036854775808 -1 /"])
def test_constant_division_faults(expression, compiler, tmp_path):
    source = tmp_path / "fault.nara"
    source.write_text(f"{expression} __builtin_print_int__\n")
    subprocess.run([compiler, "-s", source.name], cwd=tmp_path, check=True, timeout=10)
    result = subprocess.run([source.with_suffix("")], capture_output=True, timeout=10)
    assert result.returncode == -signal.SIGFPE
    assert result.stdout == b""


@pytest.mark.native
def test_output_path(compiler, tmp_path):
    source = tmp_path / "demo.nara"
    source.write_text("42 __builtin_print_int__\n")
    dest = tmp_path / "bin"
    dest.mkdir()

    def run(*args):
        return subprocess.run([compiler, "-s", *args], cwd=tmp_path, capture_output=True,
                              timeout=10, check=True)

    binary = dest / "my program.v1"
    run("--keep-asm", "-o", binary.relative_to(tmp_path), source.name)
    assert (dest / "my program.v1.asm").is_file()
    assert subprocess.check_output([binary], timeout=10) == b"42\n"

    other = dest / "second"
    assert run(source.name, "--output", other, "--run").stdout == b"42\n"
    assert other.is_file()
    assert not other.with_suffix(".asm").exists()
    assert set(tmp_path.iterdir()) == {source, dest}


@pytest.mark.native
def test_invalid_output(compiler, tmp_path):
    source = tmp_path / "demo.nara"
    source.write_text('include "data.asm"\n')
    included = tmp_path / "data.asm"
    included.write_text("42 __builtin_print_int__\n")

    for args, message in [
        (["-o"], b"nara: -o requires an output filename"),
        (["--output", ""], b"nara: --output requires an output filename"),
        (["--output", "--run"], b"nara: --output requires an output filename"),
        (["-o", "a", "--output", "b"], b"output filename specified more than once"),
        (["--interpret", "-o", "a"], b"cannot be combined"),
        (["-o", "./"], b"output is a directory"),
        (["-o", source], b"output would overwrite the input file"),
        (["--keep-asm", "--output", "data"], b"output would overwrite the input file"),
    ]:
        result = subprocess.run([compiler, "-s", source.name, *args], cwd=tmp_path,
                                capture_output=True, timeout=10)
        assert result.returncode == 1
        assert message in result.stderr
    assert source.read_text() == 'include "data.asm"\n'
    assert included.read_text() == "42 __builtin_print_int__\n"
    assert set(tmp_path.iterdir()) == {source, included}


@pytest.mark.native
def test_bootstrap(compiler, tmp_path):
    (tmp_path / "std").symlink_to(ROOT / "std", target_is_directory=True)
    source = ROOT / "src" / "nara.nara"
    stage2 = tmp_path / "stage2"
    stage3 = tmp_path / "stage3"
    for driver, output in [(compiler, stage2), (stage2, stage3)]:
        subprocess.run([driver, "-s", "--keep-asm", "-o", output, source],
                       cwd=tmp_path, timeout=30, check=True)
    assert stage2.with_suffix(".asm").read_bytes() == stage3.with_suffix(".asm").read_bytes()


@pytest.mark.interpreter
@pytest.mark.parametrize("program, status, stdout, stderr", [
    pytest.param("""
        NULL sys_brk ptr@char let base
        base int64 println
        base 8192 + sys_brk drop
        base 1 + 'A' !!
        base 2 + 'B' !!
        base 4096 + 'C' !!
        base 2 + sys_brk drop
        base 8192 + sys_brk drop
        base 1 + ?? int64 println
        base 2 + ?? int64 println
        base 4096 + ?? int64 println
        base 268435457 + sys_brk base - println
    """, 0, b"1073741824\n65\n0\n0\n8192\n", b"", id="heap"),
    pytest.param("""
        declare buf char 4
        STDIN buf 5 sys_read println
        STDIN buf 4 sys_read println
        "file" fopenw let fd
        fd buf 4 sys_write println
        fd sys_close println
        fd buf 1 sys_read println
        "file" fopenr let input
        input buf 4 sys_read println
        STDOUT buf 4 sys_write println
        input sys_close println
        99 "file" 0 0 sys_openat println
        var c char
        c 'X' !!
        c fopenr __builtin_print_int__
        STDOUT sys_close drop
        123 __builtin_print_int__
    """, 0, b"-14\n4\n4\n0\n-9\n4\na\0bc4\n0\n-9\n-14\n", b"", id="descriptors"),
    pytest.param("""
        var stamp int64
        stamp sys_time stamp ?? = println
        var delay Timespec
        delay Timespec.tv_nsec -1 !!
        delay NULL sys_nanosleep println
        1 ptr@any sys_time println
        NULL NULL sys_nanosleep println
        -1 1 ptr@int64 0 NULL sys_wait4 println
        "/bin/echo" 1 ptr@ptr@char envp sys_execve println
        sys_fork let pid
        if pid 0 = then
            "/bin/echo" argv envp sys_execve drop
            99 exit
        end
        var status int64
        status -1 !!
        declare usage char 144
        pid status 0 usage sys_wait4 pid = println
        status ?? println
        279 exit
    """, 23, b"1\n-22\n-14\n-14\n-14\n-14\ntwo words\n1\n-4294967296\n", b"", id="process"),
    pytest.param("""
        struct Item in value int64 end
        var item Item
        while 1 do
            if 0 then 1 drop
            elif 1 then item 0 + Item.value ?? drop end
        end
    """, 1, b"", b"guest.nara:7:25: runtime error: step limit exceeded\n", id="steps"),
])
def test_interpreter_runtime(program, status, stdout, stderr, compiler, tmp_path):
    source = tmp_path / "guest.nara"
    source.write_text('include "stdio.nara"\n' + program)

    result = subprocess.run([compiler, "--silent", "--interpret", source.name, "--", "two words"],
                            cwd=tmp_path, env={"EXAMPLE": "value"}, input=b"a\0bc",
                            capture_output=True, timeout=30)
    assert result.returncode == status
    assert result.stdout == stdout
    assert result.stderr == stderr


@pytest.mark.interpreter
def test_interpreter_messages(compiler, tmp_path):
    (tmp_path / "demo.nara").write_text("2 __builtin_print_int__\n")
    args = [compiler, "--interpret", "demo.nara"]
    result = subprocess.run(args, cwd=tmp_path, capture_output=True, timeout=10, check=True)
    assert result.stdout == (b"nara: demo.nara: checking types\n"
                             b"nara: demo.nara: running in interpreter mode\n2\n")
    assert result.stderr == b""

    invalid = subprocess.run([*args, "--run"], cwd=tmp_path, capture_output=True, timeout=10)
    assert invalid.returncode == 1
    assert invalid.stderr == b"nara: --interpret cannot be combined with --run (-r) or --unsafe\n"


@pytest.mark.interpreter
def test_broken_pipe(compiler, tmp_path):
    source = tmp_path / "pipe.nara"
    source.write_text('include "stdio.nara"\nSTDOUT "test" 4 sys_write exit\n')
    reader, writer = os.pipe()
    os.close(reader)
    with os.fdopen(writer, "wb") as output:
        result = subprocess.run([compiler, "--interpret", "-s", source], stdout=output,
                                stderr=subprocess.PIPE, timeout=10)
    assert result.returncode == (-32 & 255)
    assert result.stderr == b""


@pytest.mark.native
@pytest.mark.parametrize("name", ["float", "struct_pointers", "function_pointers"])
def test_validation_preserves_assembly(name, compiler, tmp_path):
    source = SHARED / f"{name}.nara"
    for output, flags in [("checked", []), ("unsafe", ["--unsafe"])]:
        subprocess.run([compiler, "-s", "--keep-asm", *flags, "-o", output, source], cwd=tmp_path,
                       check=True, timeout=10)
    assert (tmp_path / "checked.asm").read_bytes() == (tmp_path / "unsafe.asm").read_bytes()


@pytest.mark.native
def test_null_function_pointer(compiler, tmp_path):
    source = tmp_path / "null.nara"
    source.write_text("functype Action : end\n0 ptr@Action ()\n")
    subprocess.run([compiler, "-s", source.name], cwd=tmp_path, check=True, timeout=10)
    result = subprocess.run([tmp_path / "null"], capture_output=True, timeout=10)
    assert result.returncode == -signal.SIGSEGV


@pytest.mark.native
def test_dead_code_elimination(compiler, tmp_path):
    source = tmp_path / "demo.nara"
    main = '''include "stdio.nara"
if 0 then "wrong" print end
func greet : in "hello\\n" print end
greet
'''
    unused = '''
func first : in
    "unreachable" print
    argc __builtin_print_int__
    second
end
func second : in first end
func unused_identity value int64 : int64 in value end
'''

    def compile_and_run(program):
        source.write_text(program)
        result = subprocess.run([compiler, "-s", "--keep-asm", "--run", source.name], cwd=tmp_path,
                                timeout=10, check=True, capture_output=True)
        assert result.stdout == b"hello\n"
        return source.with_suffix(".asm").read_bytes()

    assembly = compile_and_run(main)
    assert b"__print_int__" not in assembly
    assert b"__argc__" not in assembly
    assert compile_and_run(main + unused) == assembly


@pytest.mark.native
def test_bit_count_codegen(compiler, tmp_path):
    source = tmp_path / "counts.nara"

    def compile_counts(value):
        source.write_text(f"{value} uint64 dup __builtin_popcount__ swap "
                          "dup __builtin_ctz__ swap __builtin_clz__ + + __builtin_print_int__\n")
        result = subprocess.run([compiler, "-s", "--keep-asm", "-r", source.name],
                                cwd=tmp_path, check=True, capture_output=True, timeout=10)
        assert result.stdout == b"64\n"
        return source.with_suffix(".asm").read_text()

    folded = compile_counts("1")
    runtime = compile_counts("argc")
    for instruction in ("popcnt", "tzcnt", "lzcnt"):
        assert f"    {instruction} " not in folded
        assert f"    {instruction} " in runtime
    assert "cpuid" not in folded
