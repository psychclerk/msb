' editor.bas - the ABasic code editor, written in ABasic.
' Run:  python -m abasic examples/editor.bas [file-to-open.bas]
'
' Mirrors the classic ABasic IDE layout:
'   - title "ABasic:<file>"
'   - menu bar: File, Edit, Execute, Help
'   - toolbar: New, Open, Save, Undo, Cut, Copy, Paste, Run
'   - left "SUB.FN.ID Panel" listing SUBID / SUB / FUNCTION entries
'     (click an entry to jump to its line)
'   - code editor with line numbers, syntax colors and folding
'   - output pane showing the Run result
'   - status bar: Location and Lines

WIN "mainWindow" 1000 680 "ABasic:untitled.bas"
SETWINRESIZABLE "mainWindow", TRUE

' ---------------------------------------------------------------- program state
DEFSTR filePath
DEFBOOL dirty
DEFBOOL loading
DEFLIST outlineLines
filePath = ""
dirty = FALSE
loading = FALSE

' ---------------------------------------------------------------- menus
CREATEMENU "menuMain"
ADDMENU "menuMain", "File"
ADDMENUITEM "menuMain", "File", "New", "mNew"
ADDMENUITEM "menuMain", "File", "Open...", "mOpen"
ADDMENUITEM "menuMain", "File", "Save", "mSave"
ADDMENUITEM "menuMain", "File", "Save As...", "mSaveAs"
ADDMENUSEPARATOR "menuMain", "File"
ADDMENUITEM "menuMain", "File", "Exit", "mExit"
ADDMENU "menuMain", "Edit"
ADDMENUITEM "menuMain", "Edit", "Undo", "mUndo"
ADDMENUITEM "menuMain", "Edit", "Cut", "mCut"
ADDMENUITEM "menuMain", "Edit", "Copy", "mCopy"
ADDMENUITEM "menuMain", "Edit", "Paste", "mPaste"
ADDMENUITEM "menuMain", "Edit", "Select All", "mSelAll"
ADDMENU "menuMain", "Execute"
ADDMENUITEM "menuMain", "Execute", "Run", "mRun"
ADDMENU "menuMain", "Help"
ADDMENUITEM "menuMain", "Help", "About", "mAbout"
SETMENU "mainWindow", "menuMain"
MENU.SHORTCUT "mSave", "CTRL+S"

' ---------------------------------------------------------------- toolbar
WCONTROL wToolbar 0 0 1000 34 0 "tbMain"
SETDOCK "tbMain", "TOP"
TOOLBAR.ADDBUTTON "tbMain", "btnNew", "New"
TOOLBAR.ADDBUTTON "tbMain", "btnOpen", "Open"
TOOLBAR.ADDBUTTON "tbMain", "btnSave", "Save"
TOOLBAR.ADDBUTTON "tbMain", "btnUndo", "Undo"
TOOLBAR.ADDBUTTON "tbMain", "btnCut", "Cut"
TOOLBAR.ADDBUTTON "tbMain", "btnCopy", "Copy"
TOOLBAR.ADDBUTTON "tbMain", "btnPaste", "Paste"
TOOLBAR.ADDBUTTON "tbMain", "btnRun", "Run"

' ---------------------------------------------------------------- SUB.FN.ID panel
' The layout uses docked panels: panelLeft keeps a fixed width on the
' left edge, panelMain takes the rest of the window, and both stretch
' with the window on every resize (see the dock allocator in the GUI
' backend). The controls inside each panel anchor to their panel.
WCONTROL wPanel 0 0 220 600 0 "panelLeft"
SETDOCK "panelLeft", "LEFT"

WCONTROL wStaticbox 4 4 212 592 "panelLeft" "boxOutline"
SETCONTROLPROP "boxOutline", "BGCOLOR", "#EFEFEF"
SETTEXT "boxOutline", "SUB.FN.ID Panel"
SETANCHOR "boxOutline", "LEFT", "RIGHT", "TOP", "BOTTOM"
WCONTROL wListbox 10 30 200 556 "boxOutline" "lbOutline"
SETANCHOR "lbOutline", "LEFT", "RIGHT", "TOP", "BOTTOM"

' ---------------------------------------------------------------- main area
WCONTROL wPanel 220 0 780 600 0 "panelMain"
SETDOCK "panelMain", "FILL"

' ---------------------------------------------------------------- code editor
WCONTROL wCodeEditor 8 8 764 444 "panelMain" "edCode"
CODE.SETLANGUAGE "edCode", "ABASIC"
CODE.SETTHEME "edCode", "DARK"
CODE.SETFONT "edCode", "Consolas,10"
CODE.SETLINENUMBERS "edCode", TRUE
CODE.SETAUTINDENT "edCode", TRUE
CODE.SETFOLDING "edCode", TRUE
SETANCHOR "edCode", "LEFT", "RIGHT", "TOP", "BOTTOM"

