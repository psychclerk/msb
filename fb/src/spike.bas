'' ABasic FreeBASIC port - Phase 0 spike.
''
'' Proves the D2 no-exception design on a real fbc build: a tiny expression
'' lexer/parser/evaluator where every fallible call site carries the one-line
'' guard (`If it->fail Then Return v`), division-by-zero unwinds as a
'' fail-code, TRY/CATCH recovers from it, and EXIT FOR is the same mechanism.
''
'' Compile + run:  ../build.sh   (or build.bat on Windows)

#include once "err.bi"
#include once "value.bi"

'' --- tokens ---------------------------------------------------------------

Const TK_END = 0
Const TK_INT = 1
Const TK_FLOAT = 2
Const TK_STR = 3
Const TK_PLUS = 4
Const TK_MINUS = 5
Const TK_STAR = 6
Const TK_SLASH = 7
Const TK_LPAREN = 8
Const TK_RPAREN = 9

Type Token
    kind As Integer
    ln As Integer
    i As LongInt
    d As Double
    text As WString Ptr
End Type

Declare Function evalExpr(it As Interp Ptr, toks() As Token, Byref p As Integer) As Value

Sub tokenize(it As Interp Ptr, Byref src As Const WString, toks() As Token, Byref n As Integer, Byval baseLine As Integer = 1)
    Dim cur As Integer = 1
    Dim curLine As Integer = baseLine
    Dim length As Integer = Len(src)
    n = 0
    Do While cur <= length
        Dim ch As Long = Asc(src, cur)
        Select Case ch
            Case 32, 9
                cur += 1
            Case 10
                curLine += 1
                cur += 1
            Case 34                       ' string literal, no escapes in spike
                Dim j As Integer = cur + 1
                Do While j <= length AndAlso Asc(src, j) <> 34
                    j += 1
                Loop
                toks(n).kind = TK_STR
                toks(n).ln = curLine
                toks(n).text = wstrNew(Mid(src, cur + 1, j - cur - 1))
                n += 1
                cur = j + 1
            Case 43                       ' +
                toks(n).kind = TK_PLUS: toks(n).ln = curLine: n += 1: cur += 1
            Case 45                       ' -
                toks(n).kind = TK_MINUS: toks(n).ln = curLine: n += 1: cur += 1
            Case 42                       ' *
                toks(n).kind = TK_STAR: toks(n).ln = curLine: n += 1: cur += 1
            Case 47                       ' /
                toks(n).kind = TK_SLASH: toks(n).ln = curLine: n += 1: cur += 1
            Case 40                       ' (
                toks(n).kind = TK_LPAREN: toks(n).ln = curLine: n += 1: cur += 1
            Case 41                       ' )
                toks(n).kind = TK_RPAREN: toks(n).ln = curLine: n += 1: cur += 1
            Case Else
                If ch >= 48 AndAlso ch <= 57 Then
                    Dim j As Integer = cur
                    Dim isFloat As Integer = 0
                    Do While j <= length
                        Dim c2 As Long = Asc(src, j)
                        If c2 >= 48 AndAlso c2 <= 57 Then
                            j += 1
                        ElseIf c2 = 46 AndAlso isFloat = 0 Then
                            isFloat = 1
                            j += 1
                        Else
                            Exit Do
                        End If
                    Loop
                    Dim text As WString Ptr = wstrNew(Mid(src, cur, j - cur))
                    toks(n).kind = IIf(isFloat, TK_FLOAT, TK_INT)
                    toks(n).ln = curLine
                    If isFloat Then
                        toks(n).d = Val(*text)
                    Else
                        toks(n).i = ValLng(*text)
                    End If
                    n += 1
                    wstrFree(text)
                    cur = j
                Else
                    fail2(it, ERR_TYPE, "unexpected character", curLine)
                    Exit Do
                End If
        End Select
    Loop
    toks(n).kind = TK_END
    toks(n).ln = curLine
    n += 1
End Sub

'' --- recursive descent with the guard pattern ------------------------------

Function evalAtom(it As Interp Ptr, toks() As Token, Byref p As Integer) As Value
    Dim tok As Token = toks(p)
    Select Case tok.kind
        Case TK_INT
            p += 1
            Return vInt(tok.i)
        Case TK_FLOAT
            p += 1
            Return vFloat(tok.d)
        Case TK_STR
            p += 1
            Dim v As Value
            v.tag = VAL_STR
            v.s = tok.text
            tok.text = 0
            Return v
        Case TK_LPAREN
            p += 1
            Dim v As Value = evalExpr(it, toks(), p)
            If it->fail Then Return v
            If toks(p).kind = TK_RPAREN Then
                p += 1
            Else
                fail2(it, ERR_TYPE, "expected )", tok.ln)
            End If
            Return v
        Case Else
            fail2(it, ERR_TYPE, "unexpected token", tok.ln)
            Return vnullv()
    End Select
