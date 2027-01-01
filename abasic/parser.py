"""Recursive-descent parser for ABasic.

Grammar notes:
- Statements are terminated by newlines; ``;`` separates several statements
  on one line.
- Keywords are case-insensitive; identifiers are case-sensitive.
- Bare dotted commands (``CODE.SETLANGUAGE "txt", "ABASIC"``) and plain
  commands (``SETTEXT "txt", "Hello"``) are parsed into CommandStmt and
  dispatched by the interpreter.
"""

from __future__ import annotations

from . import ast_nodes as ast
from .errors import ParseError
from .lexer import Token, tokenize

DEF_KEYWORDS = {
    "DEFINT": "INTEGER", "DEFNUM": "NUMBER", "DEFSTR": "STRING",
    "DEFBOOL": "BOOLEAN", "DEFLIST": "LIST", "DEFDICT": "DICT",
    "DEFBYTES": "BYTES", "DEFFILE": "FILE", "DEFDB": "DB",
    "DEFDATE": "DATE", "DEFTIME": "TIME", "DEFDATETIME": "DATETIME",
    "DEFOBJ": "OBJECT",
}

TYPE_NAMES = {"INTEGER", "NUMBER", "STRING", "BOOLEAN", "DATE", "TIME",
              "DATETIME", "LIST", "DICT", "BYTES", "FILE", "DB", "OBJECT"}

# Statement keywords that take an argument list without parentheses.
COMMAND_STARTERS = {"MESSAGEBOX"}

