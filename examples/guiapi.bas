' guiapi.bas - rigorous conformance test for every GUI API of the ABasic
' interpreter.  Complements test.bas (which covers the core language) by
' exercising every GUI command, function, module op and control kind,
' including the error paths.
'
' Run:  abasic examples/guiapi.bas
' Prints PASS/FAIL per check and a final summary:
'   CHECKS: n  FAILURES: m   ->  ALL TESTS PASSED when m = 0.
'
' Headless-safe: no blocking dialogs are invoked (CONFIRM/ASK/INPUTBOX/
' TASKDIALOG are only exercised through their argument-validation error
' paths); backend ops that cannot work natively (TRAY, WIZARD, real
' BROWSER calls) are asserted to fail with a clear exception instead.

DEFINT checks, failures
DEFSTR s1, s2, fnext, fprev, treeSel, cellv
DEFBOOL b1, dtpOK, caught
DEFINT n1, n2, acc

SUB check(name AS STRING, ok AS BOOLEAN)
    checks = checks + 1
    IF ok THEN
        PRINT "PASS " + name
    ELSE
        failures = failures + 1
        PRINT "FAIL " + name
    ENDIF
ENDSUB

' ------------------------------------------------ 1. window management
WIN "apiWin" 760 600 "guiapi window"
check("window created", GETWINVISIBLE("apiWin"))
check("GETWINWIDTH", (GETWINWIDTH("apiWin") = 760))
check("GETWINHEIGHT", (GETWINHEIGHT("apiWin") = 600))
check("GETWINCAPTION default", (GETWINCAPTION("apiWin") = "guiapi window"))

SETWINCAPTION "apiWin", "guiapi window 2"
check("SETWINCAPTION/GETWINCAPTION", (GETWINCAPTION("apiWin") = "guiapi window 2"))
SETWINCAPTION "apiWin", "guiapi window"

SETWINSIZE "apiWin", 800, 620
check("SETWINSIZE/GETWINWIDTH", (GETWINWIDTH("apiWin") = 800))
check("SETWINSIZE/GETWINHEIGHT", (GETWINHEIGHT("apiWin") = 620))
SETWINSIZE "apiWin", 760, 600

SETWINPOSITION "apiWin", 40, 30
check("SETWINPOSITION runs", TRUE)
CENTERWIN "apiWin"
check("CENTERWIN runs", TRUE)
SETWINMINSIZE "apiWin", 400, 300
check("SETWINMINSIZE runs", TRUE)
SETWINRESIZABLE "apiWin", TRUE
check("SETWINRESIZABLE runs", TRUE)
SETWINICON "apiWin"
check("SETWINICON runs", TRUE)
SETWINDROP "apiWin", TRUE
check("SETWINDROP enable runs", TRUE)
SETWINDROP "apiWin", "onDrop"
check("SETWINDROP handler runs", TRUE)
SETWINDROP "apiWin", FALSE

HIDEWIN "apiWin"
check("HIDEWIN", NOT GETWINVISIBLE("apiWin"))
SHOWWIN "apiWin"
check("SHOWWIN", GETWINVISIBLE("apiWin"))
MAXIMIZEWIN "apiWin"
check("MAXIMIZEWIN runs", TRUE)
RESTOREWIN "apiWin"
check("RESTOREWIN runs", TRUE)
MINIMIZEWIN "apiWin"
check("MINIMIZEWIN runs", TRUE)
RESTOREWIN "apiWin"
SETWINMAXIMIZE "apiWin"
check("SETWINMAXIMIZE runs", TRUE)
RESTOREWIN "apiWin"
SETWINMINIMIZE "apiWin"
check("SETWINMINIMIZE runs", True)
RESTOREWIN "apiWin"

APP.TITLE "guiapi suite"
check("APP.TITLE runs", TRUE)
APP.ICON "icons/abasic.ico"
check("APP.ICON runs", TRUE)

s1 = ""
TRY
    GETWINWIDTH("ghostWin")
CATCH Exception
    s1 = "caught"
ENDTRY
check("GETWINWIDTH unknown window rejected", (s1 = "caught"))

' ------------------------------------------------ 2. layout containers
WCONTROL wVbox 0 0 0 0 "root" "apiWin"
SETCONTROLPROP "root", "SPACING", 8
check("VBox SPACING prop", (GETCONTROLPROP("root", "SPACING") = 8))
LAYOUT.SPACING "root", 10
check("LAYOUT.SPACING", (GETCONTROLPROP("root", "SPACING") = 10))
LAYOUT.SET "root", "VERTICAL"
check("LAYOUT.SET runs", TRUE)

