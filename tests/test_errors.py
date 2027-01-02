from pathlib import Path
import subprocess

import pytest

ERRORS = Path(__file__).parent / "errors"
BINDING_CASES = [
    "binding_branch", "binding_loop", "binding_fallback", "let_unbound",
    "local_alias", "local_return", "local_store", "local_loop",
    "continue_binding", "break_local",
]


def check_diagnostic(source, compiler, tmp_path, *flags):
    local = tmp_path / source.name
    local.write_bytes(source.read_bytes())
    result = subprocess.run([compiler, *flags, "--silent", local.name], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 1
    assert result.stderr == local.name.encode() + b":" + source.with_suffix(".err").read_bytes()
    output = source.with_suffix(".txt")
    assert result.stdout == (output.read_bytes() if output.exists() else b"")


@pytest.mark.interpreter
@pytest.mark.parametrize("source", sorted(ERRORS.glob("*/*.nara")), ids=lambda p: p.stem)
def test_diagnostic(source, compiler, tmp_path):
    flags = ["--interpret"]
    if source.stem in {"float_arithmetic", "float_comparison", "integer_mismatch", "const_values"}:
        flags.append("--pedantic")
    check_diagnostic(source, compiler, tmp_path, *flags)


@pytest.mark.parametrize("target", [
    pytest.param("x86_64", marks=pytest.mark.native),
    pytest.param("wasm", marks=pytest.mark.wasm),
])
def test_binding_diagnostics(target, compiler, tmp_path):
    for name in BINDING_CASES:
        source = ERRORS / "typecheck" / f"{name}.nara"
        check_diagnostic(source, compiler, tmp_path, "--target", target, "-o", "program")
        assert not (tmp_path / "program").exists()


@pytest.mark.interpreter
def test_missing_input(compiler, tmp_path):
    result = subprocess.run([compiler, "--interpret", "--silent", "missing.nara"], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 1
    assert result.stdout == b""
    assert result.stderr == b"missing.nara: error: cannot open input\n"


@pytest.mark.native
@pytest.mark.parametrize("name", [
    "float_remainder", "function_arguments", "return_types", "let_underflow",
    "struct_owner", "bad_branch", "bad_loop", "syscall_number",
    "break_stack", "continue_stack", "functype_mismatch", "functype_arguments",
    "for_range", "for_body",
    *BINDING_CASES,
])
def test_unsafe_skips_validation(name, compiler, tmp_path):
    source = ERRORS / "typecheck" / f"{name}.nara"
    subprocess.run([compiler, "-s", "--unsafe", "-o", "program", source],
                   cwd=tmp_path, check=True, timeout=10)


@pytest.mark.native
@pytest.mark.parametrize("name", [
    "undefined", "opaque_read", "struct_unknown_field", "zero_size", "break_outside", "continue_outside",
    "call_opaque", "functype_arithmetic",
])
def test_unsafe_requires_lowering(name, compiler, tmp_path):
    source = ERRORS / "typecheck" / f"{name}.nara"
    result = subprocess.run([compiler, "-s", "--unsafe", "-o", "program", source],
                            cwd=tmp_path, capture_output=True, timeout=10)
    assert result.returncode == 1
    assert result.stderr == str(source).encode() + b":" + source.with_suffix(".err").read_bytes()
    assert not list(tmp_path.iterdir())


@pytest.mark.native
def test_first_error_before_unresolved_name(compiler, tmp_path):
    source = tmp_path / "errors.nara"
    source.write_text("1 2.0 + missing\n")
    for flags, error in [
        (["-p"], b"1:7: type error: arithmetic operator + type mismatch"),
        ([], b"1:9: type error: undefined symbol or function: missing"),
        (["--unsafe"], b"1:9: type error: undefined symbol or function: missing"),
    ]:
        result = subprocess.run([compiler, "-s", *flags, source.name], cwd=tmp_path,
                                capture_output=True, timeout=10)
        assert result.returncode == 1
        assert result.stderr.startswith(b"errors.nara:" + error)


@pytest.mark.interpreter
@pytest.mark.parametrize("use, error", [
    ("""func f0 : in LIMIT __builtin_print_int__ end
func f1 : in total ?? __builtin_print_int__ end
func f2 : in helper end
func f3 : in 0 Node.value end
func f4 : in 0 Node.get end
func f5 : in 0 Box.peek end
func f6 : in impl::f end""", """main.nara:2:14: type error: undefined symbol or function: LIMIT
main.nara:3:14: type error: undefined symbol or function: total
main.nara:4:14: type error: undefined symbol or function: helper
main.nara:5:16: type error: undefined symbol or function: Node.value
main.nara:6:16: type error: undefined symbol or function: Node.get
main.nara:7:16: type error: unknown field or function: Box.peek
main.nara:8:14: type error: undefined symbol or function: impl::f
7 errors"""),
    ("const SIZE LIMIT", "main.nara:2:12: error: not an earlier constant: LIMIT"),
    ("var node Node", "main.nara:2:10: error: unknown type: Node"),
    ("var x Num", "main.nara:2:7: error: unknown type: Num"),
    ("var box Box\nprivate struct Box in v char end",
     "main.nara:3:16: error: private type must come before its first use: Box"),
], ids=["names", "const", "struct", "typealias", "type_order"])
def test_private_names(use, error, compiler, tmp_path):
    (tmp_path / "library.nara").write_text("""private const LIMIT 5
private var total int64
private typealias Num int16
private struct Node in value Num end
private func helper : in end
private namespace impl in
    func f : in end
end
func Node.get ptr@Node : in drop end
struct Box in v int64 end
private func Box.peek ptr@Box : in drop end
""")
    (tmp_path / "main.nara").write_text(f'include "library.nara"\n{use}\n')
    result = subprocess.run([compiler, "--interpret", "--silent", "main.nara"], cwd=tmp_path,
                            capture_output=True, timeout=10, text=True)
    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr == error + "\n"
