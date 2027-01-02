# Nara

Nara is a statically typed, [concatenative](https://concatenative.org/wiki/view/Concatenative%20language) language for Linux x86-64 and WebAssembly (WASI). The compiler and interpreter are written in Nara. Native executables have no C runtime dependency.

```nara
include "stdio.nara"

func square int64 : int64 in dup * end

3 square 4 square + println   ; 25
```

Read the last line left to right. Each call to `square` takes an integer off the stack and leaves its square. By the time you reach `+`, the stack holds `9 16`.

[Try it in the playground](https://omyyys.github.io/nara-playground/) · [Examples](examples/) · [Language tour](#nara-basics) · [Standard library](#standard-library) · [Development](#development)

## Build the compiler

On Linux x86-64 you'll need GNU Make 4.3 or later, NASM and GNU binutils.

```sh
git clone https://github.com/omyyys/nara.git
cd nara
make
./nara -r examples/rule110.nara
```

On a fresh checkout, `make` builds `./nara` from the included [bootstrap seed](bootstrap/linux-x86_64.asm). If you're updating an existing checkout, use `build/stage2` to try the latest changes or `make install` to update `./nara`.

## Run a program

```sh
./nara -o build/mandelbrot examples/mandelbrot.nara
./build/mandelbrot

./nara --interpret examples/pi.nara -- 100
./nara --target wasm -r examples/rule110.nara
```

By default the executable goes next to the source file. In interpreter mode, pass program arguments after `--`. The Wasm target needs `wat2wasm` to build and Wasmtime to run.

### Command-line options

| Option | Effect |
| --- | --- |
| `-r`, `--run` | Run the compiled program. |
| `-o FILE`, `--output FILE` | Set the output path. |
| `--target TARGET` | Compile for `x86_64` (default) or `wasm`. |
| `--interpret` | Run the source directly. |
| `-p`, `--pedantic` | Require matching numeric types in [arithmetic and comparisons](#numbers-and-promotion). |
| `-s`, `--silent` | Hide status messages. Warnings still appear. |
| `--keep-asm` | Keep the generated `.asm` or `.wat` file. |
| `--unsafe` | Skip type validation when compiling. |

`--interpret` works with `-p` and `-s`. It doesn't accept `--target`, `--output`, `--run` or `--unsafe`.

### Try expressions with narai

Run `make narai`, then `./narai`. The REPL keeps your stack and definitions between submissions. A failed submission leaves the previous session intact.

```text
narai> func square int64 : int64 in dup * end
narai> 5 square
narai> :stack
  0  int64  25  <- top
narai> :type 2.0 /
[float64]
narai> :info square
func square [int64] : [int64]
```

Use `:type` to check an expression without running it. While editing a file, use `:load FILE` and `:reload` to run it in a fresh session. See `:help` for the other commands.

Use `:begin` and `:end` for multiline input, or `:cancel` to discard it. `:clear` empties the stack, `:reset` starts a fresh session and `:quit` exits.

For programs that read stdin or open files at runtime, use `./nara --interpret`. The REPL reserves stdin for the prompt and restricts system calls.

## Nara basics

A program runs from the top level. Function signatures describe the stack before and after a call, with the top on the right. You can leave arguments on the stack or give them names.

```nara
include "stdio.nara"

func area width int64 height int64 : int64 in
    width height *
end

3 4 area println   ; 12
```

`let` binds values in the same order, so `3 4 let width height` gives you the same two names. Use another `let` to rebind a name.

You can mix named and unnamed arguments. Put the unnamed ones first, as in `func scale int64 factor int64 : int64 in factor * end`. The first argument stays on the stack.

| Word | Stack effect |
| --- | --- |
| `dup` | `a : a a` |
| `drop` | `a :` |
| `swap` | `a b : b a` |
| `over` | `a b : a b a` |
| `reach` | `a b c : b c a` |

### Numbers and promotion

Integer literals default to `int64`. Cast them with a type name, as in `255 uint8`. Signed and unsigned integers come in 8, 16, 32 and 64 bits.

```nara
include "stdio.nara"

3.4 34 + println            ; 37.4000000000
10 uint16 54 + println      ; 64, with a warning
255 uint8 1 uint8 + println ; 0
255 uint8 1 + println       ; 256, with a warning
```

The last two lines differ by a single cast. With two `uint8` operands the sum wraps to zero. Leave the `1` as an `int64` and the addition happens at 64 bits. To get `256` without a warning, widen the first operand explicitly with `255 uint8 int64 1 +`.

- With one `float64` operand, Nara converts the integer to `float64` silently. Large integers can lose precision. This also affects division, so `7 2 /` gives `3` and `7 2.0 /` gives `3.5`.
- With two different integer types, Nara warns and picks the smallest integer type that covers both ranges. For example, `int32` and `uint32` promote to `int64`. Mixing `uint64` with any signed integer requires an explicit cast.
- **`--pedantic` (`-p`)** rejects both kinds of implicit conversion.

These rules apply to `+`, `-`, `*`, `/`, integer remainder (`%`) and numeric comparisons. Integer addition, subtraction and multiplication wrap at the result width. Comparisons return a `bool` (an alias for `uint8`).

Promotion doesn't apply to bitwise operations, pointer arithmetic, function arguments, return values or stores.

### Operators and casts

| Operation | Words |
| --- | --- |
| Comparison | `=`, `!=`, `<`, `<=`, `>`, `>=` |
| Logic | `!`, `&&`, `\|\|` |
| Bitwise | `&`, `\|`, `^`, `~` |
| Shift | `<<`, `>>` |

Leave a space before a comparison operator. In `x y <=`, Nara compares the two values. In `x y<=`, it looks up a word named `y<=`.

For shifts, the count can be an `int64` or the same type as the value. Right shifts preserve the sign of signed integers.

```nara
include "stdio.nara"

0xff uint8 4 >> println       ; 15
-4 int16 1 >> println         ; -2
3.75 int64 uint8 println      ; 3
'A' int64 println             ; 65
```

`char` is a distinct one-byte type. To convert a pointer or a `float64` to a smaller integer, go through `int64`. The explicit `float64` cast also takes an `int64`, so use `n int64 float64` for an `int32` value.

### Compiler intrinsics

These work without an `include`:

| Word | Effect |
| --- | --- |
| `__builtin_popcount__` | Count set bits. |
| `__builtin_clz__` | Count leading zeros. |
| `__builtin_ctz__` | Count trailing zeros. |
| `__builtin_print_int__` | Print a decimal integer and a newline. |

### Control flow

Branches must leave the same stack types. A loop body must preserve the stack types it started with, which makes a running total easy to write.

```nara
include "stdio.nara"

0 for [ 10 20 30 ] x do x + end println   ; 60

5 let n
while n 0 > do
    if n 2 % 0 = then n println end
    n 1 - let n
end
```

`if` and `while` consume the condition at `then` and `do`. Zero is false. Use `elif` for another condition and `else` for the fallback.

An array literal needs at least one element, all of the same type. It pushes a pointer and a count. The two values after `for` determine what you iterate over.

| Loop | Iteration |
| --- | --- |
| `for 0 n i do` | Integers from zero up to, but excluding, `n` |
| `for xs n x do` | The first `n` values in `xs` |
| `for xs xs n + p do` | Pointers to those elements, useful for updating them in place |

Keep the `for` header on one line. Both loop forms support `break` and `continue`. See [Rule 110](examples/rule110.nara) for a complete example.

### Bindings and memory

Use `var` for a single object and `declare` for a fixed-size array. Both give you a pointer. Load with `??` and store with `!!`.

```nara
include "stdio.nara"

const SIZE 4
declare samples int32 SIZE

samples 1 + 42 int32 !!
samples 1 + ?? println          ; 42
samples 1 + samples - println   ; 4
```

Adding an integer to a pointer counts elements. Subtracting two pointers gives a distance in bytes. The prelude also provides `samples 1 at??` and `samples 1 42 int32 at!!` for indexed access.

`const` evaluates a single line at compile time. You can use earlier constants, casts and `sizeof@T` in the expression. For instance, `const BYTES SIZE sizeof@int32 *` gives the size of the array above in bytes.

Storage declared inside a function belongs to that call, so you can't return a pointer to a local array.

For a buffer that needs to outlive the call, include [malloc.nara](std/malloc.nara). The expression `n sizeof@int64 * malloc ptr@int64 let xs` allocates room for `n` integers and casts the opaque `ptr@any` result to a typed pointer. Check for `NULL` before using it and call `xs free` when you're done. See [allocator.nara](tests/shared/allocator.nara) for examples.

### Structs

Pass structs by pointer. A field name such as `Point.x` gives you a pointer to the field. A function such as `Point.move` takes its arguments explicitly.

```nara
include "stdio.nara"

struct Point in
    x int64
    y int64
end

func Point.move p ptr@Point dx int64 dy int64 : in
    p Point.x dup ?? dx + !!
    p Point.y dup ?? dy + !!
end

var p Point
p Point.x 3 !!
p Point.y 4 !!
p 10 20 Point.move
p Point.x ?? println   ; 13
```

`sizeof@Point` gives the size in bytes, including padding. A field can hold another struct inline. For recursive types, use a pointer, as in `struct Node in value int64 next ptr@Node end`.

### Type aliases

`typealias Vec Point` gives `Point` another name. You can write `var v Vec` and call `v 10 20 Vec.move`. Define the function under the original name, `Point.move`.

Aliases are interchangeable with their underlying types. For instance, `typealias Count uint8` lets you write `42 Count`, but `Count` and `uint8` can't distinguish two overloads.

### Generics and overloading

Use `@` for type parameters. Nara usually infers them from the arguments.

```nara
include "stdio.nara"

func max@T a T b T : T in
    if a b > then a else b end
end

3 9 max println
1.5 2.5 max@float64 println
```

Structs use the same syntax. For example, [`Array@T`](std/array.nara) becomes `Array@int64` for an array of integers.

If a type appears only in the result, supply it at the call site. For example, call `func zero@T : T in 0 T end` with `zero@int32`. You can also use `T` in `ptr@T` and `sizeof@T`.

For a struct like `Pair@A@B`, put `A` and `B` first in the type parameters of its functions. See [generic structs](tests/shared/generic_structs.nara) for examples.

You can overload a function by changing its input types while keeping the same number of arguments. That's how [`print`](std/stdio.nara) handles different types. See [overloads.nara](tests/shared/overloads.nara) for a custom printer.

Nara prefers an exact match, then a matching generic struct overload, then a compatible pointer type such as `ptr@any`. If two candidates tie, a cast can settle it. For example, use `NULL ptr@char` to select a string overload over one taking `ptr@int64`.

### Function pointers

```nara
include "stdio.nara"

functype Unary int64 : int64 end

func square int64 : int64 in dup * end
func twice x int64 f ptr@Unary : int64 in x f () f () end

3 Unary.square twice println   ; 81
```

`Unary.square` takes the address of `square` and checks its signature. Keep the space in `f ()` when calling it. Nara reads `f()` as one name. See [map_filter.nara](examples/map_filter.nara) for callbacks on arrays.

Function pointers capture no bindings. Pass any extra state as an argument. If a field holds a function pointer, load it before calling it, as in [function_pointers.nara](tests/shared/function_pointers.nara).

Casting through `ptr@any` bypasses signature checks. Native calls through a null or mismatched function pointer are unchecked.

### Includes and namespaces

`include "file.nara"` searches the including file's directory first, then [std/](std/) beside the compiler. Each file loads once. Use `private` for declarations local to a file and `namespace` to group related names.

```nara
include "stdio.nara"

namespace distance in
    private const METRES_PER_KM 1000

    func metres int64 : int64 in METRES_PER_KM * end
end

5 distance::metres println   ; 5000
```

You can reopen a namespace in another file. Keep `include` and top-level executable code outside the namespace, and define struct functions in the same namespace as their struct.

A private name is visible throughout its file, including inside public functions. Mark a whole namespace `private` to keep all its members local to the file. See [counter.nara](tests/shared/includes/counter.nara) for a small example.

## Standard library

Start with `include "stdio.nara"` for `print`, `println`, `eprintln` and file I/O. It also brings in the prelude and string helpers. A `string` is a null-terminated `ptr@char`. To print its address, cast it to `ptr@any`.

| Area | Modules |
| --- | --- |
| Basics | [prelude](std/prelude.nara), [string](std/string.nara), [assert](std/assert.nara) |
| I/O and system calls | [stdio](std/stdio.nara), [terminal](std/terminal.nara), [linux](std/linux.nara), [net](std/net.nara) |
| Memory and collections | [malloc](std/malloc.nara), [buffer](std/buffer.nara), [array](std/array.nara), [set](std/set.nara) |
| Numbers | [math](std/math.nara), [random](std/random.nara) |
| Extras | [bigint](std/extras/bigint.nara), [complex](std/extras/complex.nara), [decimal](std/extras/decimal.nara), [linalg](std/extras/linalg.nara) |

Use the `extras/` prefix when including those modules. [Mandelbrot](examples/mandelbrot.nara) uses `extras/complex.nara` and [π](examples/pi.nara) uses `extras/decimal.nara`.

### Printing and reading input

| Destination | Without a newline | With a newline |
| --- | --- | --- |
| Standard output | `value print` | `value println` |
| Standard error | `value eprint` | `value eprintln` |
| File descriptor | `fd value fprint` | `fd value fprintln` |

`getchar` reads one byte from stdin. For a line of input, pass `gets` a buffer and its capacity, including space for the terminating null byte.

```nara
include "stdio.nara"

const CAPACITY 64
declare line char CAPACITY

line CAPACITY gets
line try_stoi let n ok
if ok then n 2 * println else "Expected an integer" eprintln end
```

`try_stoi` returns `0 false` on malformed input or overflow. Use `stoi` if you'd prefer the program to exit with a diagnostic.

`gets` discards the rest of a truncated line. To read it in chunks, use `fd line CAPACITY fgets`. It leaves the number of bytes read on the stack, excluding the newline.

### Assertions and system calls

[assert.nara](std/assert.nara) provides `assert` and `assert_msg`. Both exit with status 1 on failure and stay active with `--unsafe`. Use `n 0 > assert` for a simple check or `n 0 > "expected a positive count" assert_msg` for a diagnostic.

[linux.nara](std/linux.nara) provides typed wrappers such as `sys_write`. For a raw call, push the syscall number and its arguments, then use `__syscall0__` through `__syscall6__` according to the argument count. The interpreter and Wasm support a subset of Linux calls and return `-38` (`-ENOSYS`) for unsupported calls.

## Development

```sh
python3 -m pip install -r requirements-dev.txt
make verify test
```

The tests use `build/stage2`. Run a subset with `python3 -m pytest -k promotions` or select a backend with `-m native`, `-m interpreter` or `-m wasm`. Browse [shared programs](tests/shared/), [diagnostics](tests/errors/) and [REPL sessions](tests/repl/) for more language examples.

| Command | Purpose |
| --- | --- |
| `make verify` | Check that successive compiler builds produce identical assembly. |
| `make install` | Verify and replace the local `./nara`. |
| `make rollback` | Restore the previous compiler. |
| `make bench` | Compare `./nara` and `build/stage2` on the [benchmarks](benchmarks/programs/). |
| `make wasm` | Build the interpreter for the [playground](https://github.com/omyyys/nara-playground). |

For Vim syntax highlighting, source [editor/nara.vim](editor/nara.vim).

### Tests and benchmarks

Pair each shared `.nara` program with its expected stdout in a `.txt` file. Put warnings in a matching `.err` file, as in [promotions.err](tests/shared/promotions.err). For a REPL test, pair the `.in` commands with a `.txt` transcript.

`python3 -m pytest --update-golden` regenerates shared `.txt` files from interpreter output. Review the diff before committing.

To compare specific builds or time a few programs, run either command from the repository root.

```sh
make bench OLD=build/previous NEW=./nara
python3 benchmarks/compare.py ./nara build/stage2 sort strings --rounds 3
```

### Refresh the bootstrap seed

Refresh the seed before using new syntax in the compiler or its dependencies.

```sh
make verify test &&
    cp build/stage3.asm bootstrap/linux-x86_64.asm &&
    make bootstrap &&
    make verify test
```

## Written in Nara

- [Nara compiler and interpreter](src/)
- [gfx-nara](https://github.com/omyyys/gfx-nara), a 2D graphics library
- [slon](https://github.com/omyyys/slon), a chess engine
