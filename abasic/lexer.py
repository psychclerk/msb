"""Lexer for ABasic.

Produces a flat token stream. Keywords are case-insensitive and resolved to
canonical upper-case names; identifiers keep their exact spelling because
they are case-sensitive. Newlines and semicolons are significant (statement
terminators), comments start with a single quote.
"""

from __future__ import annotations

from dataclasses import dataclass

from .errors import LexerError

KEYWORDS = {
    "DEFINT", "DEFNUM", "DEFSTR", "DEFBOOL", "DEFLIST", "DEFDICT",
    "DEFBYTES", "DEFFILE", "DEFDB", "DEFDATE", "DEFTIME", "DEFDATETIME",
    "DEFOBJ",
    "CONST", "IMPORT",
    "IF", "THEN", "ELSEIF", "ELSE", "ENDIF",
    "FOR", "TO", "STEP", "NEXT",
    "WHILE", "ENDWHILE",
    "DO", "UNTIL",
    "EXIT", "CONTINUE",
    "FUNCTION", "ENDFUNCTION", "SUB", "ENDSUB",
    "SUBID", "SUBAPP", "ON",
    "TRY", "CATCH", "FINALLY", "ENDTRY",
    "RETURN", "PRINT", "OPENFILE", "CLOSEFILE", "WRITEFILE",
    "WIN", "WCONTROL",
    "AND", "OR", "NOT", "MOD",
    "TRUE", "FALSE", "NULL",
    "AS", "END", "WAIT",
    "MESSAGEBOX",
    "CLASS", "ENDCLASS", "EXTENDS", "MODULE", "ENDMODULE", "ME", "NEW",
}

# Words that name control types after WCONTROL (kept as plain identifiers,
# validated by the semantic pass).
CONTROL_TYPES = {
    "wButton", "wStatic", "wEditbox", "wEditarea", "wCheckbox",
    "wRadiobutton", "wCombobox", "wListbox", "wProgressbar", "wSlider",
    "wDatepicker", "wTimepicker", "wImage", "wListview",
    "wTreeview", "wTabcontrol", "wMarkdown", "wSpinner", "wToggle", "wHyperlink", "wColorPicker", "wFilePicker",
    "wPanel", "wStaticbox", "wSplitter", "wToolbar", "wStatusbar",
    "wCodeEditor", "wCanvas", "wBrowser", "wTimer",
    "wHbox", "wVbox", "wRichedit", "wPassword", "wMasked", "wCalendar",
}


@dataclass
class Token:
    type: str          # 'KEYWORD', 'IDENT', 'INT', 'NUMBER', 'STRING', operator, 'NEWLINE', 'EOF'
    value: object      # canonical upper-case for KEYWORD, exact text for IDENT
    line: int
    col: int

    def is_keyword(self, *names: str) -> bool:
        return self.type == "KEYWORD" and self.value in names

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Token({self.type}, {self.value!r}, line {self.line})"


_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\", "'": "'"}

OPERATORS = ["<>", ">=", "<=", "=", ">", "<", "+", "-", "*", "/", "^",
             "(", ")", "[", "]", "{", "}", ",", ";", ".", ":"]


