# PyForth — Forth Interpreter in Python

A fully-featured Forth interpreter written in Python that can be run directly or compiled into a standalone macOS terminal executable.

## Quick Start

### Run directly with Python

```bash
python3 forth.py
```

### Run an example file

```bash
python3 forth.py examples/hello.fth
```

### Build macOS executable

```bash
pip install pyinstaller
python3 build_macos.py
./dist/pyforth
```

To install system-wide:

```bash
cp ./dist/pyforth /usr/local/bin/pyforth
```

## Supported Forth Words

### Stack Manipulation
`DUP` `DROP` `SWAP` `OVER` `ROT` `-ROT` `NIP` `TUCK` `2DUP` `2DROP` `2SWAP` `2OVER` `?DUP` `DEPTH` `PICK` `ROLL`

### Arithmetic
`+` `-` `*` `/` `MOD` `/MOD` `*/` `*/MOD` `NEGATE` `ABS` `MIN` `MAX` `1+` `1-` `2+` `2-` `2*` `2/`

### Bitwise
`AND` `OR` `XOR` `INVERT` `LSHIFT` `RSHIFT`

### Comparison
`=` `<>` `<` `>` `<=` `>=` `0=` `0<` `0>` `0<>` `U<` `U>` `TRUE` `FALSE`

### Control Flow
`IF...ELSE...THEN` `DO...LOOP` `DO...+LOOP` `BEGIN...UNTIL` `BEGIN...WHILE...REPEAT` `LEAVE` `RECURSE`

### Return Stack
`>R` `R>` `R@` `I` `J`

### Memory
`!` `@` `+!` `C!` `C@` `ALLOT` `CELLS` `,` `HERE` `CREATE`

### Definitions
`: name ... ;` `VARIABLE name` `CONSTANT name` `value VALUE name` `TO name`

### I/O
`.` `U.` `.S` `.R` `EMIT` `CR` `SPACE` `SPACES` `KEY` `TYPE` `."` `S"`

### Miscellaneous
`WORDS` `SEE` `BYE` `PAGE` `INCLUDE` `DECIMAL` `HEX` `OCTAL` `BINARY`

## REPL Session Example

```
> 2 3 + .
5
  ok
> : SQUARE  DUP * ;
  ok
> 7 SQUARE .
49
  ok
> : STARS  0 DO 42 EMIT LOOP CR ;
  ok
> 10 STARS
**********
  ok
> VARIABLE COUNTER
  ok
> 0 COUNTER !
  ok
> 1 COUNTER +!
  ok
> COUNTER @ .
1
  ok
> HEX FF .
255
  ok
> DECIMAL
  ok
> BYE
Bye!
```

## Architecture

The interpreter is structured as a single `forth.py` file for easy distribution:

- **ForthVM** — core virtual machine with data/return stacks, dictionary, and memory
- **Tokenizer** — handles Forth source parsing including string literals and comments
- **Compiler** — handles colon definitions with control flow structures
- **REPL** — interactive Read-Eval-Print Loop with readline support

## Number Formats

- Decimal (default): `42`
- Hex prefix: `0xFF` or `$FF`
- Binary prefix: `0b1010` or `%1010`
- Decimal prefix: `#42`
- Character literal: `'A'`
- Change base: `HEX`, `DECIMAL`, `OCTAL`, `BINARY`

## File Loading

Load Forth source files from the REPL or command line:

```forth
INCLUDE mylib.fth
```

```bash
python3 forth.py mylib.fth program.fth
```
