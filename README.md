# Nara

Nara is a statically typed, [concatenative](https://concatenative.org/wiki/view/Concatenative%20language), stack-based programming language. Its compiler and interpreter are written in Nara. The compiler generates NASM assembly for Linux x86-64 and uses NASM and GNU `ld` to produce a native executable without a C runtime. It can also target WebAssembly.

> **Try Nara in your browser:** [Nara playground](https://omyyys.github.io/nara-playground/), [source](https://github.com/omyyys/nara-playground)

Nara uses postfix notation. Values go onto a data stack, and operators and function calls take their arguments from that stack. The language supports functions with declared stack effects, local and global bindings, constants, typed pointers, arrays, structs, generics, namespaces, file-private declarations, conditionals, loops, and a simple source preprocessor.

## Contents

| Topic | Sections |
| --- | --- |
| Getting started | [Build the compiler](#build-the-compiler) · [Run a program](#run-a-program) · [Interactive Nara with narai](#try-expressions-with-narai) · [Command-line options](#command-line-options) · [Vim](#vim) |
| Language basics | [First program](#nara-basics) · [Values, types, and operators](#values-types-and-operators) · [Compiler intrinsics](#compiler-intrinsics) · [Bindings and memory](#bindings-and-memory) · [Constants](#constants) |
| Types and functions | [Structs](#structs) · [Type aliases](#type-aliases) · [Functions and control flow](#functions-and-control-flow) · [Struct functions](#struct-functions) · [Function pointers](#function-pointers) · [Generics](#generics) |
| More language stuff | [Namespaces](#namespaces) · [Includes and definitions](#includes-and-definitions) · [Private declarations](#private-declarations) |
| Standard library | [Overview](#standard-library) · [Linux system calls](#linux-system-calls) · [Assertions](#assertions) · [Integer conversion](#integer-conversion) · [Reading input](#reading-input) · [Extras](#extras) |
| Development | [Tests](#tests) · [Benchmarks](#benchmarks) · [Refresh the bootstrap seed](#refresh-the-bootstrap-seed) |
| Other | [Stuff written in Nara](#stuff-written-in-nara) |

## Build the compiler

On Linux x86-64, install GNU Make 4.3 or later, NASM, and GNU binutils (`ld`). You can build Nara from a single checkout without a previously installed Nara compiler.

```sh
git clone https://github.com/omyyys/nara.git
cd nara
make
```

On a fresh checkout, `make` builds the compiler in three steps.

1. NASM and `ld` assemble and link [bootstrap/linux-x86_64.asm](bootstrap/linux-x86_64.asm), a snapshot of the compiler's assembly, into `build/seed`.
2. The seed compiles [src/nara.nara](src/nara.nara) into `build/stage1`. Make moves this executable to `./nara`.
3. `./nara` compiles the same source into `build/stage2` and saves the generated assembly in `build/stage2.asm`.

Once `./nara` exists, `make` skips the first two steps. After editing the compiler, run `make` and try your changes with `build/stage2`. Run `make install` when you're ready to replace `./nara`.

| Command | Effect |
| --- | --- |
| `make narai` | Build the [interactive interpreter](#try-expressions-with-narai) as `./narai`. |
| `make verify` | Use stage 2 to build stage 3 and compare their assembly byte for byte. |
| `make bench` | Compare the speed of programs compiled by `./nara` and stage 2. See [Benchmarks](#benchmarks). |
| `make install` | Run verification, then replace `./nara` with stage 2. |
| `make rollback` | Restore the previous compiler from `build/previous` if available. |
| `make bootstrap` | Rebuild `./nara` from the assembly seed and save any existing compiler as `build/previous`. |
| `make wasm` | Build the interpreter used by the [playground](https://github.com/omyyys/nara-playground) as `build/nara.wasm`. |

### Refresh the bootstrap seed

Keep the existing seed as long as it can compile the current source. When adding a language feature, first implement and test it using syntax the seed understands. Refresh the seed before using the new feature in the compiler or the library files it includes.

With the [test dependencies](#tests) installed, run these commands to save the verified stage 3 assembly and test the new seed.

```sh
make verify test &&
    cp build/stage3.asm bootstrap/linux-x86_64.asm &&
    make bootstrap &&
    make verify test
```

## Run a program

The [variable binding test](tests/shared/let.nara) shows how to update named values with `let`. Its `while` loop counts down from 3, adding 10, 20, and 30 to a running total. After the loop, the program prints the total (`60`) and the final counter value (`0`) before testing two more bindings.

From the repository root, use `-o` to keep the executable in the `build/` directory created by `make`.

```sh
./nara -o build/let tests/shared/let.nara
./build/let
```

This creates `build/let`. Without `-o`, the compiler writes `let` beside the source file. To compile and run in one step, use `--run`.

```sh
./nara --run --output build/let tests/shared/let.nara
```

The interpreter uses the same parser and type checker and runs the program directly without generating any files. It reports runtime errors such as integer division by zero with their source locations.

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
| `--keep-asm` | Keep the assembly file (`.asm` or `.wat`) after compilation. By default it is discarded. |
| `--interpret` | Run the program in the interpreter. |
| `--unsafe` | Skip type validation when compiling for either target. Some checks, including those for dereferencing opaque pointers, still apply. |

Pass exactly one source file. In interpreter mode, put program arguments after `--`, as in `./nara --interpret program.nara -- one two`. You cannot combine `--interpret` with `--target`, `--output`, `--run`, or `--unsafe`. Both the compiler and interpreter prefix status messages with `nara:`. Use `--silent` to suppress them.

For more programs, see [examples/](examples/) and [tests/shared/](tests/shared/).

### Try expressions with narai

`narai` is Nara’s interactive interpreter. You can define functions, use libraries, and load Nara source files. For programs that read keyboard input or perform file I/O at runtime, use `./nara --interpret` instead.

```sh
make narai
./narai
```

The stack, bindings, and definitions carry over between lines. If a line fails, you can pick up where you left off. Use `:stack` or `:s` to see the values and their types, with the top value first.

```text
narai> 10 20
narai> +
narai> 0 /
<narai>:1:3: runtime error: division by zero
narai> :stack
  0  int64  30  <- top
narai> 3 / print
10
```

Use `:type EXPR` to see which types would be on the stack after running an expression. It checks the expression against the current stack without running it or changing your session. Use `:info NAME` to look up a function’s signature, a struct’s layout, or the type of a binding or constant.

```text
narai> func square int64 : int64 in dup * end
narai> :info square
func square [int64] : [int64]
narai> 5
narai> :type square
[int64]
narai> square print
25
```

For several lines of code, enter `:begin`, then type `:end` on its own line to run the block or `:cancel` to discard it. Use the up and down arrows to recall earlier lines.

Use `:clear` to empty the stack while keeping your definitions, `:reset` to start fresh, `:help` to list commands, and `:quit` to exit.

#### Load and reload a file

Save the `square` function above in `maths.nara`. Use `:load FILE` (or `:l FILE`) to run the file in a fresh session. After editing and saving the file, use `:reload` (or `:r`) to reread it and all its dependencies from disk.

```text
narai> :load maths.nara
Loaded maths.nara
narai> 7 square print
49
narai> :reload
Loaded maths.nara
```

Both commands run top-level code. On success, the new session replaces your previous stack, bindings, definitions, and allocated memory. You can still recall earlier commands with the arrow keys. If loading fails or you interrupt it with Ctrl-C, you keep your previous session and can retry the last successfully loaded file with `:reload`. Any output already printed remains visible. `:reset` forgets the loaded file.

Use `include "maths.nara"` to bring the file into your current session. Nara skips files already included in that session, so repeating an `include` won’t pick up edits.

### Vim

To try the [Vim syntax file](editor/nara.vim) from the repository root, open a Nara file in Vim and run `:source editor/nara.vim`. To enable highlighting automatically, copy `editor/nara.vim` to `~/.vim/syntax/nara.vim` and add these lines to `~/.vimrc`.

```vim
syntax enable
autocmd BufRead,BufNewFile *.nara setfiletype nara
```

## Nara basics

This complete program prints `25`.

```nara
include "stdio.nara"

func square int64 : int64 in
    dup *
end

5 square puti64
```

`5` pushes a value. In `square`, `dup` copies it and `*` multiplies the two copies. `puti64` prints and consumes the result. In postfix notation, `3 4 +` means `3 + 4`, and `3 4 + 2 *` means `(3 + 4) * 2`. Separate words and operators with whitespace. A semicolon begins a comment extending to the end of the line.

### Values, types, and operators

Integer literals have type `int64` and can be written in decimal or hexadecimal, as in `255` or `0xff`. Each integer occupies one 64-bit stack slot. Its type determines how many bytes it occupies in memory, including in arrays and struct fields.

| Bytes | Signed | Unsigned |
| --- | --- | --- |
| 1 | `int8` | `uint8` |
| 2 | `int16` | `uint16` |
| 4 | `int32` | `uint32` |
| 8 | `int64` | `uint64` |

Write a type after a value to cast it. Narrowing keeps the low bits. Widening extends the sign of a signed value and fills with zeros for an unsigned value. Use matching integer types for arithmetic and comparisons. Addition, subtraction, and multiplication wrap at the operand width.

```nara
255 uint8 int8 print        ; -1
255 uint8 1 uint8 + print   ; 0
255 uint8 int64 1 + print   ; 256
-1 uint32 print             ; 4294967295
```

Integers and `float64` support arithmetic (`+`, `-`, `*`, `/`) and comparisons (`=`, `!=`, `<`, `<=`, `>`, `>=`). Integers also support remainder (`%`) and bitwise operations (`&`, `|`, `^`, `~`, `<<`, `>>`). A shift count can be an `int64` or have the same type as the value being shifted. Right shift keeps the sign of a signed value and fills with zeros for an unsigned one, so `-8 1 >>` is `-4`. Comparisons and logical operations (`!`, `&&`, `||`) return `0` or `1` as an `int64`.

`char` is a distinct one-byte type. String literals are null-terminated character arrays and evaluate to `ptr@char`. Pointers use the form `ptr@T` and can nest, as in `ptr@ptr@char`. Cast an opaque `ptr@any` to a concrete pointer type before dereferencing it. To convert a pointer or `float64` to a smaller integer, cast to `int64` first. [std/prelude.nara](std/prelude.nara) defines `bool` (`int64`), `string` (`ptr@char`), `true`, `false`, and `NULL`.

Common stack operators are `dup` (duplicate the top value), `drop` (discard it), `swap` (exchange the top two), `over` (copy the second value to the top), and `reach` (move the third value to the top). The built-in `print` prints an integer followed by a newline. The library provides other output functions.

### Compiler intrinsics

| Intrinsic | Stack effect | Result |
| --- | --- | --- |
| `__builtin_popcount__` | `integer : int64` | Number of set bits |
| `__builtin_ctz__` | `integer : int64` | Trailing zeros, or the operand width for zero |
| `__builtin_clz__` | `integer : int64` | Leading zeros, or the operand width for zero |

### Bindings and memory

`let` consumes stack values and binds them to names. In the first line below, `x` gets `5` and `y` gets `6`. Another `let` can rebind a name.

```nara
5 6 let x y
x y + print       ; 11

10 let x
x print          ; 10
```

`var name T` reserves one object of type `T`. `declare name T count` reserves an array of `count` such objects. Referencing either name pushes its address (`ptr@T`). The count must be positive. It can be a compile-time postfix integer expression using `+`, `-`, `*`, `/`, and [constants](#constants).

`??` reads a value of the pointed-to type. `!!` takes an address followed by a value of that type and stores the value. Adding an `int64` to a typed pointer advances it by that many elements. Subtracting two pointers gives a distance in bytes.

```nara
include "prelude.nara"

declare fds int32 2
fds 1 + -1 int32 !!
fds 1 + ?? print      ; -1
fds 1 + fds - print   ; 4
sizeof(int32) print   ; 4
```

The standard prelude provides size constants such as `sizeof(int32)` and indexed helpers such as `int64??`, `int64$$`, `char??`, and `char$$`.

```nara
include "prelude.nara"

declare numbers int64 4
numbers 0 42 int64$$
numbers 0 int64?? print   ; 42
```

An array literal stores one or more values of the same type and pushes a pointer to the first element, then the element count. Inside a function the array is local, so its pointer cannot be returned.

```nara
include "prelude.nara"

[ 10 20 30 ] let xs n
xs 2 int64?? print   ; 30
n print              ; 3
```

### Constants

`const` names a value that is computed at compile time. The value is a postfix expression on the same line, and its type comes from that expression.

```nara
include "stdio.nara"

const WIDTH 8
const HEIGHT WIDTH 2 /
const RATIO WIDTH float64 HEIGHT float64 /
const NEWLINE '\n'
const GREETING "hello"

declare cells int64 WIDTH HEIGHT *

HEIGHT print      ; 4
RATIO putf64      ; 2.0000000000
GREETING puts     ; hello
```

The expression can use literals, earlier constants, operators, casts, and `sizeof@T`. A string constant must be a single literal. Constants are always type checked, even with `--unsafe`.

Declare constants at the top level. Functions and top-level code can use a constant that is declared later. A top-level `let`, `var`, or `declare` cannot reuse its name. Parameters, bindings inside functions, and `for` names can, and they hide the constant.

### Structs

Declare a struct at the top level with a name and a type for each field.

```nara
struct Point in
    x int64
    y int64
end

var p Point
p Point.x 10 !!
p Point.y 20 !!
p Point.x ?? p Point.y ?? + print   ; 30
sizeof@Point print                  ; 16
```

`p` pushes a `ptr@Point`. The word `Point.x` consumes that pointer and pushes a `ptr@int64` to the field. Use `??` and `!!` to read and write individual fields. Whole structs cannot be loaded or stored on the stack. Functions take and return struct pointers such as `ptr@Point`.

`sizeof@Point` gives the size in bytes, including alignment padding. With `declare points Point 3`, `points 1 +` points to the second element. Structs can contain other structs inline. Recursive links must use pointers, as in `struct Node in value int64 next ptr@Node end`.

### Type aliases

`typealias` gives an existing type another name. The two names are interchangeable, and an alias must be declared at the top level before its first use.

```nara
typealias Count uint8
typealias Counts ptr@Count

300 Count print         ; 44
sizeof@Counts print     ; 8
```

### Functions and control flow

A function declares the types it consumes before `:` and the types it leaves on the stack after it. Either side can be empty.

```nara
include "stdio.nara"

func add_three int64 : int64 in
    3 +
end

func greet : in
    "Hello" puts
end

5 add_three print
greet
```

Inputs can be named by writing a name before the type, as in a struct field. The values are then taken off the stack and bound to those names when the function starts, just as if its body began with `let`.

```nara
func rectangle_area width int64 height int64 : int64 in
    width height *
end

func scale int64 factor int64 : int64 in
    factor *
end

3 4 rectangle_area print   ; 12
5 6 scale print            ; 30
```

Named inputs must come last. Any unnamed ones before them stay on the stack, like the first input of `scale`. Each name must be unique within the signature and cannot be a keyword or a type. Outputs and `functype` signatures cannot be named.

A function is invoked by writing its name. The type checker tracks stack types through operations, validates function inputs and outputs, and requires compatible stack effects across control-flow branches and loops.

At `then` or `do`, Nara pops the top value to decide whether to enter the block. Zero is false and nonzero is true.

```nara
include "stdio.nara"

10 let n

while n 0 > do
    n print
    n 1 - let n
end

if n 0 = then
    "Finished" puts
else
    "Unexpected value" puts
end
```

Inside a loop, `break` leaves the innermost loop and `continue` starts its next iteration. Both must leave the stack as it was when the loop began.

`for` takes two values and binds the name before `do` to each item in turn. The types of the values decide what it loops over.

| Values in `for a b x do` | `x` in each iteration |
| --- | --- |
| Two `int64` bounds | Each `int64` from the first up to, but not including, the second. |
| A `ptr@T` and an `int64` count | The value of each element, a `T`. |
| Two `ptr@T` addresses | The address of each element, a `ptr@T`, from the first up to, but not including, the second. |

```nara
for 0 3 i do i print end                ; 0, 1 and 2

[ 10 20 30 ] let xs n
for xs n x do x print end               ; 10, 20 and 30

for xs xs n + p do p p ?? 1 + !! end
0 for xs n x do x + end print           ; 63
```

An array literal already pushes a pointer and a count, so `for [ 10 20 30 ] x do` works too. Structs cannot be loaded onto the stack, so loop over their addresses instead.

```nara
struct Point in
    x int64
    y int64
end

declare points Point 3
for points points 3 + p do
    p Point.x 5 !!
end
points 2 + Point.x ?? print   ; 5
```

Each value can be any expression, written on the same line as `for` and `do`. They are evaluated once, before the first iteration. If the range is empty or the count is not positive, the body does not run. The body must leave the types on the stack unchanged, but it can update values that were there before the loop, like the running total above.

The name is only visible inside the loop, where it hides any earlier binding with the same name. Rebinding it with `let` does not affect the next iteration, and `continue` always moves on to the next item. Use `while` to count down or by other steps.

### Struct functions

A function can belong to a struct. Put the struct's name and a dot before the function's name.

```nara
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
p Point.sum print   ; 7
```

These are ordinary functions, so the signature lists every argument, including the struct pointer. The struct can be declared before or after them. A function cannot share its name with a field of the same struct. Define it under the struct's own name. An alias works in calls, so with `typealias Vec Point`, `Vec.sum` calls `Point.sum`.

### Function pointers

A function pointer lets you store a function or pass it to another function. Declare its signature at the top level with `functype`, using the same `inputs : outputs` form as `func` and ending with `end`.

```nara
functype Unary int64 : int64 end

func square int64 : int64 in
    dup *
end

func twice x int64 f ptr@Unary : int64 in
    x f () f ()
end

3 Unary.square () print        ; 9
3 Unary.square twice print     ; 81
```

`Unary.square` pushes the address of `square` as a `ptr@Unary`. `()` pops a function pointer from the top of the stack and calls it with the values below. Put a space before `()`, because parentheses are allowed in names and `f()` is read as a single name.

Function pointers can be bound with `let`, stored in variables, arrays, and struct fields, and compared with `=` and `!=`. Load a stored pointer with `??` before calling it.

```nara
include "prelude.nara"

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
    shape Shape.size ?? shape Shape.area ?? () print   ; 36
end
```

The type checker requires the function to match the signature when you take its address, and checks the arguments at each call. As in a direct call, a `ptr@any` input matches any pointer type. Outputs must match exactly. A `functype` can only be used through a pointer, and function pointers do not support arithmetic or access with `??` and `!!`.

Casting through `ptr@any` bypasses these checks. If the pointer is null or its function takes or returns a different number of values, the interpreter reports `invalid function pointer` and WebAssembly traps. Native programs do not check the pointer, so calling a null one crashes.

Function pointers do not capture bindings. Pass any extra data the function needs as an argument. They follow Nara's own calling convention, so they cannot be used as Linux signal handlers. See [examples/map_filter.nara](examples/map_filter.nara) for mapping, filtering, and folding an array.

### Generics

Functions, structs, and function types can take type parameters, written after the name with `@`. The compiler makes a separate copy of a generic function for each set of types it is used with.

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

3 9 max print               ; 9
-2.5 -7.5 max putf64        ; -2.5000000000
7 2 max@int64 print         ; 7

var p Pair@int64@float64
var q Pair@float64@int64
p Pair.left 5 !!
p q swap_pair
q Pair.right ?? print       ; 5
```

Type arguments are inferred from the stack. Write them after `@` when they cannot be, for example when a parameter appears only in the output. Inside the body, `T` works like any other type, including in casts (`0 T`), `ptr@T`, and `sizeof@T`. Types nest without brackets, because each one takes as many arguments as it declares: `Pair@Pair@char@int8@string` is a pair whose left side is a `Pair@char@int8`.

A reference to a function takes the type arguments of a generic `functype` from the function's signature. If the function is generic too, write its type arguments, as in `Mapper.negate@int64`.

```nara
functype Mapper@A@B A : B end

func apply@A@B A ptr@Mapper@A@B : B in () end

func half int64 : float64 in float64 2.0 / end

5 Mapper.half apply 2.5 = print   ; 1
```

A function that belongs to a generic struct starts with the struct's type parameters, in the same order, followed by any of its own. The names can differ. An alias supplies the struct's types, so only the remaining ones are inferred or written after `@`.

```nara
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
p Ints.left_as@uint8 print              ; 44
p Pair.left_as@int64@int64@uint8 print  ; 44
Ints.size print                         ; 16
Pair.size@char@int8 print               ; 2
```

Generic structs and function types must be declared before their first use. A type parameter can stand for a struct only behind a pointer, except in struct fields. The body of a generic function is checked when it is used, and errors in it also show the call that led there. A function or type can have up to eight type parameters.

### Namespaces

A namespace groups declarations so that their names do not clash with others. Outside it, write the namespace and `::` before a name.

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
        func describe : in "a point" puts end
    end
end

func size : int64 in 1 end

var p geo::Point
3 4 p geo::Point.set
p geo::Point.y ?? print    ; 40
geo::size print            ; 16
size print                 ; 1
geo::text::describe        ; a point
```

A namespace can contain functions, structs, function types, type aliases, constants, `var`, `declare`, and other namespaces, but no other top-level code. An `include` must come before or after it. The same namespace can be opened again later, including in another file, but each opening must end in the file where it started.

Inside a namespace, a name refers to the innermost declaration that matches, searching outward to the global names. A program's own functions and bindings therefore cannot replace the ones a namespace declares for itself. Declared names cannot contain `::`, so `func geo::area` is an error.

Two rules apply to types.

- A function that belongs to a struct must be in the same namespace as the struct.
- A type from outside the namespace must be declared before the namespace uses it. Once a namespace has used an outer type, it cannot declare its own type with that name.

Use a type alias for a shorter name, as in `typealias Point geo::Point`. In other forms, the full name goes where the plain one would, as in `ptr@geo::Point`, `sizeof@geo::Point`, and `Unary.geo::square`.

### Includes and definitions

`include "file.nara"` inserts another source file during lexing, and repeated includes of the same resolved file are skipped. `define NAME replacement` creates a textual macro expanded by the lexer. Definitions can refer to other definitions. Because the replacement is text, it can hold code as well as a value. Use [`const`](#constants) for plain values.

```nara
define SIZE 8
define DOUBLE dup +

SIZE DOUBLE print   ; 16
```

Definitions are not part of a namespace, even when they are written inside one. They replace a matching word anywhere after them, including field names.

### Private declarations

Put `private` before a declaration to use its name only in the file that declares it. In any other file the name is undefined, so it can be declared there again.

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
include "counter.nara"

const STEP 100

count print   ; 5
count print   ; 10
STEP print    ; 100
```

`private` works with `func`, `const`, `struct`, `var`, `declare`, `typealias`, `functype`, `namespace`, and `define`. It must be on the same line as the declaration, which must be at the top level or directly inside a namespace. Everything in a private namespace is private, except for definitions made with a plain `define`.

If an included file has a public declaration with the same name, the private one is used instead. One file cannot declare a name both ways.

- Functions that belong to a private struct are private too. A public struct can have private functions, as in `private func Point.reset`.
- Public functions can use private names, and generic ones still work when they are called from another file.
- A private type must be declared before its first use if another file has already used a type with that name.
- A public `define` that contains a private name works only in its own file, because its replacement is looked up where it is used.

## Standard library

The standard library is written in Nara. `include` looks first in the directory of the including file, then in [std/](std/) next to the compiler executable. Modules include their own dependencies, so `include "stdio.nara"` also loads `string.nara` and `prelude.nara`. Most functions that work on a library struct [belong to it](#struct-functions), such as `Buffer.append` and `Array.push`.

The names in `math.nara`, `net.nara`, and `random.nara` are in the [namespaces](#namespaces) `math`, `net`, and `random`. The other modules declare global names, except for some constants. `prelude.nara` puts the limits of `int64` in `i64`, and the limits and bit layout of `float64` in `f64`, as in `i64::MIN` and `f64::MAX`. Some modules also keep constants of their own in a namespace named after the module, such as `stdio::INT64_TEXT_SIZE`.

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
| [`stdio.nara`](std/stdio.nara) | Character, line, and byte I/O, plus printing integers, floats, and strings. |
| [`assert.nara`](std/assert.nara) | Runtime checks with `assert` and `assert_msg`. |
| [`malloc.nara`](std/malloc.nara) | `malloc`, `calloc`, `realloc`, `free`, and heap inspection with `malloc_validate` and `malloc_stats`. |
| [`buffer.nara`](std/buffer.nara) | Growable byte buffers with a trailing null byte. |
| [`array.nara`](std/array.nara) | Growable typed arrays (`Array@T`) with bounds-checked access, `Array.items` for looping with `for`, `Array.map`, `Array.filter`, and `Array.fold`. |
| [`math.nara`](std/math.nara) | Mathematical constants and functions, including trigonometry, powers, and logarithms. |
| [`net.nara`](std/net.nara) | IPv4 addresses, byte order conversion, and TCP and UDP sockets. |
| [`random.nara`](std/random.nara) | Seeded pseudorandom integers and floating-point values. |
| [`extras/bigint.nara`](std/extras/bigint.nara) | Signed arbitrary-precision integers, decimal input and output, arithmetic, and comparisons. |
| [`extras/complex.nara`](std/extras/complex.nara) | Complex numbers, arithmetic, conjugates, magnitudes, and exponentials. |
| [`extras/decimal.nara`](std/extras/decimal.nara) | Signed arbitrary-precision decimals, exact addition, subtraction, and multiplication, plus division, square roots, and rounding to a chosen number of places. |
| [`extras/linalg.nara`](std/extras/linalg.nara) | Matrices, including products, determinants, inverses, linear systems, QR decomposition, and symmetric eigenvalues. |

### Linux system calls

Use a wrapper such as `sys_write` or pass the system call number followed by its arguments to `__syscall0__` through `__syscall6__`. The built-ins return the raw `int64` result. Some wrappers, such as `sys_mmap`, cast it to `ptr@any`. Native availability depends on the Linux kernel. The interpreter and WebAssembly implement a subset and return `-38` (`-ENOSYS`) for unsupported calls.

Use fixed-width fields to match Linux data structures. For example, `sys_poll` expects a pointer to an array of records with this layout.

```nara
struct PollFd in
    fd int32
    events int16
    revents int16
end

sizeof@PollFd print   ; 8
```

### Assertions

Use `assert` to check a condition or `assert_msg` to explain a failure. Both consume their arguments and leave earlier stack values untouched. A nonzero condition succeeds silently. On zero, the assertion writes `error: assertion failed` to standard error, appends the supplied message if present, and exits with status 1. Assertions still run with `--unsafe`.

```nara
include "assert.nara"

2 3 + 5 = assert
42 let size
size 0 > "size must be positive" assert_msg
```

### Integer conversion

Use `try_stoi` when you want to handle invalid input. It leaves the integer followed by a success flag on the stack. Malformed or out-of-range input produces `0 false`. The simpler `stoi` reports the error and exits.

```nara
include "string.nara"

"42" try_stoi let value ok
if ok then value print end
```

### Reading input

`getc` reads one character from a file descriptor. `getchar` reads from standard input. Both return `'\0'` on EOF or a read error.

`fd buf capacity fgets` reads up to one line. A positive capacity includes space for the null terminator. The returned length excludes the newline. If the buffer fills, the remaining input stays available for the next read. `buf capacity gets` reads from standard input, discards the rest of a truncated line, and leaves no result on the stack.

### Extras

Include modules in [std/extras/](std/extras/) with the `extras/` prefix.

Use `BigInt.parse` for a decimal string or `BigInt.set` for an `int64`. The arithmetic aliases `b+`, `b-`, `b*`, and `b/` take two inputs followed by a destination, which can be either input. The comparisons `b=`, `b!=`, `b<`, `b<=`, `b>`, and `b>=` take two inputs and return a boolean. Use `BigInt.clear` to release the digits of a `var` and `BigInt.free` to release a heap value allocated by `BigInt.new`.

```nara
include "extras/bigint.nara"

var n BigInt
"99999999999999999999" n BigInt.parse
1 BigInt.new let one
n one n b+
if n one b> then n BigInt.put end   ; 100000000000000000000
n BigInt.clear
one BigInt.free
```

Use `Complex.set` to set the real and imaginary parts of an existing `Complex` value. `Complex.new` allocates a new value on the heap and returns `NULL` on failure. Release a heap-allocated value with `free`.

```nara
include "extras/complex.nara"
include "assert.nara"

var z Complex
3.0 4.0 z Complex.set
z Complex.abs 5.0 = "expected magnitude 5" assert_msg
```

`Matrix.from_array` builds a matrix from an array literal and its dimensions, listed row by row. Functions ending in `_new`, such as `Matrix.mul_new`, allocate their result, while `Matrix.mul` writes to a matrix you pass in. Release matrices with `free`.

```nara
include "extras/linalg.nara"

[ 1.0 2.0 3.0 4.0 ] 2 2 Matrix.from_array let a
[ 5.0 6.0 ] 2 1 Matrix.from_array let b

a b Matrix.mul_new let product
product Matrix.put   ; 17 and 39
```

## Tests

The suite runs `build/stage2` and checks its output against expected results stored in this repository. With Python 3 installed, run the following commands from the repository root.

```sh
python3 -m pip install -r requirements-dev.txt
make test
```

Use `python3 -m pytest -m native`, `python3 -m pytest -m interpreter`, or `python3 -m pytest -m wasm` to run one backend, or `python3 -m pytest -k struct` to focus on structs.

| Fixture directory | Backends | Expected result |
| --- | --- | --- |
| `tests/shared/` | Native, interpreter, and Wasm when `wat2wasm` and Wasmtime are available | Exact stdout in a matching `.txt` file |
| `tests/errors/lexer/`, `tests/errors/parser/`, `tests/errors/typecheck/`, `tests/errors/runtime/` | Interpreter | Exact diagnostic in a matching `.err` file and optional stdout in a `.txt` file |

To add a case, place a `.nara` program and its expected result in the same directory with the same base name. For checks that produce no output, use assertions and an empty `.txt` file as in [the allocator test](tests/shared/allocator.nara). In `.err` files, omit the filename and start with the line and column. Include any additional diagnostic lines.

Run `python3 -m pytest --update-golden` to regenerate shared `.txt` files from the interpreter. The native tests compare their output against those files. The command leaves `.err` files unchanged. Review the changes before committing.

## Benchmarks

After editing the compiler, run `make bench` to see how the change affects the speed of compiled programs. It builds each benchmark with `./nara` and `build/stage2`, then prints the median run times and the speedup. It needs Python 3 and takes about half a minute.

Set `OLD` and `NEW` to compare any two compilers. Each needs the standard library in a `std` directory beside it, as in the repository root and `build/`.

```sh
make bench OLD=build/previous NEW=./nara
```

To run only some of the benchmarks or change the number of timed runs, call the script directly.

```sh
python3 benchmarks/compare.py ./nara build/stage2 sort strings --rounds 3
```

To add a benchmark, place a `.nara` program in [benchmarks/programs/](benchmarks/programs/) and describe it in a comment on the first line.

## Stuff written in Nara

- This compiler

- [slon](https://github.com/omyyys/slon), a chess engine