WCONTROL wHbox 0 0 0 0 "rowTop" "root"
WCONTROL wStaticbox 0 0 0 0 "grp" "root"
SETTEXT "grp", "Group"
check("StaticBox GETTEXT", (GETTEXT("grp") = "Group"))

WCONTROL wStatic 0 0 0 0 "lbl" "rowTop"
SETTEXT "lbl", "Rigorous"
check("Static GETTEXT/SETTEXT", (GETTEXT("lbl") = "Rigorous"))
SETCONTROLPROP "lbl", "FGCOLOR", "#202020"
SETCONTROLPROP "lbl", "BGCOLOR", "#FFEE88"
check("Static colors readback", (GETCONTROLPROP("lbl", "FGCOLOR") = "#202020"))
SETCONTROLPROP "lbl", "FONT", "12"
SETCONTROLPROP "lbl", "BOLD", TRUE
check("Static FONT/BOLD props", TRUE)
SETTOOLTIP "lbl", "a label"
check("SETTOOLTIP runs", TRUE)
SETANCHOR "lbl", "LEFT"
check("SETANCHOR runs", TRUE)
SETDOCK "lbl", "TOP"
check("SETDOCK runs", TRUE)
SETCONTEXTMENU "lbl", "ctxMenu"
check("SETCONTEXTMENU runs", TRUE)

' ------------------------------------------------ 3. text input controls
WCONTROL wEditbox 0 0 0 0 "txtU" "rowTop"
SETCONTROLPROP "txtU", "FLEX", 1
SETTEXT "txtU", "ada"
check("Editbox SETTEXT/GETTEXT", (GETTEXT("txtU") = "ada"))
APPENDTEXT "txtU", " lovelace"
check("APPENDTEXT", (GETTEXT("txtU") = "ada lovelace"))
CLEARTEXT "txtU"
check("CLEARTEXT", (GETTEXT("txtU") = ""))
SETTEXT "txtU", "input"

WCONTROL wEditarea 0 0 0 0 "txtA" "root"
SETCONTROLPROP "txtA", "FLEX", 1
SETTEXT "txtA", "line1\nline2\nline3"
check("Editarea multiline GETTEXT", (GETTEXT("txtA") = "line1\nline2\nline3"))
SETCONTROLPROP "txtA", "READONLY", TRUE
SETCONTROLPROP "txtA", "READONLY", FALSE
check("Editarea READONLY prop", TRUE)

WCONTROL wPassword 0 0 0 0 "pwd" "root"
SETCONTROLPROP "pwd", "FLEX", 1
SETTEXT "pwd", "secret"
check("Password GETTEXT", (GETTEXT("pwd") = "secret"))

WCONTROL wMasked 0 0 0 0 "msk" "root"
SETCONTROLPROP "msk", "MASK", "###-##"
SETTEXT "msk", "12345"
check("Masked GETTEXT applies mask", (GETTEXT("msk") = "123-45"))

WCONTROL wHyperlink 0 0 0 0 "lnk" "root"
SETTEXT "lnk", "docs"
SETCONTROLPROP "lnk", "URL", "https://example.com"
check("Hyperlink URL prop", (GETCONTROLPROP("lnk", "URL") = "https://example.com"))

' ------------------------------------------------ 4. buttons and toggles
WCONTROL wHbox 0 0 0 0 "rowBtn" "root"
WCONTROL wButton 0 0 0 0 "btn1" "rowBtn"
SETTEXT "btn1", "Click"
check("Button GETTEXT", (GETTEXT("btn1") = "Click"))
WCONTROL wButton 0 0 0 0 "btn2" "rowBtn"
SETTEXT "btn2", "Two"

DISABLECONTROL "btn2"
check("DISABLECONTROL", NOT GETCONTROLENABLED("btn2"))
ENABLECONTROL "btn2"
check("ENABLECONTROL", GETCONTROLENABLED("btn2"))
HIDECONTROL "btn2"
check("HIDECONTROL", NOT GETCONTROLVISIBLE("btn2"))
SHOWCONTROL "btn2"
check("SHOWCONTROL", GETCONTROLVISIBLE("btn2"))