End Function

Function evalTerm(it As Interp Ptr, toks() As Token, Byref p As Integer) As Value
    Dim lhs As Value = evalAtom(it, toks(), p)
    If it->fail Then Return lhs
    Do While toks(p).kind = TK_STAR OrElse toks(p).kind = TK_SLASH
        Dim op As Integer = toks(p).kind
        Dim atLine As Integer = toks(p).ln
        p += 1
        Dim rhs As Value = evalAtom(it, toks(), p)
        If it->fail Then Return lhs
        If op = TK_STAR Then
            lhs = numMul(lhs, rhs)
        Else
            lhs = numDiv(it, lhs, rhs, atLine)
        End If
        If it->fail Then Return lhs
    Loop
    Return lhs
End Function

Function evalExpr(it As Interp Ptr, toks() As Token, Byref p As Integer) As Value
    Dim lhs As Value = evalTerm(it, toks(), p)
    If it->fail Then Return lhs
    Do While toks(p).kind = TK_PLUS OrElse toks(p).kind = TK_MINUS
        Dim op As Integer = toks(p).kind
        p += 1
        Dim rhs As Value = evalTerm(it, toks(), p)
        If it->fail Then Return lhs
        If op = TK_PLUS Then
            If lhs.tag = VAL_STR AndAlso rhs.tag = VAL_STR Then
                lhs = strConcat(lhs, rhs)
            ElseIf isNum(lhs) AndAlso isNum(rhs) Then
                lhs = numPlus(lhs, rhs)
            Else
                fail2(it, ERR_TYPE, "cannot join these operands", toks(p).ln)
                Return lhs
            End If
        Else
            lhs = numSub(lhs, rhs)
        End If
        If it->fail Then Return lhs
    Loop
    Return lhs
End Function

'' --- TRY/CATCH and EXIT, both as fail-codes --------------------------------

Sub evalLine(it As Interp Ptr, Byref src As Const WString, Byval atLine As Integer)
    Dim toks(0 To 63) As Token
    Dim n As Integer = 0
    tokenize(it, src, toks(), n, atLine)
    Dim p As Integer = 0
    Dim v As Value = evalExpr(it, toks(), p)
    If it->fail Then Return
    Select Case v.tag
        Case VAL_INT
            Print "  => "; v.i
        Case VAL_FLOAT
            Print "  => "; v.d
        Case VAL_STR
            Print "  => "; Str(*v.s)
        Case Else
            Print "  => NULL"
    End Select
End Sub

Sub runTry(it As Interp Ptr, Byref src As Const WString, Byval atLine As Integer)
    evalLine(it, src, atLine)
    If it->fail = 0 Then Return
    '' catch: clear the slot, report, keep running
    Print "  caught "; errKindName(it->errKind); ": "; Str(*it->errMsg); _
          " (line "; it->errLine; ")"
    clearErr(it)
End Sub

Sub demoExitFor(it As Interp Ptr)
    Dim total As Value = vInt(0)
    Dim i As LongInt = 1
    Do While i <= 10
        If i = 4 Then
            fail2(it, ERR_BREAK, "FOR", 0)
        Else
            total = numPlus(total, vInt(i))
        End If
        If it->fail Then
            If it->errKind = ERR_BREAK AndAlso *it->errMsg = "FOR" Then
                clearErr(it)
                Exit Do
            End If
            Print "  unexpected signal: "; errKindName(it->errKind)
            clearErr(it)
            Return
        End If
        i += 1
    Loop
    Print "  exit-for sum (1..3) = "; total.i
End Sub

'' --- main -------------------------------------------------------------------

Dim Shared it As Interp

Print "ABasic FreeBASIC port - Phase 0 spike (fbc 1.10.1, D1 UTF-16 strings, D2 fail-slot)"
Print

evalLine(@it, "1 + 2 * 3", 1)
evalLine(@it, "(1 + 2) * 3", 2)
evalLine(@it, "6 / 4", 3)
evalLine(@it, """ab"" + ""cd"" + ""ef""", 4)
Print

Print "TRY / CATCH (error unwinds via the guard chain, then recovers):"
runTry(@it, "10 / 0", 5)
runTry(@it, "1 + (2 + ", 6)
runTry(@it, "7 * 6", 7)
If it.fail Then
    Print "FAIL: error escaped TRY"
    End 1
End If
Print

Print "EXIT FOR as a fail-code:"
demoExitFor(@it)
If it.fail Then
    Print "FAIL: signal escaped the loop"
    End 1
End If

Print
Print "spike ok"
