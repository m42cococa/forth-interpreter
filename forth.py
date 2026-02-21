#!/usr/bin/env python3
"""
Forth Interpreter — a standards-inspired Forth written in Python.

Run directly:  python3 forth.py
Build macOS app:  python3 build_macos.py
"""

from __future__ import annotations

import sys
import os
import readline  # noqa: F401  — enables line-editing in the REPL


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class ForthError(Exception):
    """Base class for all Forth errors."""


class ForthExit(Exception):
    """Raised when BYE is executed to cleanly exit the interpreter."""


# ---------------------------------------------------------------------------
# Forth Virtual Machine
# ---------------------------------------------------------------------------

class ForthVM:
    """Core Forth virtual machine with data stack, return stack, and memory."""

    def __init__(self, output_fn=None):
        # Stacks
        self.data_stack: list = []
        self.return_stack: list = []

        # Dictionary: word-name -> callable | list-of-tokens
        self.dictionary: dict[str, object] = {}

        # Variables / constants storage
        self.variables: dict[str, int] = {}
        self.memory: dict[int, int] = {}
        self.next_allot_addr: int = 0x1000  # starting address for ALLOT

        # State
        self.compiling: bool = False
        self.current_def_name: str | None = None
        self.current_def_body: list | None = None
        self.base: int = 10

        # Output
        self.output_fn = output_fn or (lambda s: print(s, end=""))

        # Install built-in (primitive) words
        self._install_primitives()

    # -- Stack helpers ------------------------------------------------------

    def push(self, value):
        self.data_stack.append(value)

    def pop(self):
        if not self.data_stack:
            raise ForthError("Stack underflow")
        return self.data_stack.pop()

    def peek(self):
        if not self.data_stack:
            raise ForthError("Stack underflow")
        return self.data_stack[-1]

    def rpush(self, value):
        self.return_stack.append(value)

    def rpop(self):
        if not self.return_stack:
            raise ForthError("Return stack underflow")
        return self.return_stack.pop()

    # -- Output helper ------------------------------------------------------

    def emit(self, text: str):
        self.output_fn(text)

    # -- Tokenizer ----------------------------------------------------------

    @staticmethod
    def tokenize(source: str) -> list[str]:
        """Tokenize Forth source, handling string literals and comments."""
        tokens: list[str] = []
        i = 0
        src = source
        length = len(src)

        while i < length:
            # Skip whitespace
            if src[i] in (" ", "\t", "\n", "\r"):
                i += 1
                continue

            # Line comment: backslash to end of line
            if src[i] == "\\" and (i == 0 or src[i - 1] in (" ", "\t", "\n", "\r")):
                while i < length and src[i] != "\n":
                    i += 1
                continue

            # Paren comment
            if src[i] == "(" and i + 1 < length and src[i + 1] == " ":
                i += 2
                depth = 1
                while i < length and depth > 0:
                    if src[i] == "(":
                        depth += 1
                    elif src[i] == ")":
                        depth -= 1
                    i += 1
                continue

            # Dot-quote string: .\" ... \"
            if src[i:i+2] == '."':
                i += 2
                # skip optional leading space
                if i < length and src[i] == " ":
                    i += 1
                start = i
                while i < length and src[i] != '"':
                    i += 1
                tokens.append('."')
                tokens.append(src[start:i])
                if i < length:
                    i += 1  # skip closing quote
                continue

            # S-quote string: S" ... "
            if src[i:i+2].upper() == 'S"':
                i += 2
                if i < length and src[i] == " ":
                    i += 1
                start = i
                while i < length and src[i] != '"':
                    i += 1
                tokens.append('S"')
                tokens.append(src[start:i])
                if i < length:
                    i += 1
                continue

            # Abort-quote string: ABORT" ... "
            if src[i:i+6].upper() == 'ABORT"':
                i += 6
                if i < length and src[i] == " ":
                    i += 1
                start = i
                while i < length and src[i] != '"':
                    i += 1
                tokens.append('ABORT"')
                tokens.append(src[start:i])
                if i < length:
                    i += 1
                continue

            # Regular token
            start = i
            while i < length and src[i] not in (" ", "\t", "\n", "\r"):
                i += 1
            tokens.append(src[start:i])

        return tokens

    # -- Interpreter --------------------------------------------------------

    def interpret(self, source: str):
        """Interpret a line / block of Forth source."""
        tokens = self.tokenize(source)
        self._execute_tokens(tokens)

    def _execute_tokens(self, tokens: list[str]):
        i = 0
        while i < len(tokens):
            token = tokens[i]
            upper = token.upper()

            # --- Compilation mode ------------------------------------------
            if self.compiling:
                if upper == ";":
                    self._finish_definition()
                elif upper in ("IF", "ELSE", "THEN",
                               "DO", "LOOP", "+LOOP",
                               "BEGIN", "UNTIL", "WHILE", "REPEAT",
                               "LEAVE",
                               "RECURSE",
                               '."', 'S"', 'ABORT"'):
                    if upper in ('."', 'S"', 'ABORT"'):
                        self.current_def_body.append(upper)
                        i += 1
                        if i < len(tokens):
                            self.current_def_body.append(tokens[i])
                    else:
                        self.current_def_body.append(upper)
                elif upper == "LITERAL":
                    self.current_def_body.append(("LIT", self.pop()))
                elif upper == "[']":
                    i += 1
                    if i < len(tokens):
                        self.current_def_body.append(("[']", tokens[i].upper()))
                elif upper == "POSTPONE":
                    i += 1
                    if i < len(tokens):
                        self.current_def_body.append(("POSTPONE", tokens[i].upper()))
                elif upper == "[":
                    # Switch to interpret mode temporarily
                    self.compiling = False
                elif upper.startswith("[CHAR]"):
                    i += 1
                    if i < len(tokens):
                        self.current_def_body.append(("LIT", ord(tokens[i][0])))
                else:
                    # Try as number, otherwise store as word reference
                    num = self._try_number(token)
                    if num is not None:
                        self.current_def_body.append(("LIT", num))
                    else:
                        self.current_def_body.append(upper)
                i += 1
                continue

            # --- Interpret mode --------------------------------------------
            if upper == ":":
                i += 1
                if i >= len(tokens):
                    raise ForthError("Expected word name after :")
                self.current_def_name = tokens[i].upper()
                self.current_def_body = []
                self.compiling = True
                i += 1
                continue

            if upper == "]":
                self.compiling = True
                i += 1
                continue

            # String literals in interpret mode
            if upper in ('."', 'S"', 'ABORT"'):
                i += 1
                if i < len(tokens):
                    string_val = tokens[i]
                    if upper == '."':
                        self.emit(string_val)
                    elif upper == 'S"':
                        self.push(string_val)
                        self.push(len(string_val))
                    elif upper == 'ABORT"':
                        flag = self.pop()
                        if flag != 0:
                            raise ForthError(string_val)
                i += 1
                continue

            # Look up word in dictionary
            if upper in self.dictionary:
                entry = self.dictionary[upper]
                if callable(entry):
                    entry()
                elif isinstance(entry, list):
                    self._execute_body(entry)
                else:
                    raise ForthError(f"Invalid dictionary entry for {upper}")
                i += 1
                continue

            # Try as number
            num = self._try_number(token)
            if num is not None:
                self.push(num)
                i += 1
                continue

            raise ForthError(f"Unknown word: {token}")

    def _try_number(self, token: str) -> int | None:
        """Try to parse a token as a number in the current base."""
        # Handle character literals
        if len(token) == 3 and token.startswith("'") and token.endswith("'"):
            return ord(token[1])

        # Handle base prefixes
        if token.startswith("0x") or token.startswith("0X"):
            try:
                return int(token, 16)
            except ValueError:
                return None
        if token.startswith("0b") or token.startswith("0B"):
            try:
                return int(token, 2)
            except ValueError:
                return None
        if token.startswith("#"):
            try:
                return int(token[1:], 10)
            except ValueError:
                return None
        if token.startswith("$"):
            try:
                return int(token[1:], 16)
            except ValueError:
                return None
        if token.startswith("%"):
            try:
                return int(token[1:], 2)
            except ValueError:
                return None

        # Floating point
        if "." in token or "e" in token.lower():
            try:
                return float(token)
            except ValueError:
                pass

        # Parse in current base
        try:
            return int(token, self.base)
        except ValueError:
            return None

    def _finish_definition(self):
        """Complete a colon definition and add it to the dictionary."""
        if self.current_def_name is None:
            raise ForthError("No word being defined")
        self.dictionary[self.current_def_name] = self.current_def_body
        self.compiling = False
        self.current_def_name = None
        self.current_def_body = None

    def _execute_body(self, body: list):
        """Execute a compiled word body."""
        ip = 0
        while ip < len(body):
            instr = body[ip]

            if isinstance(instr, tuple):
                tag = instr[0]
                if tag == "LIT":
                    self.push(instr[1])
                elif tag == "[']":
                    word_name = instr[1]
                    if word_name in self.dictionary:
                        self.push(word_name)
                    else:
                        raise ForthError(f"Unknown word: {word_name}")
                elif tag == "POSTPONE":
                    pass  # handled at compile time
                ip += 1
                continue

            if isinstance(instr, str):
                upper = instr

                # --- Control flow: IF / ELSE / THEN ---
                if upper == "IF":
                    flag = self.pop()
                    if flag == 0:
                        # Jump past matching ELSE or THEN
                        ip = self._find_branch(body, ip, "IF")
                    else:
                        ip += 1
                    continue

                if upper == "ELSE":
                    # We only reach here if IF was true — skip to THEN
                    ip = self._find_else_end(body, ip)
                    continue

                if upper == "THEN":
                    ip += 1
                    continue

                # --- Control flow: DO / LOOP ---
                if upper == "DO":
                    start = self.pop()
                    limit = self.pop()
                    self.rpush(start)
                    self.rpush(limit)
                    ip += 1
                    continue

                if upper == "LOOP":
                    limit = self.rpop()
                    index = self.rpop()
                    index += 1
                    if index >= limit:
                        ip += 1
                    else:
                        self.rpush(index)
                        self.rpush(limit)
                        ip = self._find_do(body, ip) + 1
                    continue

                if upper == "+LOOP":
                    increment = self.pop()
                    limit = self.rpop()
                    index = self.rpop()
                    old_index = index
                    index += increment
                    # Cross-boundary check
                    if increment > 0:
                        done = (old_index < limit) and (index >= limit)
                    else:
                        done = (old_index >= limit) and (index < limit)
                    if done:
                        ip += 1
                    else:
                        self.rpush(index)
                        self.rpush(limit)
                        ip = self._find_do(body, ip) + 1
                    continue

                if upper == "LEAVE":
                    self.rpop()  # limit
                    self.rpop()  # index
                    ip = self._find_loop(body, ip)
                    ip += 1
                    continue

                # --- Control flow: BEGIN / UNTIL / WHILE / REPEAT ---
                if upper == "BEGIN":
                    ip += 1
                    continue

                if upper == "UNTIL":
                    flag = self.pop()
                    if flag == 0:
                        ip = self._find_begin(body, ip) + 1
                    else:
                        ip += 1
                    continue

                if upper == "WHILE":
                    flag = self.pop()
                    if flag == 0:
                        ip = self._find_repeat(body, ip) + 1
                    else:
                        ip += 1
                    continue

                if upper == "REPEAT":
                    ip = self._find_begin(body, ip)
                    continue

                # --- RECURSE ---
                if upper == "RECURSE":
                    self._execute_body(body)
                    ip += 1
                    continue

                # --- Strings in compiled words ---
                if upper == '."':
                    ip += 1
                    if ip < len(body):
                        self.emit(str(body[ip]))
                    ip += 1
                    continue

                if upper == 'S"':
                    ip += 1
                    if ip < len(body):
                        s = str(body[ip])
                        self.push(s)
                        self.push(len(s))
                    ip += 1
                    continue

                if upper == 'ABORT"':
                    ip += 1
                    if ip < len(body):
                        msg = str(body[ip])
                        flag = self.pop()
                        if flag != 0:
                            raise ForthError(msg)
                    ip += 1
                    continue

                # --- Dictionary lookup ---
                if upper in self.dictionary:
                    entry = self.dictionary[upper]
                    if callable(entry):
                        entry()
                    elif isinstance(entry, list):
                        self._execute_body(entry)
                    ip += 1
                    continue

                raise ForthError(f"Unknown word: {upper}")
            else:
                raise ForthError(f"Invalid instruction: {instr}")

    # -- Control flow helpers -----------------------------------------------

    def _find_branch(self, body, ip, kind):
        """From IF at ip, find matching ELSE or THEN."""
        depth = 1
        ip += 1
        while ip < len(body):
            tok = body[ip] if isinstance(body[ip], str) else ""
            if tok == "IF":
                depth += 1
            elif tok == "ELSE" and depth == 1:
                return ip + 1
            elif tok == "THEN":
                depth -= 1
                if depth == 0:
                    return ip + 1
            ip += 1
        raise ForthError(f"Unmatched {kind}")

    def _find_else_end(self, body, ip):
        """From ELSE at ip, find matching THEN."""
        depth = 1
        ip += 1
        while ip < len(body):
            tok = body[ip] if isinstance(body[ip], str) else ""
            if tok == "IF":
                depth += 1
            elif tok == "THEN":
                depth -= 1
                if depth == 0:
                    return ip + 1
            ip += 1
        raise ForthError("Unmatched ELSE")

    def _find_do(self, body, ip):
        """From LOOP at ip, find matching DO (scanning backwards)."""
        depth = 1
        ip -= 1
        while ip >= 0:
            tok = body[ip] if isinstance(body[ip], str) else ""
            if tok in ("LOOP", "+LOOP"):
                depth += 1
            elif tok == "DO":
                depth -= 1
                if depth == 0:
                    return ip
            ip -= 1
        raise ForthError("Unmatched LOOP")

    def _find_loop(self, body, ip):
        """From LEAVE at ip, find matching LOOP or +LOOP (scanning forwards)."""
        depth = 1
        ip += 1
        while ip < len(body):
            tok = body[ip] if isinstance(body[ip], str) else ""
            if tok == "DO":
                depth += 1
            elif tok in ("LOOP", "+LOOP"):
                depth -= 1
                if depth == 0:
                    return ip
            ip += 1
        raise ForthError("Unmatched LEAVE")

    def _find_begin(self, body, ip):
        """From UNTIL/REPEAT at ip, find matching BEGIN (scanning backwards)."""
        depth = 1
        ip -= 1
        while ip >= 0:
            tok = body[ip] if isinstance(body[ip], str) else ""
            if tok in ("UNTIL", "REPEAT"):
                depth += 1
            elif tok == "BEGIN":
                depth -= 1
                if depth == 0:
                    return ip
            ip -= 1
        raise ForthError("Unmatched BEGIN")

    def _find_repeat(self, body, ip):
        """From WHILE at ip, find matching REPEAT (scanning forwards)."""
        depth = 1
        ip += 1
        while ip < len(body):
            tok = body[ip] if isinstance(body[ip], str) else ""
            if tok == "BEGIN":
                depth += 1
            elif tok == "REPEAT":
                depth -= 1
                if depth == 0:
                    return ip
            ip += 1
        raise ForthError("Unmatched WHILE")

    # -- Primitives ---------------------------------------------------------

    def _install_primitives(self):
        d = self.dictionary

        # --- Stack manipulation ---
        d["DUP"] = lambda: self.push(self.peek())
        d["DROP"] = lambda: self.pop()
        d["SWAP"] = lambda: self._swap()
        d["OVER"] = lambda: self._over()
        d["ROT"] = lambda: self._rot()
        d["-ROT"] = lambda: self._nrot()
        d["NIP"] = lambda: self._nip()
        d["TUCK"] = lambda: self._tuck()
        d["2DUP"] = lambda: self._2dup()
        d["2DROP"] = lambda: self._2drop()
        d["2SWAP"] = lambda: self._2swap()
        d["2OVER"] = lambda: self._2over()
        d["?DUP"] = lambda: self.push(self.peek()) if self.peek() != 0 else None
        d["DEPTH"] = lambda: self.push(len(self.data_stack))
        d["PICK"] = lambda: self._pick()
        d["ROLL"] = lambda: self._roll()

        # --- Arithmetic ---
        d["+"] = lambda: self.push(self.pop() + self.pop())
        d["-"] = lambda: self._sub()
        d["*"] = lambda: self.push(self.pop() * self.pop())
        d["/"] = lambda: self._div()
        d["MOD"] = lambda: self._mod()
        d["/MOD"] = lambda: self._divmod()
        d["*/"] = lambda: self._starslash()
        d["*/MOD"] = lambda: self._starslashmod()
        d["NEGATE"] = lambda: self.push(-self.pop())
        d["ABS"] = lambda: self.push(abs(self.pop()))
        d["MIN"] = lambda: self.push(min(self.pop(), self.pop()))
        d["MAX"] = lambda: self.push(max(self.pop(), self.pop()))
        d["1+"] = lambda: self.push(self.pop() + 1)
        d["1-"] = lambda: self.push(self.pop() - 1)
        d["2+"] = lambda: self.push(self.pop() + 2)
        d["2-"] = lambda: self.push(self.pop() - 2)
        d["2*"] = lambda: self.push(self.pop() * 2)
        d["2/"] = lambda: self.push(self.pop() // 2)

        # --- Bitwise ---
        d["AND"] = lambda: self.push(self.pop() & self.pop())
        d["OR"] = lambda: self.push(self.pop() | self.pop())
        d["XOR"] = lambda: self.push(self.pop() ^ self.pop())
        d["INVERT"] = lambda: self.push(~self.pop())
        d["LSHIFT"] = lambda: self._lshift()
        d["RSHIFT"] = lambda: self._rshift()

        # --- Comparison ---
        d["="] = lambda: self.push(-1 if self.pop() == self.pop() else 0)
        d["<>"] = lambda: self.push(-1 if self.pop() != self.pop() else 0)
        d["<"] = lambda: self._lt()
        d[">"] = lambda: self._gt()
        d["<="] = lambda: self._le()
        d[">="] = lambda: self._ge()
        d["0="] = lambda: self.push(-1 if self.pop() == 0 else 0)
        d["0<"] = lambda: self.push(-1 if self.pop() < 0 else 0)
        d["0>"] = lambda: self.push(-1 if self.pop() > 0 else 0)
        d["0<>"] = lambda: self.push(-1 if self.pop() != 0 else 0)
        d["U<"] = lambda: self._ult()
        d["U>"] = lambda: self._ugt()
        d["TRUE"] = lambda: self.push(-1)
        d["FALSE"] = lambda: self.push(0)

        # --- Return stack ---
        d[">R"] = lambda: self.rpush(self.pop())
        d["R>"] = lambda: self.push(self.rpop())
        d["R@"] = lambda: self.push(self.return_stack[-1] if self.return_stack else (_ for _ in ()).throw(ForthError("Return stack underflow")))
        d["I"] = lambda: self._loop_index()
        d["J"] = lambda: self._loop_j()

        # --- Memory ---
        d["!"] = lambda: self._store()
        d["@"] = lambda: self._fetch()
        d["+!"] = lambda: self._plus_store()
        d["C!"] = lambda: self._store()  # simplified: same as !
        d["C@"] = lambda: self._fetch()  # simplified: same as @

        # --- I/O ---
        d["."] = lambda: self.emit(f"{self.pop()} ")
        d["U."] = lambda: self.emit(f"{self.pop() & 0xFFFFFFFF} ")
        d[".S"] = lambda: self._dot_s()
        d["EMIT"] = lambda: self.emit(chr(self.pop()))
        d["CR"] = lambda: self.emit("\n")
        d["SPACE"] = lambda: self.emit(" ")
        d["SPACES"] = lambda: self.emit(" " * self.pop())
        d["BL"] = lambda: self.push(32)
        d["KEY"] = lambda: self._key()
        d[".R"] = lambda: self._dot_r()
        d["TYPE"] = lambda: self._type()

        # --- Variables / Constants ---
        d["VARIABLE"] = lambda: self._variable()
        d["CONSTANT"] = lambda: self._constant()
        d["VALUE"] = lambda: self._value()
        d["TO"] = lambda: self._to()
        d["ALLOT"] = lambda: self._allot()
        d["CELLS"] = lambda: self.push(self.pop() * 1)  # cells are 1 unit in our model
        d[","] = lambda: self._comma()
        d["HERE"] = lambda: self.push(self.next_allot_addr)
        d["CREATE"] = lambda: self._create()

        # --- Numeric base ---
        d["DECIMAL"] = lambda: setattr(self, "base", 10)
        d["HEX"] = lambda: setattr(self, "base", 16)
        d["OCTAL"] = lambda: setattr(self, "base", 8)
        d["BINARY"] = lambda: setattr(self, "base", 2)
        d["BASE"] = lambda: self.push(id(self))  # placeholder address

        # --- Miscellaneous ---
        d["WORDS"] = lambda: self._words()
        d["BYE"] = lambda: (_ for _ in ()).throw(ForthExit())
        d["SEE"] = lambda: self._see()
        d["PAGE"] = lambda: self.emit("\033[2J\033[H")
        d["UNUSED"] = lambda: self.push(999999)

        # --- String ---
        d["COUNT"] = lambda: None  # simplified
        d["CHAR"] = lambda: None  # handled in tokenizer

        # --- File loading ---
        d["INCLUDE"] = lambda: self._include()

    # -- Primitive implementations ------------------------------------------

    def _swap(self):
        b, a = self.pop(), self.pop()
        self.push(b)
        self.push(a)

    def _over(self):
        b, a = self.pop(), self.pop()
        self.push(a)
        self.push(b)
        self.push(a)

    def _rot(self):
        c, b, a = self.pop(), self.pop(), self.pop()
        self.push(b)
        self.push(c)
        self.push(a)

    def _nrot(self):
        c, b, a = self.pop(), self.pop(), self.pop()
        self.push(c)
        self.push(a)
        self.push(b)

    def _nip(self):
        b, a = self.pop(), self.pop()
        self.push(b)

    def _tuck(self):
        b, a = self.pop(), self.pop()
        self.push(b)
        self.push(a)
        self.push(b)

    def _2dup(self):
        b, a = self.pop(), self.pop()
        self.push(a)
        self.push(b)
        self.push(a)
        self.push(b)

    def _2drop(self):
        self.pop()
        self.pop()

    def _2swap(self):
        d, c, b, a = self.pop(), self.pop(), self.pop(), self.pop()
        self.push(c)
        self.push(d)
        self.push(a)
        self.push(b)

    def _2over(self):
        d, c, b, a = self.pop(), self.pop(), self.pop(), self.pop()
        self.push(a)
        self.push(b)
        self.push(c)
        self.push(d)
        self.push(a)
        self.push(b)

    def _pick(self):
        n = self.pop()
        if n >= len(self.data_stack):
            raise ForthError("PICK out of range")
        self.push(self.data_stack[-(n + 1)])

    def _roll(self):
        n = self.pop()
        if n >= len(self.data_stack):
            raise ForthError("ROLL out of range")
        if n > 0:
            item = self.data_stack[-(n + 1)]
            del self.data_stack[-(n + 1)]
            self.push(item)

    def _sub(self):
        b, a = self.pop(), self.pop()
        self.push(a - b)

    def _div(self):
        b, a = self.pop(), self.pop()
        if b == 0:
            raise ForthError("Division by zero")
        # Forth uses floored division
        self.push(int(a // b) if isinstance(a, int) and isinstance(b, int) else a / b)

    def _mod(self):
        b, a = self.pop(), self.pop()
        if b == 0:
            raise ForthError("Division by zero")
        self.push(a % b)

    def _divmod(self):
        b, a = self.pop(), self.pop()
        if b == 0:
            raise ForthError("Division by zero")
        self.push(a % b)
        self.push(int(a // b))

    def _starslash(self):
        c, b, a = self.pop(), self.pop(), self.pop()
        if c == 0:
            raise ForthError("Division by zero")
        self.push(int((a * b) // c))

    def _starslashmod(self):
        c, b, a = self.pop(), self.pop(), self.pop()
        if c == 0:
            raise ForthError("Division by zero")
        product = a * b
        self.push(product % c)
        self.push(int(product // c))

    def _lshift(self):
        n, val = self.pop(), self.pop()
        self.push(val << n)

    def _rshift(self):
        n, val = self.pop(), self.pop()
        self.push(val >> n)

    def _lt(self):
        b, a = self.pop(), self.pop()
        self.push(-1 if a < b else 0)

    def _gt(self):
        b, a = self.pop(), self.pop()
        self.push(-1 if a > b else 0)

    def _le(self):
        b, a = self.pop(), self.pop()
        self.push(-1 if a <= b else 0)

    def _ge(self):
        b, a = self.pop(), self.pop()
        self.push(-1 if a >= b else 0)

    def _ult(self):
        b, a = self.pop(), self.pop()
        self.push(-1 if (a & 0xFFFFFFFF) < (b & 0xFFFFFFFF) else 0)

    def _ugt(self):
        b, a = self.pop(), self.pop()
        self.push(-1 if (a & 0xFFFFFFFF) > (b & 0xFFFFFFFF) else 0)

    def _loop_index(self):
        if len(self.return_stack) < 2:
            raise ForthError("I outside DO..LOOP")
        self.push(self.return_stack[-2])

    def _loop_j(self):
        if len(self.return_stack) < 4:
            raise ForthError("J outside nested DO..LOOP")
        self.push(self.return_stack[-4])

    def _store(self):
        addr = self.pop()
        val = self.pop()
        if isinstance(addr, str):
            self.variables[addr] = val
        else:
            self.memory[addr] = val

    def _fetch(self):
        addr = self.pop()
        if isinstance(addr, str):
            self.push(self.variables.get(addr, 0))
        else:
            self.push(self.memory.get(addr, 0))

    def _plus_store(self):
        addr = self.pop()
        val = self.pop()
        if isinstance(addr, str):
            self.variables[addr] = self.variables.get(addr, 0) + val
        else:
            self.memory[addr] = self.memory.get(addr, 0) + val

    def _dot_s(self):
        depth = len(self.data_stack)
        self.emit(f"<{depth}> ")
        for item in self.data_stack:
            self.emit(f"{item} ")

    def _key(self):
        ch = sys.stdin.read(1)
        self.push(ord(ch) if ch else 0)

    def _dot_r(self):
        width = self.pop()
        val = self.pop()
        s = str(val)
        self.emit(s.rjust(width))

    def _type(self):
        length = self.pop()
        addr = self.pop()
        if isinstance(addr, str):
            self.emit(addr[:length])
        else:
            self.emit(str(addr))

    def _variable(self):
        """VARIABLE name — create a variable."""
        # This is a meta-word: it reads the next token from input
        # We handle this through a deferred mechanism
        self._pending_action = ("VARIABLE",)

    def _constant(self):
        """CONSTANT name — create a constant."""
        self._pending_action = ("CONSTANT", self.pop())

    def _value(self):
        """VALUE name — like CONSTANT but mutable with TO."""
        self._pending_action = ("VALUE", self.pop())

    def _to(self):
        """TO name — update a VALUE."""
        self._pending_action = ("TO",)

    def _allot(self):
        n = self.pop()
        self.next_allot_addr += n

    def _comma(self):
        val = self.pop()
        self.memory[self.next_allot_addr] = val
        self.next_allot_addr += 1

    def _create(self):
        """CREATE name — create a word that pushes its data address."""
        self._pending_action = ("CREATE",)

    def _words(self):
        words = sorted(self.dictionary.keys())
        line = ""
        for w in words:
            if len(line) + len(w) + 1 > 72:
                self.emit(line + "\n")
                line = w
            else:
                line = (line + " " + w) if line else w
        if line:
            self.emit(line + "\n")

    def _see(self):
        """SEE word — decompile a word."""
        self._pending_action = ("SEE",)

    def _include(self):
        """INCLUDE filename — load and interpret a file."""
        self._pending_action = ("INCLUDE",)

    # -- Extended interpret with meta-words ---------------------------------

    def interpret_line(self, source: str):
        """Interpret a line, handling meta-words that consume the next token."""
        tokens = self.tokenize(source)
        i = 0
        while i < len(tokens):
            self._pending_action = None

            # Execute one token at a time so we can intercept pending actions
            remaining = tokens[i:]
            single = [remaining[0]]

            # Special: if we're compiling, just feed everything to the compiler
            if self.compiling:
                self._execute_tokens(tokens[i:])
                return

            # Handle string literals that consume next token
            upper = remaining[0].upper()
            if upper in ('."', 'S"', 'ABORT"') and len(remaining) > 1:
                self._execute_tokens(remaining[:2])
                i += 2
                continue

            # Handle : definition
            if upper == ":":
                self._execute_tokens(tokens[i:])
                return

            self._execute_tokens(single)

            if self._pending_action:
                action = self._pending_action
                self._pending_action = None
                i += 1
                if i >= len(tokens):
                    raise ForthError(f"{action[0]} requires a name argument")
                name = tokens[i].upper()

                if action[0] == "VARIABLE":
                    addr = f"__var_{name}"
                    self.variables[addr] = 0
                    self.dictionary[name] = lambda a=addr: self.push(a)
                elif action[0] == "CONSTANT":
                    val = action[1]
                    self.dictionary[name] = lambda v=val: self.push(v)
                elif action[0] == "VALUE":
                    val = action[1]
                    storage_key = f"__val_{name}"
                    self.variables[storage_key] = val
                    self.dictionary[name] = lambda k=storage_key: self.push(self.variables[k])
                elif action[0] == "TO":
                    val = self.pop()
                    storage_key = f"__val_{name}"
                    self.variables[storage_key] = val
                elif action[0] == "CREATE":
                    addr = self.next_allot_addr
                    self.dictionary[name] = lambda a=addr: self.push(a)
                elif action[0] == "SEE":
                    if name in self.dictionary:
                        entry = self.dictionary[name]
                        if isinstance(entry, list):
                            self.emit(f": {name}  ")
                            for tok in entry:
                                if isinstance(tok, tuple):
                                    if tok[0] == "LIT":
                                        self.emit(f"{tok[1]} ")
                                    else:
                                        self.emit(f"{tok} ")
                                else:
                                    self.emit(f"{tok} ")
                            self.emit(";\n")
                        else:
                            self.emit(f"{name} is a primitive\n")
                    else:
                        raise ForthError(f"Unknown word: {name}")
                elif action[0] == "INCLUDE":
                    filename = tokens[i]  # preserve original case for filenames
                    self.load_file(filename)

            i += 1

    # -- File loading -------------------------------------------------------

    def load_file(self, filename: str):
        """Load and interpret a Forth source file."""
        if not os.path.exists(filename):
            raise ForthError(f"File not found: {filename}")
        with open(filename, "r") as f:
            source = f.read()
        self.interpret_line(source)

    # -- Standard library (defined in Forth itself) -------------------------

    def load_stdlib(self):
        """Load standard library definitions written in Forth."""
        stdlib = r"""
: STAR   42 EMIT ;
: STARS  0 DO STAR LOOP ;

: ?      @ . ;

: WITHIN  ( n lo hi -- flag )  OVER - >R - R> U< ;

: CHAR+  1+ ;
: CHARS  ;

: CELL+  1+ ;

: FILL   ( addr n char -- )  -ROT 0 DO 2DUP I + SWAP ! LOOP 2DROP ;
: ERASE  ( addr n -- )  0 FILL ;
"""
        for line in stdlib.strip().split("\n"):
            line = line.strip()
            if line:
                try:
                    self.interpret_line(line)
                except ForthError:
                    pass  # skip lines that don't work in isolation


# ---------------------------------------------------------------------------
# REPL
# ---------------------------------------------------------------------------

BANNER = r"""
  ____          _   _       ___       _                          _
 |  _ \ _   _  | | | |__   |_ _|_ __ | |_ ___ _ __ _ __  _ __ ___| |_ ___ _ __
 | |_) | | | | | | | '_ \   | || '_ \| __/ _ \ '__| '_ \| '__/ _ \ __/ _ \ '__|
 |  __/| |_| | |_| | | | |  | || | | | ||  __/ |  | |_) | | |  __/ ||  __/ |
 |_|    \__, |_(_)_|_| |_| |___|_| |_|\__\___|_|  | .__/|_|  \___|\__\___|_|
        |___/                                      |_|

  PyForth Interpreter v1.0
  Type WORDS to list available words, BYE to exit.
"""


def run_repl():
    """Run the interactive Forth REPL."""
    vm = ForthVM()
    vm.load_stdlib()

    print(BANNER)

    # Load any files specified on command line
    for filename in sys.argv[1:]:
        if filename.startswith("-"):
            continue
        try:
            vm.load_file(filename)
            print(f"  Loaded: {filename}")
        except ForthError as e:
            print(f"  Error loading {filename}: {e}")

    while True:
        try:
            prompt = "  ok\n> " if not vm.compiling else "  compiled\n> "
            line = input(prompt)
            if not line.strip():
                continue
            vm.interpret_line(line)
        except ForthExit:
            print("\nBye!")
            break
        except ForthError as e:
            print(f"  Error: {e}")
            vm.compiling = False
            vm.current_def_name = None
            vm.current_def_body = None
            vm.data_stack.clear()
            vm.return_stack.clear()
        except EOFError:
            print("\nBye!")
            break
        except KeyboardInterrupt:
            print("\n  Interrupted. Type BYE to exit.")
            vm.compiling = False
            vm.data_stack.clear()
            vm.return_stack.clear()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    run_repl()