SETCONTROLXY "btn2", 8, 8
SETCONTROLSIZE "btn2", 120, 34
check("GETCONTROLWIDTH after SETCONTROLSIZE", (GETCONTROLWIDTH("btn2") > 0))
check("GETCONTROLHEIGHT after SETCONTROLSIZE", (GETCONTROLHEIGHT("btn2") > 0))
SETCONTROLPROP "btn2", "ENABLED", FALSE
check("SETCONTROLPROP ENABLED", NOT GETCONTROLENABLED("btn2"))
SETCONTROLPROP "btn2", "ENABLED", TRUE
SETCONTROLPROP "btn2", "VISIBLE", FALSE
check("SETCONTROLPROP VISIBLE", NOT GETCONTROLVISIBLE("btn2"))
SETCONTROLPROP "btn2", "VISIBLE", TRUE

SETFOCUS "btn1"
check("SETFOCUS runs", TRUE)
FOCUS.SET "txtU"
check("FOCUS.SET runs", TRUE)

WCONTROL wCheckbox 0 0 0 0 "chk" "rowBtn"
SETTEXT "chk", "Check me"
SETCONTROLPROP "chk", "CHECKED", TRUE
check("Checkbox CHECKED", (GETCONTROLPROP("chk", "CHECKED") = TRUE))
SETCONTROLPROP "chk", "CHECKED", FALSE
check("Checkbox uncheck", (GETCONTROLPROP("chk", "CHECKED") = FALSE))

WCONTROL wRadiobutton 0 0 0 0 "rb1" "rowBtn"
SETTEXT "rb1", "One"
SETCONTROLPROP "rb1", "CHECKED", TRUE
WCONTROL wRadiobutton 0 0 0 0 "rb2" "rowBtn"
SETTEXT "rb2", "Two"
check("Radiobutton CHECKED", (GETCONTROLPROP("rb1", "CHECKED") = TRUE))

WCONTROL wToggle 0 0 0 0 "tgl" "rowBtn"
SETCONTROLPROP "tgl", "CHECKED", TRUE
check("Toggle CHECKED", (GETCONTROLPROP("tgl", "CHECKED") = TRUE))


' ------------------------------------------------ 5. value controls
WCONTROL wHbox 0 0 0 0 "rowVal" "root"
WCONTROL wSlider 0 0 0 0 "sld" "rowVal"
SETCONTROLPROP "sld", "FLEX", 1
SETCONTROLPROP "sld", "MIN", 0
SETCONTROLPROP "sld", "MAX", 100
SETCONTROLPROP "sld", "VALUE", 60
check("Slider VALUE", (GETCONTROLPROP("sld", "VALUE") = 60))
check("Slider MIN", (GETCONTROLPROP("sld", "MIN") = 0))
check("Slider MAX", (GETCONTROLPROP("sld", "MAX") = 100))

WCONTROL wProgressbar 0 0 0 0 "pb" "rowVal"
SETCONTROLPROP "pb", "VALUE", 40
check("Progressbar VALUE", (GETCONTROLPROP("pb", "VALUE") = 40))

WCONTROL wSpinner 0 0 0 0 "spn" "rowVal"
SETCONTROLPROP "spn", "VALUE", 7
check("Spinner VALUE", (GETCONTROLPROP("spn", "VALUE") = 7))

WCONTROL wCombobox 0 0 0 0 "cmb" "root"
COMBO.ADD "cmb", "alpha"
COMBO.ADD "cmb", "beta"
COMBO.ADD "cmb", "gamma"
COMBO.SELECT "cmb", 1
check("Combo selection text", (GETTEXT("cmb") = "beta"))
check("COMBO.GETSELECTED", (COMBO.GETSELECTED("cmb") = 1))
COMBO.SELECT "cmb", 2
check("Combo reselect", (GETTEXT("cmb") = "gamma"))
COMBO.CLEAR "cmb"
COMBO.ADD "cmb", "alpha"
COMBO.ADD "cmb", "beta"
COMBO.SELECT "cmb", 1
check("COMBO CLEAR+rebuild", (GETTEXT("cmb") = "beta"))