def tokenize(source: str) -> list[Token]:
    tokens: list[Token] = []
    i = 0
    line = 1
    col = 1
    n = len(source)

    def advance(count: int = 1) -> None:
        nonlocal i, col
        i += count
        col += count

    def add(ttype: str, value: object, tline: int, tcol: int) -> None:
        tokens.append(Token(ttype, value, tline, tcol))

    while i < n:
        ch = source[i]

        if ch == "\n":
            if tokens and tokens[-1].type == "ELLIPSIS":
                tokens.pop()          # line continuation: join the lines
                advance()
                line += 1
                col = 1
                continue
            if tokens and tokens[-1].type not in ("NEWLINE",):
                add("NEWLINE", "\n", line, col)
            advance()
            line += 1
            col = 1
            continue

        if ch in " \t\r":
            advance()
            continue

        if ch == "'":  # comment to end of line
            while i < n and source[i] != "\n":
                advance()
            continue

        if ch == '"':
            if source.startswith('"""', i):
                start_line, start_col = line, col
                advance(3)
                end = source.find('"""', i)
                if end < 0:
                    raise LexerError("unterminated triple-quoted string",
                                     start_line, start_col)
                text = source[i:end]
                consumed = (end + 3) - i
                advance(consumed)
                for c in text:
                    if c == "\n":
                        line += 1
                        col = 1
                add("STRING", text, start_line, start_col)
                continue
            start_line, start_col = line, col
            advance()
            out = []
            parts = []          # interpolated-string parts
            saw_interp = False
            closed = False
            while i < n:
                c = source[i]
                if c == "\\" and i + 1 < n and source[i + 1] in _ESCAPES:
                    out.append(_ESCAPES[source[i + 1]])
                    advance(2)
                    continue
                if c == "\\" and i + 1 < n and source[i + 1] == "$":
                    out.append("$")
                    advance(2)
                    continue
                if c == "$" and i + 1 < n and source[i + 1] == "{":
                    saw_interp = True
                    advance(2)
                    expr = []
                    depth = 1
                    while i < n:
                        c = source[i]
                        if c == "{":
                            depth += 1
                        elif c == "}":
                            depth -= 1
                            if depth == 0:
                                advance()
                                break
                        if c == "\n":
                            break
                        expr.append(c)
                        advance()
                    if depth != 0 or (expr and expr[-1] == "\n"):
                        raise LexerError(
                            "unterminated ${...} interpolation", line, col)
                    parts.append(("text", "".join(out)))
                    out = []
                    parts.append(("expr", "".join(expr).strip()))
                    continue
                if c == '"':
                    advance()
                    closed = True
                    break
                if c == "\n":
                    break
                out.append(c)
                advance()
            if not closed:
                raise LexerError("unterminated string literal", start_line,
                                 start_col)
            if saw_interp:
                parts.append(("text", "".join(out)))
                add("ISTRING", parts, start_line, start_col)
            else:
                add("STRING", "".join(out), start_line, start_col)
            continue

        if ch.isdigit():
            start_line, start_col = line, col
            start = i
            while i < n and source[i].isdigit():
                advance()
            is_float = False
            if i < n and source[i] == "." and i + 1 < n and source[i + 1].isdigit():
                is_float = True
                advance()
                while i < n and source[i].isdigit():
                    advance()
            if i < n and source[i] in "eE":
                j = i + 1
                if j < n and source[j] in "+-":
                    j += 1
                if j < n and source[j].isdigit():
                    is_float = True
                    advance(j - i)
                    while i < n and source[i].isdigit():
                        advance()
            text = source[start:i]
            add("NUMBER" if is_float else "INT",
                float(text) if is_float else int(text), start_line, start_col)
            continue

        if ch.isalpha() or ch == "_":
            start_line, start_col = line, col
            start = i
            while i < n and (source[i].isalnum() or source[i] == "_"):
                advance()
            if i < n and source[i] == "$":
                advance()  # classic BASIC suffix, kept inside the identifier
            text = source[start:i]
            upper = text.upper()
            if upper in KEYWORDS:
                add("KEYWORD", upper, start_line, start_col)
            else:
                add("IDENT", text, start_line, start_col)
            continue

        if ch == "." and source.startswith("...", i):
            add("ELLIPSIS", "...", line, col)
            advance(3)
            continue

        matched = False
        for op in OPERATORS:
            if source.startswith(op, i):
                add(op, op, line, col)
                advance(len(op))
                matched = True
                break
        if not matched:
            raise LexerError(f"unexpected character {ch!r}", line, col)

    if tokens and tokens[-1].type != "NEWLINE":
        add("NEWLINE", "\n", line, col)
    add("EOF", None, line, col)
    return tokens