' ---------------------------------------------------------------- output pane
WCONTROL wStatic 8 460 100 18 "panelMain" "lblOutput"
SETTEXT "lblOutput", "Output"
SETANCHOR "lblOutput", "BOTTOM"
WCONTROL wEditarea 8 484 764 108 "panelMain" "edOutput"
SETCONTROLPROP "edOutput", "READONLY", TRUE
SETANCHOR "edOutput", "LEFT", "RIGHT", "BOTTOM"

' ---------------------------------------------------------------- status bar
STATUS.SETTEXT "mainWindow", "Location: untitled.bas"
STATUS.ADDPANEL "mainWindow", 120

' ---------------------------------------------------------------- helpers
FUNCTION baseName(path AS STRING) AS STRING
    DEFINT i, last
    DEFSTR name
    name = path
    last = -1
    i = 0
    WHILE i < STRLEN(name)
        IF MID$(name, i, 1) = "/" OR MID$(name, i, 1) = "\\" THEN
            last = i
        ENDIF
        i = i + 1
    ENDWHILE
    RETURN MID$(name, last + 1, STRLEN(name) - last - 1)
ENDFUNCTION

SUB refreshTitle()
    DEFSTR caption
    caption = "ABasic:" + baseName(filePath)
    IF dirty THEN
        caption = caption + " *"
    ENDIF
    SETWINCAPTION "mainWindow", caption
ENDSUB

SUB refreshStatus()
    DEFSTR where
    IF filePath = "" THEN
        where = "untitled.bas"
    ELSE
        where = filePath
    ENDIF
    STATUS.SETTEXT "mainWindow", "Location: " + where
    STATUS.SETPANELTEXT "mainWindow", 1, "Lines: " + STR$(CODE.LINECOUNT("edCode"))
ENDSUB

SUB markDirty()
    dirty = TRUE
    refreshTitle()
ENDSUB

SUB scanOutline()
    DEFINT total, i, q1, q2, paren
    DEFSTR line, upper, name, entry
    DEFLIST names, lines
    total = CODE.LINECOUNT("edCode")
    i = 0
    WHILE i < total
        line = CODE.GETLINECONTENT("edCode", i)
        upper = UPPER$(TRIM$(line))
        name = ""
        entry = ""
        IF INSTR(upper, "SUBID ") >= 0 AND INSTR(upper, " ON ") >= 0 THEN
            q1 = INSTR(line, "\"")
            IF q1 >= 0 THEN
                q2 = INSTR(q1 + 1, line, "\"")
                IF q2 > q1 THEN
                    name = MID$(line, q1 + 1, q2 - q1 - 1)
                    entry = "SUBID:: " + name
                ENDIF
            ENDIF
        ELSEIF LEFT$(upper, 4) = "SUB " THEN
            name = TRIM$(MID$(line, 4, STRLEN(line) - 4))
            paren = INSTR(name, "(")
            IF paren > 0 THEN
                name = TRIM$(LEFT$(name, paren))
            ENDIF
            entry = "SUB:: " + name
        ELSEIF LEFT$(upper, 9) = "FUNCTION " THEN
            name = TRIM$(MID$(line, 9, STRLEN(line) - 9))
            paren = INSTR(name, "(")
            IF paren > 0 THEN
                name = TRIM$(LEFT$(name, paren))
            ENDIF
            entry = "FN:: " + name
        ENDIF
        IF entry <> "" THEN
            names.ADD(entry)
            lines.ADD(i)
        ENDIF
        i = i + 1
    ENDWHILE
    LISTBOX.CLEAR "lbOutline"
    DEFINT count
    count = names.COUNT
    i = 0
    WHILE i < count
        LISTBOX.ADD "lbOutline", names[i]
        i = i + 1
    ENDWHILE
    outlineLines = lines
ENDSUB

' ---------------------------------------------------------------- file actions
SUB loadFile(path AS STRING)
    loading = TRUE
    filePath = path
    SETTEXT "edCode", FILE.READ(path)
    dirty = FALSE
    loading = FALSE
    LISTBOX.CLEAR "lbOutline"
    scanOutline()
    refreshTitle()
    refreshStatus()
    SETTEXT "edOutput", ""
ENDSUB

SUB doOpen()
    DEFSTR path
    path = FILEDIALOG.OPEN("*.bas")
    IF ISNULL(path) THEN
        RETURN
    ENDIF
    loadFile(path)
ENDSUB

SUB doSaveAs()
    DEFSTR path
    path = FILEDIALOG.SAVE()
    IF ISNULL(path) THEN
        RETURN
    ENDIF
    filePath = path
    doSave()
ENDSUB

