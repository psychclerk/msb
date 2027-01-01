'' ABasic (FreeBASIC port) - core value type, Phase-0 spike.
''
'' D1 (decided): strings are UTF-16 internally on Windows. fbc's WSTRING is
'' UTF-16 on Windows and UTF-32 on Linux; both are code-unit indexed, which
'' is what the spike needs. The real port wraps this in a refcounted string
'' header (Phase 1); the spike uses raw allocations.

#pragma once

#include once "err.bi"

Const VAL_NULL = 0
Const VAL_BOOL = 1
Const VAL_INT = 2
Const VAL_FLOAT = 3
Const VAL_STR = 4

Type Value
    tag As Integer
    i As LongInt
    d As Double
    s As WString Ptr
End Type

Function numAsDouble(Byref v As Value) As Double
    If v.tag = VAL_FLOAT Then Return v.d
    Return CDbl(v.i)
End Function

Function vnullv() As Value
    Dim v As Value
    v.tag = VAL_NULL
    Return v
End Function

Function vInt(Byval n As LongInt) As Value
    Dim v As Value
    v.tag = VAL_INT
    v.i = n
    Return v
End Function

Function vFloat(Byval x As Double) As Value
    Dim v As Value
    v.tag = VAL_FLOAT
    v.d = x
    Return v
End Function

Function vStr(Byref text As Const WString) As Value
    Dim v As Value
    v.tag = VAL_STR
    v.s = wstrNew(text)
    Return v
End Function

Function isNum(Byref v As Value) As Integer
    Return v.tag = VAL_INT Or v.tag = VAL_FLOAT
End Function

'' Numeric + with ABasic promotion: Int op Int -> Int, else Double.
Function numPlus(Byref a As Value, Byref b As Value) As Value
    If a.tag = VAL_INT AndAlso b.tag = VAL_INT Then Return vInt(a.i + b.i)
    Return vFloat(numAsDouble(a) + numAsDouble(b))
End Function

Function numSub(Byref a As Value, Byref b As Value) As Value
    If a.tag = VAL_INT AndAlso b.tag = VAL_INT Then Return vInt(a.i - b.i)
    Return vFloat(numAsDouble(a) - numAsDouble(b))
End Function

Function numMul(Byref a As Value, Byref b As Value) As Value
    If a.tag = VAL_INT AndAlso b.tag = VAL_INT Then Return vInt(a.i * b.i)
    Return vFloat(numAsDouble(a) * numAsDouble(b))
End Function

'' ABasic division: always Double, / by zero is a runtime error.
Function numDiv(it As Any Ptr, Byref a As Value, Byref b As Value, Byval atLine As Integer) As Value
    If numAsDouble(b) = 0 Then
        fail2(it, ERR_DIVZERO, "division by zero", atLine)
        Return vnullv()
    End If
    Return vFloat(numAsDouble(a) / numAsDouble(b))
End Function

Function strConcat(Byref a As Value, Byref b As Value) As Value
    Dim p As WString Ptr = CAllocate((Len(*a.s) + Len(*b.s) + 1) * SizeOf(WString))
    *p = *a.s & *b.s
    Dim v As Value
    v.tag = VAL_STR
    v.s = p
    Return v
End Function