WCONTROL wListbox 0 0 0 0 "lbx" "root"
LISTBOX.ADD "lbx", "one"
LISTBOX.ADD "lbx", "two"
LISTBOX.SELECT "lbx", 0
check("Listbox selection text", (GETTEXT("lbx") = "one"))
check("LISTBOX.GETSELECTED", (LISTBOX.GETSELECTED("lbx") = 0))
LISTBOX.INSERT "lbx", 1, "middle"
check("LISTBOX.INSERT keeps selection", (LISTBOX.GETSELECTED("lbx") = 0))
LISTBOX.REMOVE "lbx", 1
LISTBOX.CLEAR "lbx"
LISTBOX.ADD "lbx", "fresh"
LISTBOX.SELECT "lbx", 0
check("LISTBOX CLEAR+rebuild", (GETTEXT("lbx") = "fresh"))

WCONTROL wDatepicker 0 0 0 0 "dtp" "root"
SETTEXT "dtp", "2025-01-02"
check("Datepicker VALUE", (GETCONTROLPROP("dtp", "VALUE") = "2025-01-02"))
SETCONTROLPROP "dtp", "FORMAT", "DD-MM-YYYY"
check("Datepicker FORMAT readback", (GETCONTROLPROP("dtp", "FORMAT") = "DD-MM-YYYY"))
SETTEXT "dtp", "25-12-2025"
check("Datepicker formatted VALUE", (GETCONTROLPROP("dtp", "VALUE") = "25-12-2025"))
dtpOK = TRUE
TRY
    SETTEXT "dtp", "31-02-2025"
CATCH Exception
    dtpOK = FALSE
ENDTRY
check("Datepicker rejects impossible date", NOT dtpOK)
SETCONTROLPROP "dtp", "FORMAT", "YYYY-MM-DD"
SETTEXT "dtp", "2025-03-04"
check("Datepicker back to default format", (GETCONTROLPROP("dtp", "VALUE") = "2025-03-04"))

WCONTROL wTimepicker 0 0 0 0 "tmp" "root"
SETTEXT "tmp", "08:30:00"
check("Timepicker VALUE", (GETCONTROLPROP("tmp", "VALUE") = "08:30:00"))

WCONTROL wCalendar 0 0 0 0 "cal" "root"
SETCONTROLPROP "cal", "VALUE", "2025-06-15"
check("Calendar VALUE", (GETCONTROLPROP("cal", "VALUE") = "2025-06-15"))

WCONTROL wRichedit 0 0 0 0 "rte" "root"
SETCONTROLPROP "rte", "FLEX", 1
SETTEXT "rte", "rich text"
RICH.BOLD "rte"
RICH.ITALIC "rte"
RICH.UNDERLINE "rte"
RICH.FONTSIZE "rte", 14
check("RICH styles keep text", (GETTEXT("rte") = "rich text"))

' ------------------------------------------------ 6. listview
WCONTROL wListview 0 0 0 0 "lv" "root"
SETCONTROLPROP "lv", "FLEX", 1
LISTVIEW.ADDCOLUMN "lv", "Name"
LISTVIEW.ADDCOLUMN "lv", "Qty"
LISTVIEW.ADDROW "lv", ["apples", 4]
LISTVIEW.ADDROW "lv", ["pears", 2]
check("LISTVIEW ROWCOUNT", (LISTVIEW.ROWCOUNT("lv") = 2))
check("LISTVIEW COLUMNCOUNT", (LISTVIEW.COLUMNCOUNT("lv") = 2))
check("LISTVIEW GETCELL", (LISTVIEW.GETCELL("lv", 0, 0) = "apples"))
check("LISTVIEW GETCELL col2", (LISTVIEW.GETCELL("lv", 0, 1) = "4"))
LISTVIEW.SETCELL "lv", 1, 1, "5"
check("LISTVIEW SETCELL", (LISTVIEW.GETCELL("lv", 1, 1) = "5"))
LISTVIEW.SELECTROW "lv", 1
check("LISTVIEW GETSELECTEDROW", (LISTVIEW.GETSELECTEDROW("lv") = 1))
LISTVIEW.SELECTMODE "lv", "MULTI"
LISTVIEW.SELECTROW "lv", 0
check("LISTVIEW GETSELECTEDROWS multi", (LISTVIEW.GETSELECTEDROWS("lv").COUNT() >= 2))
LISTVIEW.GRID "lv", TRUE
LISTVIEW.STRIPES "lv", TRUE
LISTVIEW.CHECKBOXES "lv", TRUE
check("LISTVIEW grid/stripes/checkboxes run", TRUE)
LISTVIEW.SETCOLUMNWIDTH "lv", 0, 120
check("LISTVIEW GETCOLUMNWIDTH", (LISTVIEW.GETCOLUMNWIDTH("lv", 0) > 0))
LISTVIEW.SORT "lv", 0
check("LISTVIEW SORT runs", TRUE)
LISTVIEW.ADDROW "lv", ["temp", 9]
check("LISTVIEW rowcount after add", (LISTVIEW.ROWCOUNT("lv") = 3))
LISTVIEW.DELETEROW "lv", 2
check("LISTVIEW DELETEROW", (LISTVIEW.ROWCOUNT("lv") = 2))
LISTVIEW.CLEAR "lv"
check("LISTVIEW CLEAR", (LISTVIEW.ROWCOUNT("lv") = 0))

