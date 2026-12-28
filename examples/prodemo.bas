' prodemo.bas - tour of the professional-grade additions:
'   classes, modules, ERR introspection, string interpolation, heredocs,
'   line continuation, DB/HTTP/JOBS/CONFIG/PASSWORD/PRINT, sizer layout
'   (wHbox/wVbox), pro widgets (wPassword, wMasked, wCalendar, wRichedit),
'   TOAST, FOCUS chaining and browser JS.
' Run:  python -m abasic examples/prodemo.bas

CLASS Invoice
    DEFSTR customer
    DEFNUM amount

    SUB init(customer, amount)
        ME.customer = customer
        ME.amount = amount
    ENDSUB

    FUNCTION summary() AS STRING
        RETURN "${ME.customer}: ${ME.amount}"
    ENDFUNCTION

    FUNCTION withTax(rate) AS NUMBER
        RETURN ME.amount * (1 + rate)
    ENDFUNCTION
ENDCLASS

MODULE Formatter
    CONST CURRENCY = "EUR"

    FUNCTION money(value) AS STRING
        RETURN CURRENCY + " " + STR$(value)
    ENDFUNCTION
ENDMODULE

WIN "mainWindow" 640 520 "ABasic Pro Demo"
SETWINRESIZABLE "mainWindow", TRUE

' ------------------------------------------------- sizer-driven layout
WCONTROL wVbox 0 0 0 0 "mainWindow" "col"
WCONTROL wStatic 0 0 0 0 "col" "lblTitle" "mainWindow"
SETTEXT "lblTitle", "Professional-grade widgets"
SETCONTROLPROP "lblTitle", "FLEX", 0
WCONTROL wHbox 0 0 0 0 "col" "row1" "mainWindow"
WCONTROL wStatic 0 0 0 0 "row1" "lblUser" "mainWindow"
SETTEXT "lblUser", "Login:"
WCONTROL wEditbox 0 0 0 0 "row1" "txtUser" "mainWindow"
SETCONTROLPROP "txtUser", "FLEX", 1
WCONTROL wHbox 0 0 0 0 "col" "row2" "mainWindow"
WCONTROL wStatic 0 0 0 0 "row2" "lblPass" "mainWindow"
SETTEXT "lblPass", "Password:"
WCONTROL wPassword 0 0 0 0 "row2" "txtPass" "mainWindow"
SETCONTROLPROP "txtPass", "FLEX", 1
WCONTROL wStatic 0 0 0 0 "col" "lblStrength" "mainWindow"
SETTEXT "lblStrength", "strength: type a password"
WCONTROL wHbox 0 0 0 0 "col" "row3" "mainWindow"
WCONTROL wStatic 0 0 0 0 "row3" "lblDue" "mainWindow"
SETTEXT "lblDue", "Due date:"
WCONTROL wMasked 0 0 0 0 "row3" "txtDate" "mainWindow"
SETCONTROLPROP "txtDate", "MASK", "####-##-##"
SETTEXT "txtDate", "2025-01-15"
WCONTROL wCalendar 0 0 0 0 "col" "cal" "mainWindow"
WCONTROL wHbox 0 0 0 0 "col" "row4" "mainWindow"
WCONTROL wButton 0 0 0 0 "row4" "btnCheck" "mainWindow"
SETTEXT "btnCheck", "Check password"
WCONTROL wButton 0 0 0 0 "row4" "btnInvoice" "mainWindow"
SETTEXT "btnInvoice", "Invoice demo"
WCONTROL wButton 0 0 0 0 "row4" "btnPdf" "mainWindow"
SETTEXT "btnPdf", "Export PDF"
WCONTROL wRichedit 0 0 0 0 "col" "rte" "mainWindow"
SETCONTROLPROP "rte", "FLEX", 1
SETTEXT "rte", "log ready"

SUBID "txtPass" ON CHANGE
    DEFNUM score
    score = PASSWORD.STRENGTH(EVENT.VALUE)
    SETTEXT "lblStrength", "strength: " + STR$(score) + " (" + ...
        PASSWORD.LABEL(EVENT.VALUE) + ")"
ENDSUB

SUBID "btnCheck" ON CLICK
    DEFSTR pw
    pw = GETTEXT("txtPass")
    IF PASSWORD.VALID(pw, 8) THEN
        TOAST.SHOW "Password is strong enough", 2.5, "OK"
    ELSE
        TOAST.SHOW "Too weak: need 8+ chars and mixed classes", 3, "Check"
    ENDIF
ENDSUB

SUBID "btnInvoice" ON CLICK
    DEFOBJ inv
    DEFNUM total
    inv = NEW Invoice("Acme Corp", 1200)
    total = inv.withTax(0.2)
    APPENDTEXT "rte", "${inv.summary()} -> total " + ...
        Formatter.money(total) + "\n"
ENDSUB

SUBID "btnPdf" ON CLICK
    DEFOBJ inv2
    DEFNUM total
    DEFINT pages
    PRINT.TEXT "Invoice Report"
    PRINT.TEXT "=============="
    inv2 = NEW Invoice("Acme Corp", 1200)
    total = inv2.withTax(0.2)
    PRINT.TEXT "Customer: ${inv2.customer}"
    PRINT.TEXT "Total: " + Formatter.money(total)
    pages = PRINT.PDFSAVE("report.pdf", "Invoice report")
    TOAST.SHOW "Wrote report.pdf (" + STR$(pages) + " page(s))", 2.5, "PDF"
ENDSUB

' focus chaining: FOCUS.NEXT walks the window's controls in creation order
HOTKEY "Ctrl+T", "onFocusNext"

SUBID "onFocusNext" ON HOTKEY
    FOCUS.NEXT "mainWindow"
ENDSUB

STATUS.SETTEXT "mainWindow", "Pro demo ready - try the widgets"
WAIT
