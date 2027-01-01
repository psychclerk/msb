'' ABasic (FreeBASIC port) - error kinds and the fail-slot, Phase-0 spike.
''
'' D2 (decided): FreeBASIC has no exceptions, so ABasic's TRY/CATCH, error
'' kinds and loop signals (EXIT/CONTINUE) are all fail-codes carried in the
'' interpreter slot. Every evaluator function ends fallible call sites with
'' the one-line guard:
''
''     v = evalSomething(it, ...)
''     If it->fail Then Return v
''
'' The guard chain unwinds recursion the way a raise would; TRY, loops and
'' the top level inspect it->errKind and recover.

#pragma once

'' Shared wstring helpers (used by err.bi and value.bi).
Function wstrNew(Byref text As Const WString) As WString Ptr
    Dim p As WString Ptr = CAllocate((Len(text) + 1) * SizeOf(WString))
    *p = text
    Return p
End Function

Function wstrFree(p As WString Ptr) As Integer
    If p <> 0 Then Deallocate(p)
    Return 0
End Function

Const ERR_NONE = 0
Const ERR_TYPE = 1
Const ERR_DIVZERO = 2
Const ERR_INDEX = 3
Const ERR_BREAK = 4
Const ERR_CONTINUE = 5

Const ERRKIND_NAME_TYPE = "TypeException"
Const ERRKIND_NAME_DIVZERO = "DivisionByZeroException"
Const ERRKIND_NAME_INDEX = "IndexException"
Const ERRKIND_NAME_BREAK = "BreakSignal"
Const ERRKIND_NAME_CONTINUE = "ContinueSignal"

Function errKindName(Byval kind As Integer) As String
    Select Case kind
        Case ERR_TYPE: Return ERRKIND_NAME_TYPE
        Case ERR_DIVZERO: Return ERRKIND_NAME_DIVZERO
        Case ERR_INDEX: Return ERRKIND_NAME_INDEX
        Case ERR_BREAK: Return ERRKIND_NAME_BREAK
        Case ERR_CONTINUE: Return ERRKIND_NAME_CONTINUE
    End Select
    Return "?"
End Function

Type Interp
    fail As Integer
    errKind As Integer
    errMsg As WString Ptr
    errLine As Integer
End Type

Sub fail2(it As Interp Ptr, Byval kind As Integer, Byref msg As Const WString, Byval atLine As Integer)
    it->fail = 1
    it->errKind = kind
    If it->errMsg <> 0 Then wstrFree(it->errMsg)
    it->errMsg = wstrNew(msg)
    it->errLine = atLine
End Sub

Sub clearErr(it As Interp Ptr)
    it->fail = 0
    it->errKind = ERR_NONE
    If it->errMsg <> 0 Then
        wstrFree(it->errMsg)
        it->errMsg = 0
    End If
    it->errLine = 0
End Sub