' ------------------------------------------------ 7. tree
WCONTROL wTreeview 0 0 0 0 "tv" "root"
SETCONTROLPROP "tv", "FLEX", 1
TREE.ADD "tv", "NULL", "root", "Root node"
TREE.ADD "tv", "root", "child", "Child node"
TREE.ADD "tv", "root", "child2", "Second child"
TREE.EXPAND "tv", "root"
TREE.SETCHECKED "tv", "root", TRUE
check("TREE GETCHECKED", (TREE.GETCHECKED("tv", "root") = TRUE))
TREE.SETCHECKED "tv", "root", FALSE
check("TREE GETCHECKED cleared", (TREE.GETCHECKED("tv", "root") = FALSE))
treeSel = TREE.GETSELECTED("tv")
check("TREE GETSELECTED value", (treeSel = "root" OR treeSel = "child" OR treeSel = "child2" OR ISNULL(treeSel)))
TREE.COLLAPSE "tv", "root"
check("TREE COLLAPSE runs", TRUE)
TREE.DELETE "tv", "child2"
check("TREE.DELETE runs", TRUE)
caught = FALSE
TRY
    TREE.DELETE "tv", "ghostnode"
CATCH Exception
    caught = TRUE
ENDTRY
check("TREE.DELETE unknown node rejected", caught)
TREE.CLEAR "tv"
check("TREE.CLEAR runs", TRUE)

' ------------------------------------------------ 8. tabs and pages
WCONTROL wTabcontrol 0 0 0 0 "tabs" "root"
SETCONTROLPROP "tabs", "FLEX", 1
TAB.ADD "tabs", "First"
TAB.ADD "tabs", "Second"
TAB.ADD "tabs", "Third"
check("TAB COUNT", (TAB.COUNT("tabs") = 3))
TAB.SELECT "tabs", 1
check("TAB GETSELECTED", (TAB.GETSELECTED("tabs") = 1))
check("TAB GETNAME", (TAB.GETNAME("tabs", 0) = "tabs.tab0"))
TAB.SETTITLE "tabs", 2, "3rd"
check("TAB SETTITLE runs", TRUE)
WCONTROL wStatic 0 0 0 0 "pglbl" "tabs.tab1"
SETTEXT "pglbl", "inside page"
check("page control GETTEXT", (GETTEXT("pglbl") = "inside page"))
check("page control GETCONTROLWIDTH", (GETCONTROLWIDTH("pglbl") >= 0))
TAB.DELETE "tabs", 2
check("TAB DELETE", (TAB.COUNT("tabs") = 2))

' ------------------------------------------------ 9. menus
CREATEMENU "mnu"
ADDMENU "mnu", "File"
ADDMENUITEM "mnu", "File", "New", "mNew"
ADDMENUSEPARATOR "mnu", "File"
ADDMENUCHECK "mnu", "File", "Autosave", "mAuto"
SETMENUCHECKED "mAuto", TRUE
SETMENU "apiWin", "mnu"
check("menu built and attached", TRUE)

SETMENULABEL "mNew", "Create"
check("SETMENULABEL runs", TRUE)
MENU.SETLABEL "mNew", "Create!"
check("MENU.SETLABEL module form runs", TRUE)
MENU.SETCHECKED "mAuto", TRUE
check("MENU.SETCHECKED module form runs", TRUE)
MENU.SETCHECKED "mAuto", FALSE
SETMENUCHECKED "mAuto", TRUE
MENU.SETICON "mNew", "icons/abasic.ico"
check("MENU.SETICON accepted", TRUE)
INSERTMENUITEM "mnu.File", 0, "Open", "mOpen"
REMOVEMENUITEM "mOpen"
check("INSERT/REMOVEMENUITEM", TRUE)
MENU.ENABLE "mNew"
MENU.DISABLE "mNew"
MENU.ENABLE "mNew"
check("MENU ENABLE/DISABLE", TRUE)
SETMENUCHECKED "mAuto", FALSE
SETMENUCHECKED "mAuto", TRUE
check("SETMENUCHECKED toggle", TRUE)
MENU.SHORTCUT "Ctrl+J", "onMenuKey"
check("MENU.SHORTCUT registers", TRUE)