SUB doSave()
    IF filePath = "" THEN
        doSaveAs()
        RETURN
    ENDIF
    FILE.WRITE filePath, GETTEXT("edCode")
    dirty = FALSE
    refreshTitle()
    refreshStatus()
    STATUS.SETPANELTEXT "mainWindow", 1, "Saved " + baseName(filePath)
ENDSUB

SUB doNew()
    loading = TRUE
    CLEARTEXT "edCode"
    filePath = ""
    dirty = FALSE
    loading = FALSE
    LISTBOX.CLEAR "lbOutline"
    refreshTitle()
    refreshStatus()
    SETTEXT "edOutput", ""
    SETFOCUS "edCode"
ENDSUB

FUNCTION pythonCommand() AS STRING
    IF ENV.OS = "win32" THEN
        RETURN ENV.EXEDIR + "\\python.exe"
    ENDIF
    RETURN ENV.EXEDIR + "/python3"
ENDFUNCTION

SUB doRun()
    DEFSTR out
    doSave()
    IF filePath = "" THEN
        RETURN
    ENDIF
    SETTEXT "edOutput", "Running " + baseName(filePath) + " ..."
    out = PROCESS.OUTPUT(pythonCommand(), "-m", "abasic", filePath)
    IF out = "" THEN
        out = "OK..."
    ENDIF
    SETTEXT "edOutput", out
    STATUS.SETPANELTEXT "mainWindow", 1, "Run finished"
ENDSUB

' ---------------------------------------------------------------- wiring
SUBID "btnNew" ON CLICK
    doNew()
ENDSUB
SUBID "btnOpen" ON CLICK
    doOpen()
ENDSUB
SUBID "btnSave" ON CLICK
    doSave()
ENDSUB
SUBID "btnUndo" ON CLICK
    CODE.UNDO "edCode"
ENDSUB
SUBID "btnCut" ON CLICK
    CODE.CUT "edCode"
ENDSUB
SUBID "btnCopy" ON CLICK
    CODE.COPY "edCode"
ENDSUB
SUBID "btnPaste" ON CLICK
    CODE.PASTE "edCode"
ENDSUB
SUBID "btnRun" ON CLICK
    doRun()
ENDSUB

SUBID "mNew" ON CLICK
    doNew()
ENDSUB
SUBID "mOpen" ON CLICK
    doOpen()
ENDSUB
SUBID "mSave" ON CLICK
    doSave()
ENDSUB
SUBID "mSaveAs" ON CLICK
    doSaveAs()
ENDSUB
SUBID "mExit" ON CLICK
    APP.EXIT
ENDSUB
SUBID "mUndo" ON CLICK
    CODE.UNDO "edCode"
ENDSUB
SUBID "mCut" ON CLICK
    CODE.CUT "edCode"
ENDSUB
SUBID "mCopy" ON CLICK
    CODE.COPY "edCode"
ENDSUB
SUBID "mPaste" ON CLICK
    CODE.PASTE "edCode"
ENDSUB
SUBID "mSelAll" ON CLICK
    CODE.SELECTALL "edCode"
ENDSUB
SUBID "mRun" ON CLICK
    doRun()
ENDSUB
SUBID "mAbout" ON CLICK
    MESSAGEBOX "ABasic code editor - written in ABasic.", "About"
ENDSUB

HOTKEY "F5", "hkRun"
SUBID "hkRun" ON HOTKEY
    doRun()
ENDSUB

' debounced outline scan: 300 ms after the last keystroke
WCONTROL wTimer 0 0 0 0 0 "tmScan"
TIMER.SETINTERVAL "tmScan", 300
SUBID "tmScan" ON TICK
    TIMER.STOP "tmScan"
    scanOutline()
    refreshStatus()
ENDSUB

SUBID "edCode" ON CHANGE
    IF loading THEN
        RETURN
    ENDIF
    markDirty()
    TIMER.STOP "tmScan"
    TIMER.START "tmScan"
ENDSUB

SUBID "lbOutline" ON SELECT
    DEFINT idx, jumpLine
    idx = LISTBOX.GETSELECTED("lbOutline")
    IF ISNULL(idx) THEN
        RETURN
    ENDIF
    IF idx < 0 THEN
        RETURN
    ENDIF
    IF idx < outlineLines.COUNT THEN
        jumpLine = outlineLines[idx]
        CODE.SETCURSOR "edCode", jumpLine, 0
        SETFOCUS "edCode"
    ENDIF
ENDSUB

' ---------------------------------------------------------------- start
IF KWARGS.COUNT > 0 THEN
    IF FILE.EXISTS(KWARGS.GET(0)) THEN
        loadFile(KWARGS.GET(0))
    ELSE
        MESSAGEBOX "File not found: " + KWARGS.GET(0), "ABasic"
    ENDIF
ELSE
    refreshTitle()
    refreshStatus()
    scanOutline()
ENDIF

WAIT