BLOCK_ENDERS = {"ENDIF", "ENDWHILE", "ENDFUNCTION", "ENDSUB", "ENDTRY",
                "ELSE", "ELSEIF", "UNTIL", "NEXT"}


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0

    # -- token helpers ------------------------------------------------------

    def peek(self, offset: int = 0) -> Token:
        idx = min(self.pos + offset, len(self.tokens) - 1)
        return self.tokens[idx]

    def next(self) -> Token:
        tok = self.tokens[self.pos]
        if tok.type != "EOF":
            self.pos += 1
        return tok

    def error(self, message: str, tok: Token | None = None) -> ParseError:
        tok = tok or self.peek()
        span = len(str(tok.value)) if tok.value is not None else 1
        return ParseError(message, tok.line, tok.col, span)

    def expect(self, ttype: str, what: str | None = None) -> Token:
        tok = self.peek()
        if tok.type != ttype:
            wanted = what or ttype
            raise self.error(f"expected {wanted}, found {self._describe(tok)}")
        return self.next()

    def expect_keyword(self, *names: str) -> Token:
        tok = self.peek()
        if not tok.is_keyword(*names):
            raise self.error(
                f"expected {' or '.join(names)}, found {self._describe(tok)}")
        return self.next()

    @staticmethod
    def _describe(tok: Token) -> str:
        if tok.type == "EOF":
            return "end of file"
        if tok.type == "NEWLINE":
            return "end of line"
        if tok.type in ("IDENT",):
            return f"'{tok.value}'"
        if tok.type == "STRING":
            return f'string "{tok.value}"'
        return f"'{tok.value}'"

    def at_end_of_statement(self) -> bool:
        tok = self.peek()
        return tok.type in ("NEWLINE", "EOF")

    def skip_statement_separators(self) -> None:
        while True:
            tok = self.peek()
            if tok.type == "NEWLINE" or (tok.type == ";" and tok.value == ";"):
                self.next()
            else:
                break

    def accept_semicolon(self) -> bool:
        tok = self.peek()
        if tok.type == ";" and tok.value == ";":
            self.next()
            return True
        return False

    # -- entry point --------------------------------------------------------

    def parse_program(self) -> ast.Program:
        body: list = []
        while self.peek().type != "EOF":
            if self.peek().type == "NEWLINE":
                self.next()
                continue
            body.extend(self.parse_statement())
        return ast.Program(body=body)

    # -- statements ---------------------------------------------------------

    def parse_statement(self) -> list:
        """Parse one statement (possibly several, separated by ';')."""
        statements = [self.parse_single_statement()]
        while self.accept_semicolon():
            if self.at_end_of_statement():
                break
            statements.append(self.parse_single_statement())
        self.skip_statement_separators()
        return statements

    def parse_single_statement(self) -> ast.Node:
        tok = self.peek()

        if tok.type == "KEYWORD":
            kw = tok.value
            if kw in DEF_KEYWORDS:
                return self.parse_var_decl()
            if kw == "CONST":
                return self.parse_const_decl()
            if kw == "IMPORT":
                return self.parse_import()
            if kw == "IF":
                return self.parse_if()
            if kw == "FOR":
                return self.parse_for()
            if kw == "WHILE":
                return self.parse_while()
            if kw == "DO":
                return self.parse_do()
            if kw == "EXIT":
                return self.parse_exit()
            if kw == "CONTINUE":
                return self.parse_continue()
            if kw == "RETURN":
                return self.parse_return()
            if kw == "PRINT":
                if self.peek(1).type == ".":
                    return self.parse_identifier_statement()
                return self.parse_print()
            if kw == "TRY":
                return self.parse_try()
            if kw == "OPENFILE":
                return self.parse_openfile()
            if kw == "CLOSEFILE":
                return self.parse_closefile()
            if kw == "WRITEFILE":
                return self.parse_writefile()
            if kw == "WIN":
                return self.parse_win()
            if kw == "WCONTROL":
                return self.parse_wcontrol()
            if kw == "WAIT":
                tok = self.next()
                return ast.WaitStmt(line=tok.line)
            if kw == "END":
                tok = self.next()
                return ast.EndStmt(line=tok.line)
            if kw == "MESSAGEBOX":
                tok = self.next()
                args = self.parse_argument_list()
                return ast.CommandStmt(name="MESSAGEBOX", args=args, line=tok.line)
            if kw == "FUNCTION":
                return self.parse_function()
            if kw == "SUB":
                return self.parse_sub()
            if kw == "CLASS":
                return self.parse_class()
            if kw == "MODULE":
                return self.parse_module()
            if kw == "SUBID":
                return self.parse_subid()
            if kw == "ME":
                return self.parse_identifier_statement()
            if kw == "SUBAPP":
                return self.parse_subapp()
            raise self.error(f"unexpected keyword '{kw}'")

        if tok.type == "IDENT":
            return self.parse_identifier_statement()

        raise self.error(f"unexpected {self._describe(tok)}")

    # declarations

    def parse_var_decl(self) -> ast.VarDecl:
        kw = self.next()
        vtype = DEF_KEYWORDS[kw.value]
        names = []
        while True:
            tok = self.expect("IDENT", "variable name")
            names.append(tok.value)
            if self.peek().type == ",":
                self.next()
                continue
            break
        return ast.VarDecl(vtype=vtype, names=names, line=kw.line)

    def parse_const_decl(self) -> ast.ConstDecl:
        kw = self.next()
        name = self.expect("IDENT", "constant name").value
        self.expect("=", "'='")
        value = self.parse_expression()
        return ast.ConstDecl(name=name, value=value, line=kw.line)

    def parse_import(self) -> ast.ImportStmt:
        kw = self.next()
        modules = []
        while True:
            name = self.expect("IDENT", "module name").value
            while self.peek().type == ".":
                self.next()
                name += "." + self.expect("IDENT", "module name").value
            alias = None
            if self.peek().type == "KEYWORD" and self.peek().value == "AS":
                self.next()
                alias = self.expect("IDENT", "alias").value
            modules.append((name, alias))
            if self.peek().type == ",":
                self.next()
                continue
            break
        return ast.ImportStmt(modules=modules, line=kw.line)

    # control flow

    def parse_if(self) -> ast.IfStmt:
        kw = self.next()
        branches = []
        cond = self.parse_expression()
        self.expect_keyword("THEN")
        if not self.at_end_of_statement():
            # single-line form: IF cond THEN stmt [ELSE stmt]
            then_body = self.parse_statement()
            else_body = None
            tok = self.peek()
            if tok.is_keyword("ELSE"):
                self.next()
                else_body = self.parse_statement()
            return ast.IfStmt(branches=[(cond, then_body)], else_body=else_body,
                              line=kw.line)
        self.skip_statement_separators()
        then_body = []
        while not self.peek().is_keyword("ELSEIF", "ELSE", "ENDIF"):
            if self.peek().type == "EOF":
                raise self.error("expected ENDIF")
            then_body.extend(self.parse_statement())
        branches.append((cond, then_body))
        else_body = None
        while True:
            tok = self.peek()
            if tok.is_keyword("ELSEIF"):
                self.next()
                c = self.parse_expression()
                self.expect_keyword("THEN")
                self.skip_statement_separators()
                b = []
                while not self.peek().is_keyword("ELSEIF", "ELSE", "ENDIF"):
                    if self.peek().type == "EOF":
                        raise self.error("expected ENDIF")
                    b.extend(self.parse_statement())
                branches.append((c, b))
                continue
            if tok.is_keyword("ELSE"):
                self.next()
                self.skip_statement_separators()
                else_body = []
                while not self.peek().is_keyword("ENDIF"):
                    if self.peek().type == "EOF":
                        raise self.error("expected ENDIF")
                    else_body.extend(self.parse_statement())
                self.next()
                break
            self.next()  # ENDIF
            break
        return ast.IfStmt(branches=branches, else_body=else_body, line=kw.line)

    def parse_for(self) -> ast.ForStmt:
        kw = self.next()
        var = self.expect("IDENT", "loop variable").value
        self.expect("=", "'='")
        start = self.parse_expression()
        self.expect_keyword("TO")
        stop = self.parse_expression()
        step = None
        if self.peek().is_keyword("STEP"):
            self.next()
            step = self.parse_expression()
        self.skip_statement_separators()
        body = []
        while not self.peek().is_keyword("NEXT"):
            if self.peek().type == "EOF":
                raise self.error("expected NEXT")
            body.extend(self.parse_statement())
        nxt = self.next()
        if self.peek().type == "IDENT":
            self.next()  # optional loop variable after NEXT
        return ast.ForStmt(var=var, start=start, stop=stop, step=step,
                           body=body, line=nxt.line)

    def parse_while(self) -> ast.WhileStmt:
        kw = self.next()
        cond = self.parse_expression()
        self.skip_statement_separators()
        body = []
        while not self.peek().is_keyword("ENDWHILE"):
            if self.peek().type == "EOF":
                raise self.error("expected ENDWHILE")
            body.extend(self.parse_statement())
        self.next()
        return ast.WhileStmt(cond=cond, body=body, line=kw.line)

    def parse_do(self) -> ast.DoUntilStmt:
        kw = self.next()
        self.skip_statement_separators()
        body = []
        while not self.peek().is_keyword("UNTIL"):
            if self.peek().type == "EOF":
                raise self.error("expected UNTIL after DO block")
            body.extend(self.parse_statement())
        self.next()
        cond = self.parse_expression()
        return ast.DoUntilStmt(body=body, cond=cond, line=kw.line)

    def parse_exit(self) -> ast.ExitStmt:
        kw = self.next()
        which = self.expect_keyword("FOR", "WHILE", "DO").value
        return ast.ExitStmt(loop=which, line=kw.line)

    def parse_continue(self) -> ast.ContinueStmt:
        kw = self.next()
        which = self.expect_keyword("FOR", "WHILE", "DO").value
        return ast.ContinueStmt(loop=which, line=kw.line)

    def parse_return(self) -> ast.ReturnStmt:
        kw = self.next()
        value = None
        if not self.at_end_of_statement():
            value = self.parse_expression()
        return ast.ReturnStmt(value=value, line=kw.line)

    # procedures

    def parse_params(self) -> list:
        params = []
        self.expect("(", "'('")
        if self.peek().type != ")":
            while True:
                name = self.expect("IDENT", "parameter name").value
                ptype = None
                default = None
                if self.peek().is_keyword("AS"):
                    self.next()
                    t = self.next()
                    tname = t.value.upper() if t.type in ("KEYWORD", "IDENT") else None
                    if tname not in TYPE_NAMES:
                        raise self.error(f"unknown parameter type '{t.value}'", t)
                    ptype = tname
                if self.peek().type == "=":
                    self.next()
                    default = self.parse_expression()
                params.append(ast.Param(name=name, ptype=ptype, default=default))
                if self.peek().type == ",":
                    self.next()
                    continue
                break
        self.expect(")", "')'")
        return params

    def parse_function(self) -> ast.FunctionDecl:
        kw = self.next()
        name = self.expect("IDENT", "function name").value
        params = self.parse_params()
        return_type = None
        if self.peek().is_keyword("AS"):
            self.next()
            t = self.next()
            tname = t.value.upper() if t.type in ("KEYWORD", "IDENT") else None
            if tname not in TYPE_NAMES:
                raise self.error(f"unknown return type '{t.value}'", t)
            return_type = tname
        self.skip_statement_separators()
        body = []
        while not self.peek().is_keyword("ENDFUNCTION"):
            if self.peek().type == "EOF":
                raise self.error("expected ENDFUNCTION")
            body.extend(self.parse_statement())
        self.next()
        return ast.FunctionDecl(name=name, params=params, return_type=return_type,
                                body=body, line=kw.line)

    def parse_sub(self) -> ast.SubDecl:
        kw = self.next()
        name = self.expect("IDENT", "sub name").value
        params = []
        if self.peek().type == "(":
            params = self.parse_params()
        self.skip_statement_separators()
        body = []
        while not self.peek().is_keyword("ENDSUB"):
            if self.peek().type == "EOF":
                raise self.error("expected ENDSUB")
            body.extend(self.parse_statement())
        self.next()
        return ast.SubDecl(name=name, params=params, body=body, line=kw.line)

    def parse_subid(self) -> ast.EventDecl:
        kw = self.next()
        target_tok = self.peek()
        if target_tok.type == "STRING":
            target = self.next().value
        else:
            target = self.expect("IDENT", "control name").value
        self.expect_keyword("ON")
        ev = self.next()
        if ev.type not in ("IDENT", "KEYWORD"):
            raise self.error("expected event name after ON", ev)
        event = str(ev.value).upper()
        self.skip_statement_separators()
        body = []
        while not self.peek().is_keyword("ENDSUB"):
            if self.peek().type == "EOF":
                raise self.error("expected ENDSUB")
            body.extend(self.parse_statement())
        self.next()
        return ast.EventDecl(target=target, event=event, body=body, line=kw.line)

    def parse_subapp(self) -> ast.AppEventDecl:
        kw = self.next()
        self.expect_keyword("ON")
        ev = self.next()
        event = str(ev.value).upper()
        if event not in ("START", "EXIT"):
            raise self.error("SUBAPP event must be START or EXIT", ev)
        self.skip_statement_separators()
        body = []
        while not self.peek().is_keyword("ENDSUB"):
            if self.peek().type == "EOF":
                raise self.error("expected ENDSUB")
            body.extend(self.parse_statement())
        self.next()
        return ast.AppEventDecl(event=event, body=body, line=kw.line)

    # classes and modules

    def parse_class(self) -> ast.ClassDecl:
        kw = self.next()
        name = self.expect("IDENT", "class name").value
        extends = None
        if self.peek().is_keyword("EXTENDS"):
            self.next()
            extends = self.expect("IDENT", "base class name").value
        self.skip_statement_separators()
        body = []
        while not self.peek().is_keyword("ENDCLASS"):
            if self.peek().type == "EOF":
                raise self.error("expected ENDCLASS")
            body.extend(self.parse_statement())
        self.next()
        return ast.ClassDecl(name=name, extends=extends, body=body,
                             line=kw.line)

    def parse_module(self) -> ast.ModuleDecl:
        kw = self.next()
        name = self.expect("IDENT", "module name").value
        self.skip_statement_separators()
        body = []
        while not self.peek().is_keyword("ENDMODULE"):
            if self.peek().type == "EOF":
                raise self.error("expected ENDMODULE")
            body.extend(self.parse_statement())
        self.next()
        return ast.ModuleDecl(name=name, body=body, line=kw.line)

    # exceptions

    def parse_try(self) -> ast.TryStmt:
        kw = self.next()
        self.skip_statement_separators()
        body = []
        while not self.peek().is_keyword("CATCH", "FINALLY", "ENDTRY"):
            if self.peek().type == "EOF":
                raise self.error("expected CATCH, FINALLY or ENDTRY")
            body.extend(self.parse_statement())
        catches = []
        finally_body = None
        while True:
            tok = self.peek()
            if tok.is_keyword("CATCH"):
                self.next()
                t = self.next()
                tname = str(t.value)
                if t.type not in ("IDENT", "KEYWORD") or not tname[0].isupper():
                    raise self.error("expected exception type after CATCH", t)
                var = None
                if self.peek().is_keyword("AS"):
                    self.next()
                    var = self.expect("IDENT", "exception variable").value
                self.skip_statement_separators()
                cbody = []
                while not self.peek().is_keyword("CATCH", "FINALLY", "ENDTRY"):
                    if self.peek().type == "EOF":
                        raise self.error("expected CATCH, FINALLY or ENDTRY")
                    cbody.extend(self.parse_statement())
                catches.append((tname, var, cbody))
                continue
            if tok.is_keyword("FINALLY"):
                self.next()
                self.skip_statement_separators()
                finally_body = []
                while not self.peek().is_keyword("ENDTRY"):
                    if self.peek().type == "EOF":
                        raise self.error("expected ENDTRY")
                    finally_body.extend(self.parse_statement())
                self.next()
                break
            self.next()  # ENDTRY with no catches
            break
        return ast.TryStmt(body=body, catches=catches, finally_body=finally_body,
                           line=kw.line)

    # I/O and GUI statements

    def parse_openfile(self) -> ast.OpenFileStmt:
        kw = self.next()
        var = self.expect("IDENT", "file variable").value
        self.expect(",", "','")
        path = self.parse_expression()
        self.expect(",", "','")
        mode = self.parse_expression()
        return ast.OpenFileStmt(var=var, path=path, mode=mode, line=kw.line)

    def parse_closefile(self) -> ast.CloseFileStmt:
        kw = self.next()
        var = self.expect("IDENT", "file variable").value
        return ast.CloseFileStmt(var=var, line=kw.line)

    def parse_writefile(self) -> ast.WriteFileStmt:
        kw = self.next()
        var = self.expect("IDENT", "file variable").value
        self.expect(",", "','")
        value = self.parse_expression()
        return ast.WriteFileStmt(var=var, value=value, line=kw.line)

    def parse_win(self) -> ast.WinStmt:
        kw = self.next()
        name = self.parse_expression()
        width = self.parse_expression()
        height = self.parse_expression()
        title = self.parse_expression()
        return ast.WinStmt(name=name, width=width, height=height, title=title,
                           line=kw.line)

    def parse_wcontrol(self) -> ast.WControlStmt:
        kw = self.next()
        ctype_tok = self.expect("IDENT", "control type")
        ctype = ctype_tok.value
        if not ctype.startswith("w") or not ctype[1:2].isupper():
            raise self.error(
                f"unknown control type '{ctype}' (expected e.g. wButton)",
                ctype_tok)
        x = self.parse_expression()
        y = self.parse_expression()
        w = self.parse_expression()
        h = self.parse_expression()
        name = self.parse_expression()
        parent = self.parse_expression()
        return ast.WControlStmt(ctype=ctype, x=x, y=y, w=w, h=h, name=name,
                                parent=parent, line=kw.line)

    def parse_print(self) -> ast.PrintStmt:
        kw = self.next()
        args = []
        if not self.at_end_of_statement():
            args.append(self.parse_expression())
            while True:
                tok = self.peek()
                if tok.type == "," or (tok.type == ";" and tok.value == ";"):
                    self.next()
                    if self.at_end_of_statement():
                        break
                    args.append(self.parse_expression())
                else:
                    break
        return ast.PrintStmt(args=args, line=kw.line)

    # identifiers: assignment, calls, dotted commands

    def parse_identifier_statement(self) -> ast.Node:
        line = self.peek().line
        if self.peek().type == "KEYWORD" and self.peek(1).type == ".":
            start = ast.NameExpr(name=str(self.next().value), line=line)
            target = self.parse_postfix_expression(start)
        else:
            target = self.parse_postfix_expression(self.parse_primary())

        tok = self.peek()
        if tok.type == "=":
            self.next()
            value = self.parse_expression()
            return ast.Assign(target=target, value=value, line=line)

        # INPUT [prompt][,|;] target [, target...]: console input.
        if isinstance(target, ast.NameExpr) and target.name.upper() == "INPUT":
            return self.parse_input_statement(line)

        # expression statement: a call like showMessage("Hello")
        if isinstance(target, (ast.CallExpr, ast.MethodCall, ast.MemberExpr,
                               ast.IndexExpr)):
            tok = self.peek()
            if tok.type in ("NEWLINE", "EOF") or (tok.type == ";"
                                                  and tok.value == ";"):
                if isinstance(target, ast.MemberExpr) and \
                        isinstance(target.obj, ast.NameExpr):
                    path = self._dotted_path(target)
                    if path and self._is_upper_path(path):
                        return ast.CommandStmt(name=path, args=[], line=line)
                return ast.ExprStmt(expr=target, line=line)
            # e.g. `colors.ADD("x")` already consumed; anything else falls
            # through to the command parser below.

        # A bare dotted uppercase path followed by arguments: module command.
        if isinstance(target, ast.MemberExpr) and isinstance(target.obj, ast.NameExpr):
            path = self._dotted_path(target)
            if path and self._is_upper_path(path):
                args = self.parse_argument_list()
                return ast.CommandStmt(name=path, args=args, line=line)

        if isinstance(target, ast.NameExpr):
            args = self.parse_argument_list()
            if args:
                return ast.CommandStmt(name=target.name.upper(), args=args,
                                       line=line)
            # Console statements usable as bare words (but `color = ...`
            # assignments above still work, and a variable named `color`
            # reads fine in expressions).
            if target.name.upper() == "CLS":
                return ast.CommandStmt(name="CLS", args=[], line=line)
            if target.name.upper() == "COLOR":
                return ast.CommandStmt(name="COLOR", args=[], line=line)
            if target.name.upper() == "BEEP":
                return ast.CommandStmt(name="BEEP", args=[], line=line)
            if target.name.upper() == "LOCATE":
                return ast.CommandStmt(name="LOCATE", args=[], line=line)
            if target.name.upper() == "SLEEP":
                return ast.CommandStmt(name="SLEEP", args=[], line=line)
            return ast.ExprStmt(expr=target, line=line)

        raise self.error(f"unexpected {self._describe(tok)}")

    def parse_input_statement(self, line: int) -> ast.InputStmt:
        prompt = None
        question = False
        if self.peek().type == "STRING":
            prompt = self.parse_expression()
            tok = self.peek()
            if tok.type == "," or (tok.type == ";" and tok.value == ";"):
                question = tok.type == ";"
                self.next()
        targets = []
        while not self.at_end_of_statement():
            target = self.parse_postfix_expression(self.parse_primary())
            if not isinstance(target, (ast.NameExpr, ast.IndexExpr)):
                raise self.error("INPUT target must be a variable")
            targets.append(target)
            if self.peek().type == ",":
                self.next()
                if self.at_end_of_statement():
                    break
                continue
            break
        if not targets:
            raise self.error("INPUT needs at least one variable")
        return ast.InputStmt(prompt=prompt, question=question,
                             targets=targets, line=line)

    def _dotted_path(self, member: ast.MemberExpr) -> str | None:
        parts = []
        node = member
        while isinstance(node, ast.MemberExpr):
            parts.append(node.name)
            node = node.obj
        if not isinstance(node, ast.NameExpr):
            return None
        parts.append(node.name)
        return ".".join(reversed(parts)).upper()

    @staticmethod
    def _is_upper_path(path: str) -> bool:
        return all(part[0].isupper() for part in path.split("."))

    # -- argument lists (command style, comma separated) --------------------

    def parse_argument_list(self) -> list:
        args = []
        while not self.at_end_of_statement():
            if args and self.peek().type == ",":
                self.next()
                if self.at_end_of_statement():
                    break
            elif args:
                break
            args.append(self.parse_expression())
        return args

    # -- expressions --------------------------------------------------------

    def parse_expression(self):
        return self.parse_or()

    def parse_or(self):
        left = self.parse_and()
        while self.peek().is_keyword("OR"):
            tok = self.next()
            right = self.parse_and()
            left = ast.BinaryExpr(op="OR", left=left, right=right, line=tok.line)
        return left

    def parse_and(self):
        left = self.parse_not()
        while self.peek().is_keyword("AND"):
            tok = self.next()
            right = self.parse_not()
            left = ast.BinaryExpr(op="AND", left=left, right=right, line=tok.line)
        return left

    def parse_not(self):
        if self.peek().is_keyword("NOT"):
            tok = self.next()
            operand = self.parse_not()
            return ast.UnaryExpr(op="NOT", operand=operand, line=tok.line)
        return self.parse_comparison()

    def parse_comparison(self):
        left = self.parse_additive()
        tok = self.peek()
        if tok.type in ("=", "<>", ">", "<", ">=", "<="):
            self.next()
            right = self.parse_additive()
            return ast.BinaryExpr(op=tok.type, left=left, right=right,
                                  line=tok.line)
        return left

    def parse_additive(self):
        left = self.parse_term()
        while self.peek().type in ("+", "-"):
            tok = self.next()
            right = self.parse_term()
            left = ast.BinaryExpr(op=tok.type, left=left, right=right,
                                  line=tok.line)
        return left

    def parse_term(self):
        left = self.parse_unary()
        while self.peek().type in ("*", "/") or self.peek().is_keyword("MOD"):
            tok = self.next()
            op = "MOD" if tok.type == "KEYWORD" else tok.type
            right = self.parse_unary()
            left = ast.BinaryExpr(op=op, left=left, right=right, line=tok.line)
        return left

    def parse_unary(self):
        tok = self.peek()
        if tok.type == "-" or (tok.type == "+" ):
            self.next()
            operand = self.parse_unary()
            if tok.type == "+":
                return operand
            return ast.UnaryExpr(op="-", operand=operand, line=tok.line)
        return self.parse_power()

    def parse_power(self):
        base = self.parse_postfix_expression(self.parse_primary())
        if self.peek().type == "^":
            tok = self.next()
            exponent = self.parse_unary()  # right-associative, allows -n
            return ast.BinaryExpr(op="^", left=base, right=exponent, line=tok.line)
        return base

    def parse_primary(self):
        tok = self.peek()
        if tok.type == "INT":
            self.next()
            return ast.IntLit(value=tok.value, line=tok.line)
        if tok.type == "NUMBER":
            self.next()
            return ast.NumLit(value=tok.value, line=tok.line)
        if tok.type == "STRING":
            self.next()
            return ast.StrLit(value=tok.value, line=tok.line)
        if tok.type == "ISTRING":
            self.next()
            parts = []
            for kind, value in tok.value:
                if kind == "text":
                    parts.append(("text", value))
                else:
                    if not value:
                        raise self.error("empty ${} interpolation", tok)
                    sub = Parser(tokenize(value + "\n"))
                    expr = sub.parse_expression()
                    sub.skip_statement_separators()
                    if sub.peek().type != "EOF":
                        raise self.error(
                            f"invalid expression in ${{{'...'}}}", tok)
                    parts.append(("expr", expr))
            return ast.InterpString(parts=parts, line=tok.line)
        if tok.is_keyword("NEW"):
            self.next()
            name_tok = self.expect("IDENT", "class name")
            args = []
            if self.peek().type == "(":
                args = self.parse_call_args()
            return ast.NewExpr(class_name=name_tok.value, args=args,
                               line=name_tok.line)
        if tok.is_keyword("TRUE"):
            self.next()
            return ast.BoolLit(value=True, line=tok.line)
        if tok.is_keyword("FALSE"):
            self.next()
            return ast.BoolLit(value=False, line=tok.line)
        if tok.is_keyword("NULL"):
            self.next()
            return ast.NullLit(line=tok.line)
        if tok.is_keyword("INKEY", "INKEY$"):
            self.next()
            if self.peek().type == "(":
                self.next()
                self.expect(")", "')'")
            return ast.CallExpr(callee="INKEY", args=[], line=tok.line)
        if tok.is_keyword("ME"):
            self.next()
            return ast.NameExpr(name="ME", line=tok.line)
        if tok.is_keyword("PRINT") and self.peek(1).type == ".":
            self.next()
            return ast.NameExpr(name="PRINT", line=tok.line)
        if tok.type == "(":
            self.next()
            inner = self.parse_expression()
            self.expect(")", "')'")
            return inner
        if tok.type == "[":
            return self.parse_list_literal()
        if tok.type == "{":
            return self.parse_dict_literal()
        if tok.type == "IDENT" and tok.value.upper() in ("INKEY", "INKEY$"):
            self.next()
            if self.peek().type == "(":
                return ast.NameExpr(name="INKEY", line=tok.line)
            return ast.CallExpr(callee="INKEY", args=[], line=tok.line)
        if tok.type == "IDENT":
            self.next()
            return ast.NameExpr(name=tok.value, line=tok.line)
        raise self.error(f"unexpected {self._describe(tok)} in expression")

    def parse_list_literal(self) -> ast.ListLit:
        tok = self.expect("[", "'['")
        items = []
        if self.peek().type != "]":
            while True:
                items.append(self.parse_expression())
                if self.peek().type == ",":
                    self.next()
                    continue
                break
        self.expect("]", "']'")
        return ast.ListLit(items=items, line=tok.line)

    def parse_dict_literal(self) -> ast.DictLit:
        tok = self.expect("{", "'{'")
        keys, values = [], []
        if self.peek().type != "}":
            while True:
                key = self.expect("STRING", "string key")
                self.expect(":", "':'")
                keys.append(ast.StrLit(value=key.value, line=key.line))
                values.append(self.parse_expression())
                if self.peek().type == ",":
                    self.next()
                    continue
                break
        self.expect("}", "'}'")
        return ast.DictLit(keys=keys, values=values, line=tok.line)

    def parse_postfix_expression(self, expr):
        while True:
            tok = self.peek()
            if tok.type == ".":
                self.next()
                member = self.next()
                if member.type not in ("IDENT", "KEYWORD"):
                    raise self.error("expected member name after '.'", member)
                name = str(member.value)
                if self.peek().type == "(":
                    args = self.parse_call_args()
                    expr = ast.MethodCall(obj=expr, name=name, args=args,
                                          line=member.line)
                else:
                    expr = ast.MemberExpr(obj=expr, name=name, line=member.line)
                continue
            if tok.type == "[":
                self.next()
                index = self.parse_expression()
                self.expect("]", "']'")
                expr = ast.IndexExpr(obj=expr, index=index, line=tok.line)
                continue
            if tok.type == "(" and isinstance(expr, ast.NameExpr):
                args = self.parse_call_args()
                expr = ast.CallExpr(callee=expr.name, args=args, line=expr.line)
                continue
            break
        return expr

    def parse_call_args(self) -> list:
        self.expect("(", "'('")
        args = []
        if self.peek().type != ")":
            while True:
                arg = None
                tok = self.peek()
                nxt = self.peek(1)
                if (tok.type == "IDENT" and nxt.type == "="
                        and not (isinstance(tok.value, str) and tok.value.upper()
                                 in ("AND", "OR", "NOT", "MOD"))):
                    self.next()
                    self.next()
                    arg = ast.Arg(name=tok.value, value=self.parse_expression())
                else:
                    arg = ast.Arg(name=None, value=self.parse_expression())
                args.append(arg)
                if self.peek().type == ",":
                    self.next()
                    continue
                break
        self.expect(")", "')'")
        return args


def parse(source: str) -> ast.Program:
    return Parser(tokenize(source)).parse_program()