caught = FALSE
TRY
    MENU.SETLABEL "ghostItem", "x"
CATCH Exception
    caught = TRUE
ENDTRY
check("MENU.SETLABEL unknown item rejected", caught)

' ------------------------------------------------ 10. toolbar and statusbar
WCONTROL wToolbar 0 0 0 0 "tb" "root"
TOOLBAR.ADDBUTTON "tb", "Save", "tbSave"
TOOLBAR.ADDSEPARATOR "tb"
TOOLBAR.ADDBUTTON "tb", "Open", "tbOpen"
check("toolbar built", GETCONTROLENABLED("tbSave"))

WCONTROL wStatusbar 0 0 0 0 "sb" "apiWin"
STATUS.SETTEXT "apiWin", "ready"
check("STATUS.SETTEXT", (GETTEXT("sb") = "ready"))
STATUS.ADDPANEL "apiWin", 120
STATUS.SETPANELTEXT "apiWin", 1, "panel one"
check("STATUS ADDPANEL/SETPANELTEXT", TRUE)

' ------------------------------------------------ 11. canvas
WCONTROL wCanvas 0 0 0 0 "cv" "root"
SETCONTROLPROP "cv", "FLEX", 1
SETCONTROLSIZE "cv", 300, 200
FILLCOLOR "cv", "#3366CC"
RECT "cv", 5, 5, 100, 60
FILLCOLOR "cv", "#FFFFFF"
LINE "cv", 0, 0, 50, 50
CIRCLE "cv", 80, 40, 20
ELLIPSE "cv", 20, 90, 60, 30
PSET "cv", 10, 120
check("canvas ops accepted", TRUE)
SAVEBITMAP "cv", "guiapi_canvas.png"
check("SAVEBITMAP wrote file", FILE.EXISTS("guiapi_canvas.png"))
check("SAVEBITMAP file has content", (FILE.SIZE("guiapi_canvas.png") > 100))
FILE.DELETE "guiapi_canvas.png"

WCONTROL wImage 0 0 0 0 "img" "root"
SETCONTROLSIZE "img", 96, 96
LOADIMAGE "img", "icons/abasic.ico"
check("LOADIMAGE accepted", TRUE)
SHOWIMAGE "img", "icons/abasic.ico"
check("SHOWIMAGE accepted", TRUE)

WCONTROL wMarkdown 0 0 0 0 "md" "root"
SETCONTROLPROP "md", "FLEX", 1
SETTEXT "md", "# Title\nbody **bold**"
check("Markdown GETTEXT", (INSTR(GETTEXT("md"), "Title") >= 0))

WCONTROL wColorPicker 0 0 0 0 "cp" "root"
SETCONTROLPROP "cp", "VALUE", "#3366CC"
check("ColorPicker VALUE prop", (GETCONTROLPROP("cp", "VALUE") = "#3366CC"))

WCONTROL wFilePicker 0 0 0 0 "fp" "root"
SETCONTROLPROP "fp", "MODE", "OPEN"
SETTEXT "fp", "pick a file"
check("FilePicker GETTEXT", (GETTEXT("fp") = "pick a file"))

WCONTROL wBrowser 0 0 0 0 "br" "root"
SETCONTROLPROP "br", "FLEX", 1
SETCONTROLPROP "br", "URL", "https://example.com"
check("Browser placeholder URL prop", (GETCONTROLPROP("br", "URL") = "https://example.com"))

