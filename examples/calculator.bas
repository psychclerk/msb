' calculator.bas - DPI-aware GUI calculator
' Run: abasic calculator.bas
'
' GUI-first layout: the window, the controls and every event handler
' are declared at the top; the subs and functions they call come after
' WAIT. Calculator state is DEF'd up front: WAIT blocks, so handlers
' need the declarations to exist before it runs. The window is laid
' out in logical pixels on a 96-dpi grid; the backend scales
' everything for the display, so this looks right at 100%, 125%,
' 150% and 200% scaling.

' ---------------------------------------------------------------- state
DEFSTR firstNumber
DEFSTR pendingOp
DEFSTR currentInput
DEFSTR lastResult
firstNumber = ""
pendingOp = ""
currentInput = ""
lastResult = ""

' ---------------------------------------------------------------- interface
WIN "mainWindow" 300 400 "ABasic Calculator"
THEME.SET "LIGHT"

WCONTROL wEditbox 20 20 250 40 "txtDisplay" 0
SETCONTROLPROP "txtDisplay", "BGCOLOR", "#FFFFFF"
SETCONTROLPROP "txtDisplay", "FONT", "Consolas,14"

' Buttons: 7 8 9 /  |  4 5 6 *  |  1 2 3 -  |  0 C + =
WCONTROL wButton 20 80 55 45 "btn7" 0
WCONTROL wButton 85 80 55 45 "btn8" 0
WCONTROL wButton 150 80 55 45 "btn9" 0
WCONTROL wButton 215 80 55 45 "btnDiv" 0

WCONTROL wButton 20 135 55 45 "btn4" 0
WCONTROL wButton 85 135 55 45 "btn5" 0
WCONTROL wButton 150 135 55 45 "btn6" 0
WCONTROL wButton 215 135 55 45 "btnMul" 0

WCONTROL wButton 20 190 55 45 "btn1" 0
WCONTROL wButton 85 190 55 45 "btn2" 0
WCONTROL wButton 150 190 55 45 "btn3" 0
WCONTROL wButton 215 190 55 45 "btnSub" 0

WCONTROL wButton 20 245 55 45 "btn0" 0
WCONTROL wButton 85 245 55 45 "btnC" 0
WCONTROL wButton 150 245 55 45 "btnPlus" 0
WCONTROL wButton 215 245 55 45 "btnEq" 0

SETTEXT "btn7", "7"
SETTEXT "btn8", "8"
SETTEXT "btn9", "9"
SETTEXT "btnDiv", "/"
SETTEXT "btn4", "4"
SETTEXT "btn5", "5"
SETTEXT "btn6", "6"
SETTEXT "btnMul", "*"
SETTEXT "btn1", "1"
SETTEXT "btn2", "2"
SETTEXT "btn3", "3"
SETTEXT "btnSub", "-"
SETTEXT "btn0", "0"
SETTEXT "btnC", "C"
SETTEXT "btnPlus", "+"
SETTEXT "btnEq", "="

' ---------------------------------------------------------------- events
SUBID "btn7" ON CLICK
    addDigit("7")
ENDSUB
SUBID "btn8" ON CLICK
    addDigit("8")
ENDSUB
SUBID "btn9" ON CLICK
    addDigit("9")
ENDSUB
SUBID "btnDiv" ON CLICK
    storeOperator("/")
ENDSUB
SUBID "btn4" ON CLICK
    addDigit("4")
ENDSUB
SUBID "btn5" ON CLICK
    addDigit("5")
ENDSUB
SUBID "btn6" ON CLICK
    addDigit("6")
ENDSUB
SUBID "btnMul" ON CLICK
    storeOperator("*")
ENDSUB
SUBID "btn1" ON CLICK
    addDigit("1")
ENDSUB
SUBID "btn2" ON CLICK
    addDigit("2")
ENDSUB
SUBID "btn3" ON CLICK
    addDigit("3")
ENDSUB
SUBID "btnSub" ON CLICK
    storeOperator("-")
ENDSUB
SUBID "btn0" ON CLICK
    addDigit("0")
ENDSUB
SUBID "btnC" ON CLICK
    clearAll()
ENDSUB
SUBID "btnPlus" ON CLICK
    storeOperator("+")
ENDSUB
SUBID "btnEq" ON CLICK
    evaluate()
ENDSUB

' Keyboard: Enter evaluates too.
HOTKEY "RETURN", "keyEnter"
SUBID "keyEnter" ON HOTKEY
    evaluate()
ENDSUB

' Window lifecycle: confirm before closing.
SUBID "mainWindow" ON CLOSE
    IF CONFIRM("Really quit the calculator?") = FALSE THEN
        EVENT.CANCEL = TRUE
    ENDIF
ENDSUB

WAIT

' ---------------------------------------------------------------- logic
FUNCTION toNumber(text AS STRING) AS NUMBER
    RETURN CONVERT(text, "NUMBER")
ENDFUNCTION

FUNCTION apply(first AS STRING, op AS STRING, second AS STRING) AS STRING
    DEFNUM a, b, r
    a = toNumber(first)
    b = toNumber(second)
    IF op = "+" THEN
        r = a + b
    ELSEIF op = "-" THEN
        r = a - b
    ELSEIF op = "*" THEN
        r = a * b
    ELSEIF op = "/" THEN
        IF b = 0 THEN
            RETURN "Error: division by zero"
        ENDIF
        r = a / b
    ENDIF
    IF r = INT(r) THEN
        RETURN STR$(INT(r))
    ENDIF
    RETURN STR$(r)
ENDFUNCTION

SUB addDigit(digit AS STRING)
    currentInput = currentInput + digit
    SETTEXT "txtDisplay", currentInput
ENDSUB

SUB storeOperator(op AS STRING)
    IF currentInput = "" AND firstNumber = "" THEN
        IF lastResult <> "" THEN
            firstNumber = lastResult
            lastResult = ""
        ELSE
            RETURN
        ENDIF
    ENDIF
    IF firstNumber <> "" AND currentInput <> "" AND pendingOp <> "" THEN
        firstNumber = apply(firstNumber, pendingOp, currentInput)
        SETTEXT "txtDisplay", firstNumber
        currentInput = ""
    ELSEIF currentInput <> "" THEN
        firstNumber = currentInput
        currentInput = ""
    ENDIF
    pendingOp = op
ENDSUB

SUB evaluate()
    DEFSTR result
    IF firstNumber <> "" AND currentInput <> "" AND pendingOp <> "" THEN
        result = apply(firstNumber, pendingOp, currentInput)
        SETTEXT "txtDisplay", result
        lastResult = result
        firstNumber = ""
        pendingOp = ""
        currentInput = ""
    ENDIF
ENDSUB

SUB clearAll()
    firstNumber = ""
    pendingOp = ""
    currentInput = ""
    lastResult = ""
    SETTEXT "txtDisplay", ""
ENDSUB
