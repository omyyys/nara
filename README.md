# Nara

Nara is a statically typed, [concatenative](https://concatenative.org/wiki/view/Concatenative%20language) language for Linux x86-64 and WebAssembly (WASI). The compiler and interpreter are written in Nara. Native executables have no C runtime dependency.

Try Nara in the web: [Playground](https://omyyys.github.io/nara-playground/) · [Playground source](https://github.com/omyyys/nara-playground)

Nara uses postfix notation and a typed data stack. Function signatures declare stack effects. For example, `func square int64 : int64` consumes one `int64` and returns one `int64`.

## Contents

| Topic | Sections |
| --- | --- |
| Getting started | [Build the compiler](#build-the-compiler) · [Run a program](#run-a-program) · [Interactive Nara with narai](#try-expressions-with-narai) · [Command-line options](#command-line-options) · [Vim](#vim) |
| Language basics | [First program](#nara-basics) · [Values, types, and operators](#values-types-and-operators) · [Compiler intrinsics](#compiler-intrinsics) · [Bindings and memory](#bindings-and-memory) · [Constants](#constants) |
| Types and functions | [Structs](#structs) · [Type aliases](#type-aliases) · [Functions and control flow](#functions-and-control-flow) · [Function overloading](#function-overloading) · [Struct functions](#struct-functions) · [Function pointers](#function-pointers) · [Generics](#generics) |
| Scope and visibility | [Namespaces](#namespaces) · [Includes and definitions](#includes-and-definitions) · [Private declarations](#private-declarations) |
| Standard library | [Overview](#standard-library) · [Printing values](#printing-values) · [Linux system calls](#linux-system-calls) · [Assertions](#assertions) · [Integer conversion](#integer-conversion) · [Reading input](#reading-input) · [Extras](#extras) |
| Development | [Tests](#tests) · [Benchmarks](#benchmarks) · [Refresh the bootstrap seed](#refresh-the-bootstrap-seed) |
| Projects | [Written in Nara](#written-in-nara) |

## Build the compiler

Building on Linux x86-64 requires GNU Make 4.3 or later, NASM, and GNU binutils (`ld`). The repository includes a [bootstrap seed](bootstrap/linux-x86_64.asm).

```sh
git clone https://github.com/omyyys/nara.git
cd nara
make
```

On a fresh checkout, `make` builds `./nara` from the seed. Every build uses `./nara` to compile [the current source](src/nara.nara) into `build/stage2`. Test compiler changes with `build/stage2` before running `make install`.

| Command | Effect |
| --- | --- |
| `make narai` | Build the [interactive interpreter](#try-expressions-with-narai) as `./narai`. |
| `make verify` | Rebuild the compiler with `build/stage2` and compare the generated assembly across builds. |
| `make bench` | [Benchmark](#benchmarks) programs built with `./nara` and `build/stage2`. |
| `make install` | Verify the build and replace `./nara` with `build/stage2`. |
| `make rollback` | Restore the previous compiler from `build/previous` if available. |
| `make bootstrap` | Rebuild `./nara` from the assembly seed and save any existing compiler as `build/previous`. |
| `make wasm` | Build the interpreter used by the [playground](https://github.com/omyyys/nara-playground) as `build/nara.wasm`. |

## Run a program

Compile and run the [bindings example](tests/shared/let.nara) from the repository root. By default, Nara writes the executable beside the source file. Use `-o` to specify a different path.

```sh
./nara -o build/let tests/shared/let.nara
./build/let
```

Use `--run` to execute the program immediately after compilation.

```sh
./nara --run --output build/let tests/shared/let.nara
```

Use `--interpret` to run the source directly. The interpreter reports runtime errors with source locations and writes no build artifacts.

```sh
./nara --interpret tests/shared/let.nara
```

### Command-line options

| Option | Effect |
| --- | --- |
| `--target TARGET` | Select `x86_64` (default) or `wasm` (WebAssembly with WASI). The Wasm target uses `wat2wasm` to assemble and Wasmtime for `--run`. |
| `-o FILE`, `--output FILE` | Write the executable to `FILE`. The parent directory must exist. |
| `-r`, `--run` | Run the generated executable after compilation. |
| `-s`, `--silent` | Suppress compiler and interpreter status messages. |
| `--keep-asm` | Retain the generated `.asm` or `.wat` file. |
| `--interpret` | Run the program in the interpreter. |
| `--unsafe` | Skip type validation when compiling for either target. Some checks, including those for dereferencing opaque pointers, still apply. |

Pass one source file per invocation. In interpreter mode, separate program arguments with `--`, as in `./nara --interpret program.nara -- one two`. The interpreter rejects `--target`, `--output`, `--run`, and `--unsafe`.

See [examples/](examples/) for complete programs and [tests/shared/](tests/shared/) for individual language features.

### Try expressions with narai

`narai` provides an interactive Nara session. It reserves stdin for the prompt and restricts system calls. Use `./nara --interpret` for programs that read stdin or access files at runtime.

```sh
make narai
./narai
```

Each submission starts with the previous stack, bindings, and definitions. A failed submission leaves that state intact. `:stack` (`:s`) lists values and types from the top down.

```text
narai> include "stdio.nara"
narai> 10 20
narai> +
narai> 0 /
<narai>:1:3: runtime error: division by zero
narai> :stack
  0  int64  30  <- top
narai> 3 / println
10
```

`:type EXPR` shows the resulting stack types without executing the expression. `:info NAME` displays a function signature, struct layout, or the type of a binding or constant. For an [overloaded function](#function-overloading), it lists all visible signatures. Explicit type arguments filter the list to signatures that accept them.

```text
narai> func square int64 : int64 in dup * end
narai> :info square
func square [int64] : [int64]
narai> 5
narai> :type square
[int64]
narai> square println
25
```

| Command | Effect |
| --- | --- |
| `:begin` | Start a multiline submission. Finish with `:end` or discard it with `:cancel`. |
| `:clear` | Empty the stack, preserving bindings and definitions. |
| `:reset` | Start a fresh session and forget the loaded file. |
| `:help`, `:h` | List commands. |
| `:quit`, `:q` | Exit the interpreter. |

#### Load and reload a file

Use `:load FILE` (`:l FILE`) to run a source file in a fresh session. After editing the file or any of its dependencies, use `:reload` (`:r`) to read them again. For example, save the `square` definition above in `maths.nara`.

```text
narai> :load maths.nara
Loaded maths.nara
narai> include "stdio.nara"
narai> 7 square println
49
narai> :reload
Loaded maths.nara
```

Both commands execute top-level code. A successful load replaces the stack, bindings, definitions, and allocated memory. Command history survives the load. Use the up and down arrows to recall earlier submissions.

On error or Ctrl-C, the previous session remains active and `:reload` still targets the last successful load. Output already written remains visible.

Use `include "maths.nara"` to extend the current session. Nara includes each file once per session. Use `:reload` to pick up changes to a loaded program’s dependencies.

### Vim

From the repository root, run `:source editor/nara.vim` in Vim to enable [syntax highlighting](editor/nara.vim) for the current buffer. For automatic highlighting, copy the file to `~/.vim/syntax/nara.vim` and add the following to `~/.vimrc`.

```vim
syntax enable
autocmd BufRead,BufNewFile *.nara setfiletype nara
```

## Nara basics

A Nara program runs from the top level. This example defines `square` and prints `25`.

```nara
include "stdio.nara"

func square int64 : int64 in
    dup *
end

5 square println
```

Read expressions left to right. In `5 square println`, the literal pushes an `int64`, `square` replaces it with its square, and [`println`](#printing-values) consumes the result and writes it followed by a newline. Whitespace separates tokens. A semicolon starts a line comment.

### Values, types, and operators

Decimal and hexadecimal integer literals default to `int64`. The declared type determines the storage width in memory.

| Bytes | Signed | Unsigned |
| --- | --- | --- |
| 1 | `int8` | `uint8` |
| 2 | `int16` | `uint16` |
| 4 | `int32` | `uint32` |
| 8 | `int64` | `uint64` |

Casts are postfix, as in `255 uint8`. Integer arithmetic and comparisons require matching operand types. Addition, subtraction, and multiplication wrap at the operand width.

```nara
include "stdio.nara"

255 uint8 int8 println        ; -1
255 uint8 1 uint8 + println   ; 0
255 uint8 int64 1 + println   ; 256
-1 uint32 println             ; 4294967295
```

| Operators | Operand types |
| --- | --- |
| `+`, `-`, `*`, `/` | Integers and `float64` |
| `=`, `!=`, `<`, `<=`, `>`, `>=` | Integers and `float64` |
| `%`, `&`, `\|`, `^`, `~`, `<<`, `>>` | Integers |

Shift counts accept `int64` or the type of the shifted value.

Comparisons and logical operators (`!`, `&&`, `||`) return `0` or `1` as a `uint8`. [The prelude](std/prelude.nara) defines `bool` as an alias for `uint8` and provides the constants `false` (`0`) and `true` (`1`). A stored `bool` occupies one byte. Cast the result to `int64` before adding it to an `int64` counter.

```nara
include "stdio.nara"

sizeof@bool println       ; 1
41 2 3 < int64 + println  ; 42
```

`char` is a distinct one-byte type. String literals evaluate to `ptr@char` and include a trailing null byte. The prelude defines `string` as an alias for `ptr@char` and provides `NULL`.

Pointer types nest, as in `ptr@ptr@char`. Cast an opaque `ptr@any` to a concrete pointer type before dereferencing it. Conversions from pointers or `float64` to smaller integers require an intermediate `int64` cast.

Stack effects below use the rightmost position for the top of the stack.

| Word | Stack effect |
| --- | --- |
| `dup` | `a : a a` |
| `drop` | `a :` |
| `swap` | `a b : b a` |
| `over` | `a b : a b a` |
| `reach` | `a b c : b c a` |

### Compiler intrinsics

| Intrinsic | Stack effect | Result |
| --- | --- | --- |
| `__builtin_print_int__` | `integer :` | Write a decimal integer followed by a newline to stdout |
| `__builtin_popcount__` | `integer : int64` | Number of set bits |
| `__builtin_ctz__` | `integer : int64` | Trailing zeros, or the operand width for zero |
| `__builtin_clz__` | `integer : int64` | Leading zeros, or the operand width for zero |

### Bindings and memory

`let` consumes values in declaration order. In `5 6 let x y`, `x` binds to `5` and `y` to `6`. A subsequent `let` can rebind either name.

```nara
include "stdio.nara"

5 6 let x y
x y + println       ; 11

10 let x
x println           ; 10
```

`var name T` reserves a single object. `declare name T count` reserves an array. Both names evaluate to `ptr@T`. The count must be a positive compile-time integer expression and supports [constants](#constants) and the operators `+`, `-`, `*`, and `/`.

`ptr ??` loads a value and `ptr value !!` stores one. Pointer addition uses element offsets. Pointer subtraction returns a byte distance.

```nara
include "stdio.nara"

declare fds int32 2
fds 1 + -1 int32 !!
fds 1 + ?? println      ; -1
fds 1 + fds - println   ; 4
sizeof@int32 println    ; 4
```

`sizeof@T` gives the size of `T` in bytes. [The prelude](std/prelude.nara) provides `at??` and `at!!` for indexed loads and stores. Both infer the element type from the pointer.

```nara
include "stdio.nara"

declare numbers int64 4
numbers 0 42 at!!
numbers 0 at?? println      ; 42
```

Array literals require at least one element and a common element type. They push a pointer followed by the element count. An array literal inside a function has local storage, so its pointer cannot escape the function.

```nara
include "stdio.nara"

[ 10 20 30 ] let xs n
xs 2 at?? println      ; 30
n println              ; 3
```

### Constants

`const` defines a typed compile-time value at the top level. The expression must fit on the declaration line.

```nara
include "stdio.nara"

const WIDTH 8
const HEIGHT WIDTH 2 /
const RATIO WIDTH float64 HEIGHT float64 /
const NEWLINE '\n'
const GREETING "hello"

declare cells int64 WIDTH HEIGHT *

HEIGHT println     ; 4
RATIO println      ; 2.0000000000
GREETING println   ; hello
```

Constant expressions accept literals, earlier constants, operators, casts, and `sizeof@T`. String constants require a single literal. Type checking applies even with `--unsafe`.

Functions and top-level code can reference constants declared later. Local bindings, parameters, and loop variables can shadow a constant. Top-level `let`, `var`, and `declare` cannot reuse its name.

### Structs

Define structs at the top level. Field access yields a pointer to the field.

```nara
include "stdio.nara"

struct Point in
    x int64
    y int64
end

var p Point
p Point.x 10 !!
p Point.y 20 !!
p Point.x ?? p Point.y ?? + println   ; 30
sizeof@Point println                  ; 16
```

`Point.x` has the stack effect `ptr@Point : ptr@int64`. Pass structs by pointer. Whole structs cannot be loaded onto the stack.

`sizeof@Point` includes alignment padding. Fields can contain inline structs. Recursive fields require indirection, as in `struct Node in value int64 next ptr@Node end`.

### Type aliases

Declare `typealias` at the top level before first use. An alias is interchangeable with its underlying type.

```nara
include "stdio.nara"

typealias Count uint8
typealias Counts ptr@Count

300 Count println         ; 44
sizeof@Counts println     ; 8
```

### Functions and control flow

Function signatures use `inputs : outputs` in stack order. Either side can be empty. Call a function by writing its name after its arguments.

```nara
include "stdio.nara"

func add_three int64 : int64 in
    3 +
end

func greet : in
    "Hello" println
end

5 add_three println
greet
```

Named parameters use `name type`. They bind arguments on entry, equivalent to an initial `let`.

```nara
include "stdio.nara"

func rectangle_area width int64 height int64 : int64 in
    width height *
end

func scale int64 factor int64 : int64 in
    factor *
end

3 4 rectangle_area println   ; 12
5 6 scale println            ; 30
```

Unnamed inputs stay on the stack and must precede named parameters. Parameter names must be unique within the signature and cannot be keywords or types. Return types and `functype` signatures are positional.

Branches must agree on stack types at the join. Both `then` and `do` consume the condition, treating zero as false and any nonzero value as true.

```nara
include "stdio.nara"

10 let n

while n 0 > do
    n println
    n 1 - let n
end

if n 0 = then
    "Finished" println
else
    "Unexpected value" println
end
```

`break` and `continue` target the innermost loop. Both require the same stack types as at loop entry.

The types of the two operands in a `for` header determine the iteration mode.

| Values in `for a b x do` | `x` in each iteration |
| --- | --- |
| Two `int64` bounds | Integers in `[a, b)` |
| A `ptr@T` and an `int64` count | The first `b` elements of `a`, by value |
| Two `ptr@T` addresses | Element addresses in `[a, b)` |

```nara
include "stdio.nara"

for 0 3 i do i println end                ; 0, 1 and 2

[ 10 20 30 ] let xs n
for xs n x do x println end               ; 10, 20 and 30

for xs xs n + p do p p ?? 1 + !! end
0 for xs n x do x + end println           ; 63
```

Array literals supply the pointer and count directly, as in `for [ 10 20 30 ] x do`. Iterate over struct arrays by address.

```nara
include "stdio.nara"

struct Point in
    x int64
    y int64
end

declare points Point 3
for points points 3 + p do
    p Point.x 5 !!
end
points 2 + Point.x ?? println   ; 5
```

Keep the `for` header on one line. Both operands evaluate once. Empty ranges and nonpositive counts skip the body. Each iteration must preserve the stack types, which allows a running accumulator on the stack.

The loop variable shadows any outer binding for the duration of the body. Rebinding it with `let` does not change the iteration sequence. Use `while` for descending ranges or custom steps.

### Function overloading

Functions with the same name in the same scope must take the same number of inputs. Each overload needs a distinct sequence of input types. Parameter names and output types do not distinguish overloads. [Type aliases](#type-aliases) count as their underlying types.

```nara
include "stdio.nara"

func twice int64 : int64 in dup + end
func twice float64 : float64 in dup + end

21 twice println     ; 42
1.25 twice println   ; 2.5000000000
```

The compiler matches the input types on top of the stack in order of preference.

1. A concrete overload with exactly those input types.
2. A generic struct overload whose inputs match exactly after substitution.
3. A compatible concrete overload, such as one accepting `ptr@any`.

The first level with a match must have exactly one candidate. For example, if only `ptr@char` and `ptr@int64` overloads exist, passing `NULL` is ambiguous because its type is `ptr@any`.

A generic overload must take one pointer to a generic struct that supplies all the function’s type parameters directly and in declaration order, as in `ptr@Pair@A@B` for `func show@A@B`. All other inputs must be concrete. Renaming type parameters does not distinguish overloads.

```nara
include "stdio.nara"

struct Box@T in value T end

func print@T box ptr@Box@T : in
    '<' print box Box.value ?? print '>' print
end

func print ptr@Box@char : in drop "special" print end

var box Box@char
box Box.value 'x' !!
box println              ; special
box print@char '\n' print  ; <x>
```

Explicit type arguments restrict the call to generic overloads. Here `print@char` selects the generic box printer. When the compiler instantiates its body, it resolves the inner `print` on the stored value to the `char` overload.

### Struct functions

Qualify a struct function with the struct name. Its signature includes all arguments explicitly, including any struct pointer.

```nara
include "stdio.nara"

struct Point in
    x int64
    y int64
end

func Point.set x int64 y int64 p ptr@Point : in
    p Point.x x !!
    p Point.y y !!
end

func Point.sum p ptr@Point : int64 in
    p Point.x ?? p Point.y ?? +
end

var p Point
3 4 p Point.set
p Point.sum println   ; 7
```

The struct declaration can precede or follow its functions. Function and field names must be distinct. Define functions under the original struct name. Calls also accept aliases, so `typealias Vec Point` makes `Vec.sum` equivalent to `Point.sum`.

### Function pointers

Declare a function signature with `functype` at the top level. A pointer to a function with signature `Unary` has type `ptr@Unary`.

```nara
include "stdio.nara"

functype Unary int64 : int64 end

func square int64 : int64 in
    dup *
end

func twice x int64 f ptr@Unary : int64 in
    x f () f ()
end

3 Unary.square () println        ; 9
3 Unary.square twice println     ; 81
```

`Unary.square` takes the address of `square`. The call operator `()` consumes the pointer and passes the arguments below it on the stack. Whitespace matters here because `f()` is a single identifier.

Function pointers support binding, storage, and equality comparisons. Use `??` to load a pointer from a variable or field before calling it.

```nara
include "stdio.nara"

functype Unary int64 : int64 end

struct Shape in
    size int64
    area ptr@Unary
end

func square int64 : int64 in dup * end

var shape Shape
shape Shape.size 6 !!
shape Shape.area Unary.square !!

if shape Shape.area ?? NULL != then
    shape Shape.size ?? shape Shape.area ?? () println   ; 36
end
```

To reference an overloaded function, use a concrete function type. Its inputs select the overload, then the compiler checks the result types.

```nara
include "stdio.nara"

functype Writer string : end
"hello" Writer.print ()   ; writes hello without a newline
```

Taking a function’s address checks its signature. Calls accept any pointer for a `ptr@any` parameter and require exact output types. A `functype` is valid only behind a pointer. Function pointers cannot be dereferenced as data or used in pointer arithmetic.

Casting through `ptr@any` bypasses signature checks. Calling a null pointer or a function with the wrong input or output count raises `invalid function pointer` in the interpreter and traps on WebAssembly. Native calls are unchecked.

Function pointers capture no bindings. Pass context explicitly. Nara’s calling convention is incompatible with Linux signal handlers. See [map_filter.nara](examples/map_filter.nara) for callbacks with `Array.map`, `Array.filter`, and `Array.fold`.

### Generics

Append type parameters with `@` to declare generic functions, structs, and function types.

```nara
include "stdio.nara"

func max@T a T b T : T in
    if a b > then a else b end
end

struct Pair@A@B in
    left A
    right B
end

func swap_pair@A@B from ptr@Pair@A@B to ptr@Pair@B@A : in
    to Pair.left from Pair.right ?? !!
    to Pair.right from Pair.left ?? !!
end

3 9 max println               ; 9
-2.5 -7.5 max println         ; -2.5000000000
7 2 max@int64 println         ; 7

var p Pair@int64@float64
var q Pair@float64@int64
p Pair.left 5 !!
p q swap_pair
q Pair.right ?? println       ; 5
```

Nara infers type arguments from the stack. Supply explicit arguments when inference is ambiguous or a type appears only in the result. Within a generic body, type parameters work in casts (`0 T`), pointers (`ptr@T`), and size expressions (`sizeof@T`).

Nested types use prefix notation. In `Pair@Pair@char@int8@string`, the first field has type `Pair@char@int8` and the second has type `string`.

For a function with a single signature, a generic `functype` infers its arguments from that signature. For a generic function, specify its type arguments explicitly, as in `Mapper.negate@int64`.

```nara
include "stdio.nara"

functype Mapper@A@B A : B end

func apply@A@B A ptr@Mapper@A@B : B in () end

func half int64 : float64 in float64 2.0 / end

5 Mapper.half apply 2.5 = println   ; 1
```

Struct functions list the struct’s type parameters first, in declaration order, followed by any function-specific parameters. Parameter names can differ. A type alias supplies the struct arguments, leaving only the function arguments to specify or infer.

```nara
include "stdio.nara"

struct Pair@A@B in
    left A
    right B
end

func Pair.size@A@B : int64 in sizeof@Pair@A@B end

func Pair.left_as@A@B@T ptr@Pair@A@B : T in
    Pair.left ?? T
end

typealias Ints Pair@int64@int64

var p Ints
p Ints.left 300 !!
p Ints.left_as@uint8 println              ; 44
p Pair.left_as@int64@int64@uint8 println  ; 44
Ints.size println                         ; 16
Pair.size@char@int8 println               ; 2
```

Declare generic structs and function types before first use. A type parameter can represent a struct directly in a field. Elsewhere, use a pointer to the struct. Generic functions are checked on instantiation, with diagnostics at the failing operation and the call site. Each declaration supports up to eight type parameters.

### Namespaces

Qualify names with `::` to access declarations outside their namespace. Nested namespaces use the same syntax.

```nara
include "stdio.nara"

namespace geo in
    const SCALE 10

    struct Point in
        x int64
        y int64
    end

    func Point.set x int64 y int64 p ptr@Point : in
        p Point.x x SCALE * !!
        p Point.y y SCALE * !!
    end

    func size : int64 in sizeof@Point end

    namespace text in
        func describe : in "a point" println end
    end
end

func size : int64 in 1 end

var p geo::Point
3 4 p geo::Point.set
p geo::Point.y ?? println    ; 40
geo::size println            ; 16
size println                 ; 1
geo::text::describe          ; a point
```

Namespaces accept declarations, including nested namespaces, `var`, and `declare`. Keep executable top-level code and `include` directives outside namespaces. You can reopen a namespace across files, but each block must close in the file where it starts.

Unqualified names resolve from the innermost namespace outward to global scope. Declare names inside their namespace block. A qualified declaration such as `func geo::area` is invalid.

Struct functions belong in the same namespace as the struct. Declare outer types before referencing them inside a namespace. Once the namespace uses an outer type, it cannot introduce a local type of the same name.

Qualified names work in types, size expressions, and function references, as in `ptr@geo::Point`, `sizeof@geo::Point`, and `Unary.geo::square`. Use `typealias Point geo::Point` for a local shorthand.

### Includes and definitions

`include "file.nara"` inserts a source file at the point of inclusion. Nara resolves relative paths against the including file’s directory, then searches [std/](std/) beside the executable. Each resolved file is included once.

`define NAME replacement` expands a word into source text. Replacements can contain code and other definitions. Prefer [constants](#constants) for typed values.

```nara
include "stdio.nara"

define SIZE 8
define DOUBLE dup +

SIZE DOUBLE println   ; 16
```

Definitions apply to every subsequent occurrence of the word, including field names. Namespace boundaries do not limit expansion.

### Private declarations

`private` restricts visibility to the declaring file. Other files can reuse the same name.

```nara
; counter.nara
include "prelude.nara"

private const STEP 5
private var total int64

private func advance int64 : int64 in STEP + end

func count : int64 in
    total total ?? advance !!
    total ??
end
```

```nara
; main.nara
include "stdio.nara"
include "counter.nara"

const STEP 100

count println   ; 5
count println   ; 10
STEP println    ; 100
```

Place `private` on the same line as a top-level or namespace declaration. It applies to `func`, `const`, `struct`, `var`, `declare`, `typealias`, `functype`, `namespace`, and `define`. A private namespace makes its members private except for plain `define` directives.

A private declaration shadows an imported public declaration of the same name. A single file cannot declare that name both publicly and privately.

- Functions on private structs inherit their visibility. Public structs can have private functions such as `private func Point.reset`.
- Public functions, including generics, retain access to private names when called from another file.
- If another file already uses a type name, declare the private type before its first local use.
- Macro expansions resolve names at the use site. A public macro cannot expose a private declaration to another file.

## Standard library

[Include](#includes-and-definitions) library modules by filename. Dependencies load transitively, so `include "stdio.nara"` also provides `string.nara` and `prelude.nara`.

The `math`, `net`, `random`, and `terminal` modules use matching [namespaces](#namespaces). Struct operations use [qualified function names](#struct-functions) such as `Array.push`. Numeric limits and module constants include `i64::MIN`, `f64::MAX`, and `stdio::INT64_TEXT_SIZE`.

```nara
include "math.nara"
include "random.nara"

2.0 math::sqrt putf64           ; 1.4142135624
math::PI math::cos putf64       ; -1.0000000000

42 random::srand
1 6 random::randint let roll    ; from 1 to 6
```

| Module | Contents |
| --- | --- |
| [`linux.nara`](std/linux.nara) | Linux x86-64 system call numbers (`SYS_*`) and wrappers (`sys_*`). |
| [`prelude.nara`](std/prelude.nara) | Common aliases and constants, typed memory access, character predicates, process and time helpers. |
| [`string.nara`](std/string.nara) | Memory and string operations, character classes, case conversion, searching, copying, and integer conversion with `stoi`, `try_stoi`, and `itos`. |
| [`stdio.nara`](std/stdio.nara) | Character, line, and byte I/O, including [printing to stdout, stderr, and files](#printing-values). |
| [`terminal.nara`](std/terminal.nara) | Terminal modes, key input, cursor control, and window size. |
| [`assert.nara`](std/assert.nara) | Runtime checks with `assert` and `assert_msg`. |
| [`malloc.nara`](std/malloc.nara) | `malloc`, `calloc`, `realloc`, `free`, and heap inspection with `malloc_validate` and `malloc_stats`. |
| [`buffer.nara`](std/buffer.nara) | Growable byte buffers with a trailing null byte. |
| [`array.nara`](std/array.nara) | Growable typed arrays (`Array@T`) with bounds-checked access, `Array.items` for looping with `for`, `Array.map`, `Array.filter`, and `Array.fold`. Includes [array printing](#printing-values). |
| [`math.nara`](std/math.nara) | Mathematical constants and functions, including trigonometry, powers, and logarithms. |
| [`net.nara`](std/net.nara) | IPv4 addresses, byte order conversion, and TCP and UDP sockets. |
| [`random.nara`](std/random.nara) | Seeded pseudorandom integers and floating-point values. |
| [`extras/bigint.nara`](std/extras/bigint.nara) | Signed arbitrary-precision integers, decimal input and output, arithmetic, and comparisons. |
| [`extras/complex.nara`](std/extras/complex.nara) | Complex numbers, arithmetic, conjugates, magnitudes, and exponentials. |
| [`extras/decimal.nara`](std/extras/decimal.nara) | Signed arbitrary-precision decimals, exact addition, subtraction, and multiplication, plus division, square roots, and rounding to a chosen number of places. |
| [`extras/linalg.nara`](std/extras/linalg.nara) | Matrices, including products, determinants, inverses, linear systems, QR decomposition, and symmetric eigenvalues. |

### Printing values

Each call consumes its arguments and leaves no result on the stack. For a file descriptor, push the descriptor (`int64`) before the value.

| Destination | Without a newline | With a newline |
| --- | --- | --- |
| Standard output | `value print` | `value println` |
| Standard error | `value eprint` | `value eprintln` |
| File descriptor | `fd value fprint` | `fd value fprintln` |

```nara
include "stdio.nara"

"Answer: " print 42 println   ; Answer: 42
'A' print '!' println         ; A!
2.5 println                   ; 2.5000000000
-1 uint64 println             ; 18446744073709551615
"line " eprint 7 eprintln     ; line 7 on stderr
STDOUT "done" fprintln        ; done
```

| Input | Output |
| --- | --- |
| Signed and unsigned integers | Decimal, including the full `uint64` range |
| `bool` | Numeric, since `bool` aliases `uint8` (`false` is `0`, `true` is `1`) |
| `float64` | Ten fractional digits for finite values, or `inf`, `-inf`, `nan` |
| `char` | One byte |
| `string` (`ptr@char`) | Bytes up to the first null byte |
| `ptr@Array@T` with `array.nara` | Space-separated elements in brackets, or `[ ]` for an empty array |
| Other pointers | Hexadecimal address with a `0x` prefix, unless a more specific overload exists |

All six printers treat `ptr@char` as a null-terminated string. To print the address instead, cast the pointer to `ptr@any`, as in `text ptr@any println`.

`print` and `fprint` are [overloaded](#function-overloading). The other four functions infer `T` from the value. `println@T` calls `print`, while `fprintln@T`, `eprint@T`, and `eprintln@T` use `fprint`. The stderr functions supply `STDERR` as the descriptor.

`array.nara` defines `print@T` and `fprint@T` for `ptr@Array@T`. Each calls the corresponding printer for each element, so arrays of pointers to other arrays print recursively.

```nara
include "array.nara"

var xs Array@int64
xs [ 1 2 3 ] Array.append
xs println             ; [ 1 2 3 ]

var rows Array@ptr@Array@int64
rows xs Array.push
STDOUT rows fprintln   ; [ [ 1 2 3 ] ]

rows Array.free
xs Array.free
```

To format a struct for all destinations, define a global `fprint` overload for its pointer type and have `print` call it with `STDOUT`. 

```nara
include "stdio.nara"

struct Point in x int64 y int64 end

func fprint fd int64 p ptr@Point : in
    fd '(' fprint
    fd p Point.x ?? fprint
    fd ", " fprint
    fd p Point.y ?? fprint
    fd ')' fprint
end

func print ptr@Point : in STDOUT swap fprint end

var p Point
p Point.x 3 !!
p Point.y 4 !!
p println    ; (3, 4) on stdout
p eprintln   ; (3, 4) on stderr
```

### Linux system calls

Use a typed wrapper such as `sys_write` or pass a syscall number and its arguments to `__syscall0__` through `__syscall6__`. The built-ins return a raw `int64`. Wrappers may cast the result, as `sys_mmap` does for `ptr@any`.

Native support depends on the running kernel. The interpreter and WebAssembly support a subset of calls and return `-38` (`-ENOSYS`) for unsupported calls.

Match the Linux ABI with fixed-width fields. For example, `sys_poll` takes an array of these records.

```nara
include "stdio.nara"

struct PollFd in
    fd int32
    events int16
    revents int16
end

sizeof@PollFd println   ; 8
```

### Assertions

`assert` consumes a `bool`. `assert_msg` also consumes a message. On zero, both write `error: assertion failed` to stderr, append the optional message, and exit with status 1. Assertions remain active with `--unsafe`.

```nara
include "assert.nara"

2 3 + 5 = assert
42 let size
size 0 > "size must be positive" assert_msg
```

### Integer conversion

`try_stoi` returns an `int64` followed by a `bool` success flag. Malformed input and overflow return `0 false`. `stoi` reports conversion errors and exits.

```nara
include "stdio.nara"

"42" try_stoi let value ok
if ok then value println end
```

### Reading input

`getc` reads from a file descriptor and `getchar` reads from stdin. Both return `'\0'` on EOF or error.

`fd buf capacity fgets` reads one line into a null-terminated buffer. Capacity includes the terminator. The returned length excludes the newline. If the buffer fills, the unread portion remains available for the next call.

`buf capacity gets` reads from stdin, discards the remainder of a truncated line, and returns no value.

### Extras

Use the `extras/` prefix for modules under [std/extras/](std/extras/). The modules for `BigInt`, `Decimal`, `Complex`, and `Matrix` each provide `print` and `fprint` overloads, so you can use all six [printers](#printing-values).

#### Arbitrary-precision integers

`BigInt.parse` accepts decimal strings and `BigInt.set` accepts an `int64`. The arithmetic aliases `b+`, `b-`, `b*`, and `b/` take two operands and a destination, which can alias either operand. Comparisons (`b=`, `b!=`, `b<`, `b<=`, `b>`, `b>=`) return a boolean.

Use `BigInt.clear` for the digits of a local or global `BigInt` and `BigInt.free` for objects allocated by `BigInt.new`.

```nara
include "extras/bigint.nara"

var n BigInt
"99999999999999999999" n BigInt.parse
1 BigInt.new let one
n one n b+
if n one b> then n println end   ; 100000000000000000000
n BigInt.clear
one BigInt.free
```

#### Complex numbers

`Complex.set` updates an existing value. `Complex.new` allocates a value on the heap and returns `NULL` on failure. Release it with `free`.

```nara
include "extras/complex.nara"
include "assert.nara"

var z Complex
3.0 4.0 z Complex.set
z println   ; 3.0000000000 + 4.0000000000i
z Complex.abs 5.0 = "expected magnitude 5" assert_msg
```

#### Matrices

`Matrix.from_array` takes row-major data followed by the row and column counts. Functions with the `_new` suffix allocate their result. Other variants, such as `Matrix.mul`, write to a caller-supplied matrix. Release allocated matrices with `free`.

```nara
include "extras/linalg.nara"

[ 1.0 2.0 3.0 4.0 ] 2 2 Matrix.from_array let a
[ 5.0 6.0 ] 2 1 Matrix.from_array let b

a b Matrix.mul_new let product
product println   ; 17 and 39 on separate rows
product free
a free
b free
```

## Tests

The test suite uses `build/stage2`. Install the Python 3 dependencies and run the suite from the repository root.

```sh
python3 -m pip install -r requirements-dev.txt
make test
```

Select a backend with `python3 -m pytest -m native`, `-m interpreter`, or `-m wasm`. Filter by test name with `python3 -m pytest -k struct`.

| Fixture directory | Backends | Expected result |
| --- | --- | --- |
| `tests/shared/` | Native, interpreter, and Wasm when `wat2wasm` and Wasmtime are available | Exact stdout in a matching `.txt` file |
| `tests/errors/lexer/`, `tests/errors/parser/`, `tests/errors/typecheck/`, `tests/errors/runtime/` | Interpreter | Exact diagnostic in a matching `.err` file and optional stdout in a `.txt` file |
| `tests/repl/` | `narai` | Scripted `.in` session and matching `.txt` transcript |

Pair each `.nara` fixture with expected output under the same basename. For assertion-only programs, use an empty `.txt` file as in the [allocator test](tests/shared/allocator.nara). Start `.err` files with the line and column, omit the filename, and preserve subsequent diagnostic lines.

`python3 -m pytest --update-golden` regenerates shared `.txt` fixtures from interpreter output. Review the diff before committing. Diagnostic fixtures remain unchanged.

## Benchmarks

`make bench` compares median execution times for programs built with `./nara` and `build/stage2`. The benchmark runner requires Python 3.

Override `OLD` and `NEW` to compare other builds. Each compiler needs a sibling `std/` directory.

```sh
make bench OLD=build/previous NEW=./nara
```

Pass benchmark names and `--rounds` directly to the runner to select a subset and control the number of timed runs.

```sh
python3 benchmarks/compare.py ./nara build/stage2 sort strings --rounds 3
```

Add benchmarks under [benchmarks/programs/](benchmarks/programs/) with a one-line description in the first comment.

## Refresh the bootstrap seed

Refresh the seed before using new syntax in the compiler or its dependencies. Implement the feature using syntax the current seed accepts, then install the [test dependencies](#tests).

Verify the compiler, replace the seed with the verified assembly, and rebuild from it.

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