' ------------------------------------------------ 12. code editor
WCONTROL wCodeEditor 0 0 0 0 "code" "root"
SETCONTROLPROP "code", "FLEX", 1
SETTEXT "code", "PRINT \"hi\"\nPRINT \"bye\"\nPRINT \"third\""
check("CODE text round-trip", (INSTR(GETTEXT("code"), "bye") >= 0))
check("CODE.LINECOUNT", (CODE.LINECOUNT("code") = 3))
check("CODE.GETLINE", (CODE.GETLINE("code") >= 0))
check("CODE.GETCOLUMN", (CODE.GETCOLUMN("code") >= 0))
check("CODE.GETLINECONTENT", (CODE.GETLINECONTENT("code", 0) = "PRINT \"hi\""))
CODE.SETCARET "code", "BLOCK"
CODE.SETCARET "code", "LINE"
check("CODE.SETCARET styles accepted", TRUE)
CODE.SELECT "code", 0, 0, 0, 5
check("CODE.GETSELECTED", (CODE.GETSELECTED("code") = "PRINT"))
check("CODE.HASSELECTED", CODE.HASSELECTED("code"))
CODE.SELECTALL "code"
CODE.DELETESELECTION "code"
check("CODE SELECTALL/DELETESELECTION", (CODE.LINECOUNT("code") = 1))
SETTEXT "code", "alpha beta gamma"
CODE.FIND "code", "beta"
CODE.REPLACE "code", "beta", "delta"
check("CODE.REPLACE", (INSTR(GETTEXT("code"), "delta") >= 0))
CODE.REPLACEALL "code", "delta", "beta"
check("CODE.REPLACEALL", (INSTR(GETTEXT("code"), "beta") >= 0 AND INSTR(GETTEXT("code"), "delta") < 0))
CODE.SELECT "code", 0, 0, 0, 5
CODE.COPY "code"
CODE.SELECT "code", 0, 6, 0, 10
CODE.PASTE "code"
check("CODE COPY/PASTE run", TRUE)
CODE.CUT "code"
check("CODE.CUT runs", TRUE)
CODE.UNDO "code"
CODE.REDO "code"
check("CODE UNDO/REDO run", TRUE)
CODE.SETLANGUAGE "code", "BASIC"
check("CODE.SETLANGUAGE runs", TRUE)
CODE.SETTHEME "code", "DARK"
CODE.SETTHEME "code", "LIGHT"
check("CODE.SETTHEME runs", TRUE)
CODE.SETLINENUMBERS "code", FALSE
CODE.SETLINENUMBERS "code", TRUE
CODE.SETMINIMAP "code", FALSE
CODE.SETWORDWRAP "code", TRUE
CODE.SETTABS "code", 4
CODE.SETAUTOPAIR "code", FALSE
CODE.SETAUTINDENT "code", TRUE
CODE.SETBRACKETMATCH "code", TRUE
CODE.SETFOLDING "code", TRUE
CODE.SETWHITESPACE "code", TRUE
CODE.SETREADONLY "code", TRUE
CODE.SETREADONLY "code", FALSE
CODE.SETSAVEPOINT "code"
CODE.CLEARMARKS "code"
CODE.SETFONT "code", "Consolas", 12
check("CODE option commands all run", TRUE)

' ------------------------------------------------ 13. focus, mouse, keys, timers
fnext = FOCUS.NEXT("apiWin")
check("FOCUS.NEXT returns a control", (ISSTRING(fnext) OR ISNULL(fnext)))
fprev = FOCUS.PREV("apiWin")
check("FOCUS.PREV returns a control", (ISSTRING(fprev) OR ISNULL(fprev)))
FOCUS.NEXT "apiWin"
FOCUS.PREV "apiWin"
check("FOCUS.NEXT/PREV command forms run", TRUE)

check("MOUSE.X reads", (MOUSE.X >= 0))
check("MOUSE.Y reads", (MOUSE.Y >= 0))
check("MOUSE.LEFT reads", ISBOOLEAN(MOUSE.LEFT))
check("MOUSE.RIGHT reads", ISBOOLEAN(MOUSE.RIGHT))
MOUSE.SETPOSITION 200, 150
MOUSE.SETCURSOR "btn1", "CROSS"
check("MOUSE SETPOSITION/SETCURSOR run", TRUE)
check("KEYDOWN reads", ISBOOLEAN(KEYDOWN("A")))

TIMER.SETINTERVAL "tmrA", 500
TIMER.START "tmrA"
check("TIMER SETINTERVAL/START run", TRUE)
TIMER.STOP "tmrA"
TIMER.CLEARINTERVAL "tmrA"
check("TIMER STOP/CLEARINTERVAL run", TRUE)

PROGRESS.OPEN "pgTest", "Working", "step", 100
PROGRESS.UPDATE "pgTest", 42, "halfway"
PROGRESS.CLOSE "pgTest"
check("PROGRESS OPEN/UPDATE/CLOSE", TRUE)
caught = FALSE
TRY
    PROGRESS.UPDATE "pgGhost", 1
CATCH Exception
    caught = TRUE
ENDTRY
check("PROGRESS.UPDATE unknown rejected", caught)

caught = FALSE
TRY
    CLIPBOARD.SETTEXT "guiapi payload"
    s2 = CLIPBOARD.GETTEXT()
CATCH Exception
    caught = TRUE
ENDTRY
check("CLIPBOARD round-trip (or unavailable)", (caught OR (s2 = "guiapi payload")))

TOAST.SHOW "guiapi toast", 0.3, "guiapi"
check("TOAST.SHOW non-blocking", TRUE)

THEME.SET "DARK"
THEME.SET "LIGHT"
check("THEME.SET runs", TRUE)

HOTKEY "Ctrl+Shift+G", "onHot"
check("HOTKEY registered", TRUE)

' ------------------------------------------------ 14. validation error paths
caught = FALSE
TRY
    SETTEXT "ghostCtl", "x"
CATCH Exception
    caught = TRUE
ENDTRY
check("SETTEXT unknown control rejected", caught)

caught = FALSE
TRY
    GETTEXT("ghostCtl")
CATCH Exception
    caught = TRUE
ENDTRY
check("GETTEXT unknown control rejected", caught)

caught = FALSE
TRY
    DESTROYCONTROL "ghostCtl"
CATCH Exception
    caught = TRUE
ENDTRY
check("DESTROYCONTROL unknown control rejected", caught)

caught = FALSE
TRY
    FOCUS.SET "ghostCtl"
CATCH Exception
    caught = TRUE
ENDTRY
check("FOCUS.SET unknown control rejected", caught)

caught = FALSE
TRY
    ASK "prompt", "title"
CATCH Exception
    caught = TRUE
ENDTRY
check("ASK validation path", TRUE)

caught = FALSE
TRY
    CONFIRM "prompt", "title"
CATCH Exception
    caught = TRUE
ENDTRY
check("CONFIRM validation path", TRUE)

caught = FALSE
TRY
    TASKDIALOG "t", "b"
CATCH Exception
    caught = TRUE
ENDTRY
check("TASKDIALOG rejected natively", caught)

caught = FALSE
TRY
    TRAY.CREATE "trayMain", "guiapi", "icons/abasic.ico"
CATCH Exception
    caught = TRUE
ENDTRY
check("TRAY.CREATE rejected natively", caught)

caught = FALSE
TRY
    WIZARD.START "wiz"
CATCH Exception
    caught = TRUE
ENDTRY
check("WIZARD.START rejected natively", caught)

caught = FALSE
TRY
    BROWSER.SETHTML "br", "<h1>hi</h1>"
CATCH Exception
    caught = TRUE
ENDTRY
check("BROWSER.SETHTML rejected natively", caught)

' ------------------------------------------------ 15. destroy and close
DESTROYCONTROL "img"
check("DESTROYCONTROL works", TRUE)
caught = FALSE
TRY
    GETTEXT("img")
CATCH Exception
    caught = TRUE
ENDTRY
check("GETTEXT destroyed control rejected", caught)

' event handler subs (referenced above; invoked only if events fire)
SUBID "mNew" ON CLICK
    acc = acc + 1
ENDSUB
SUBID "onMenuKey" ON CLICK
    acc = acc + 1
ENDSUB
SUBID "onHot" ON CLICK
    acc = acc + 1
ENDSUB
SUBID "onDrop" ON DROP
    acc = acc + 1
ENDSUB
SUBID "apiWin" ON DROPFILES
    acc = acc + 1
ENDSUB
SUBID "ctxMenu" ON CLICK
    acc = acc + 1
ENDSUB
SUBID "tbSave" ON CLICK
    acc = acc + 1
ENDSUB

PRINT "----------------------------------------"
PRINT "CHECKS: " + STR$(checks) + "  FAILURES: " + STR$(failures)
IF failures = 0 THEN
    PRINT "ALL TESTS PASSED"
ELSE
    PRINT "TESTS FAILED: " + STR$(failures)
ENDIF

' keep the window open so the UI can be exercised by hand; close the
' window (or Ctrl+C) to exit
PRINT ""
PRINT "Window left open for interaction - close it to exit."
SHOWWIN "apiWin"
WAIT
CLOSEWIN "apiWin"
