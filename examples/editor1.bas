' editor1.bas - the ABasic code editor, layout edition.
' Run:  python -m abasic examples/editor1.bas [file-to-open.bas]
'
' Same program as editor.bas - multi-tab editing, menus, toolbar, Find /
' Replace, navigation panel - but with NO absolute x/y positioning:
' every control is placed by docking (SETDOCK) or by sizer layout
' (wVbox / wHbox / LAYOUT.SET with the FLEX property), so the window
' rearranges itself natively on resize.
'
' Layout map:
'   mainWindow
'    +- tbMain      wToolbar   docked TOP
'    +- navPanel    wPanel     docked LEFT (width 210)
'    |               +- lblOutline  wStatic   (fixed height)
'    |               +- lbOutline   wListbox  (FLEX 1 - grows)
'    +- tabs        wTabcontrol docked FILL
'        +- tabs.tabN  page panel, LAYOUT.VERTICAL
'            +- edN    wCodeEditor (FLEX 1 - fills the page)
'   statusbar: native (STATUS.*)

WIN "mainWindow" 1240 700 "ABasic layout:untitled.bas"
SETWINRESIZABLE "mainWindow", TRUE

' ---------------------------------------------------------------- status bar
STATUS.SETTEXT "mainWindow", "Location: untitled.bas"
STATUS.ADDPANEL "mainWindow", 220

' ---------------------------------------------------------------- menus
CREATEMENU "mainMenu"
ADDMENU "mainMenu", "File"
ADDMENUITEM "mainMenu", "File", "New", "mNew"
ADDMENUITEM "mainMenu", "File", "Open...", "mOpen"
ADDMENUSEPARATOR "mainMenu", "File"
ADDMENU "mainMenu.File", "Recent"
ADDMENUSEPARATOR "mainMenu", "File"
ADDMENUITEM "mainMenu", "File", "Save", "mSave"
ADDMENUITEM "mainMenu", "File", "Save As...", "mSaveAs"
ADDMENUITEM "mainMenu", "File", "Close Tab", "mCloseTab"
ADDMENUITEM "mainMenu", "File", "Exit", "mExit"
ADDMENU "mainMenu", "Edit"
ADDMENUITEM "mainMenu", "Edit", "Undo", "mUndo"
ADDMENUITEM "mainMenu", "Edit", "Cut", "mCut"
ADDMENUITEM "mainMenu", "Edit", "Copy", "mCopy"
ADDMENUITEM "mainMenu", "Edit", "Paste", "mPaste"
ADDMENUITEM "mainMenu", "Edit", "Find / Replace...", "mFind"
ADDMENUITEM "mainMenu", "Edit", "Select All", "mSelAll"
ADDMENU "mainMenu", "Execute"
ADDMENUITEM "mainMenu", "Execute", "Run (F5)", "mRun"
ADDMENU "mainMenu", "Options"
ADDMENUCHECK "mainMenu", "Options", "Dark theme", "mOptDark"
ADDMENUCHECK "mainMenu", "Options", "Light theme", "mOptLight"
ADDMENUSEPARATOR "mainMenu", "Options"
ADDMENUITEM "mainMenu", "Options", "Choose font...", "mOptFont"
ADDMENUITEM "mainMenu", "Options", "Increase font size", "mOptBigger"
ADDMENUITEM "mainMenu", "Options", "Decrease font size", "mOptSmaller"
ADDMENUSEPARATOR "mainMenu", "Options"
ADDMENUCHECK "mainMenu", "Options", "Block caret", "mOptBlock"
ADDMENU "mainMenu", "Help"
ADDMENUITEM "mainMenu", "Help", "About", "mAbout"
SETMENU "mainWindow", "mainMenu"
SETMENUCHECKED "mOptDark", TRUE
SETMENUCHECKED "mOptBlock", TRUE
MENU.SHORTCUT "CTRL+N", "mNew"
MENU.SHORTCUT "CTRL+O", "mOpen"
MENU.SHORTCUT "CTRL+S", "mSave"
MENU.SHORTCUT "CTRL+W", "mCloseTab"
MENU.SHORTCUT "CTRL+Z", "mUndo"
MENU.SHORTCUT "CTRL+X", "mCut"
MENU.SHORTCUT "CTRL+C", "mCopy"
MENU.SHORTCUT "CTRL+V", "mPaste"
MENU.SHORTCUT "CTRL+F", "mFind"
MENU.SHORTCUT "CTRL+A", "mSelAll"

' ---------------------------------------------------------------- program state
DEFLIST openPaths
DEFLIST tabDirty
DEFLIST tabEditors
DEFLIST outlineLines
DEFLIST recentPaths
DEFLIST recentItems
DEFBOOL loading
DEFBOOL findBuilt
DEFBOOL runActive
DEFSTR panelMode
DEFSTR editorTheme
DEFSTR editorFont
DEFINT editorSize
DEFBOOL caretBlock
DEFINT bufferCount
DEFINT runJob
editorTheme = "DARK"
editorFont = "Consolas,10"
editorSize = 10
caretBlock = TRUE

' ---------------------------------------------------------------- toolbar
' Docked TOP: a full-width strip; the toolbar keeps its height.
WCONTROL wToolbar 0 0 0 34 0 "tbMain" "mainWindow"
SETDOCK "tbMain", "TOP"
TOOLBAR.ADDBUTTON "tbMain", "btnNew", "New", ENV.APPDIR + "/icons/new.png", "New file"
TOOLBAR.ADDBUTTON "tbMain", "btnOpen", "Open", ENV.APPDIR + "/icons/open.png", "Open file"
TOOLBAR.ADDBUTTON "tbMain", "btnSave", "Save", ENV.APPDIR + "/icons/save.png", "Save file"
TOOLBAR.ADDBUTTON "tbMain", "btnSaveAs", "Save As", ENV.APPDIR + "/icons/save.png", "Save as a new file"
TOOLBAR.ADDBUTTON "tbMain", "btnUndo", "Undo", ENV.APPDIR + "/icons/undo.png", "Undo"
TOOLBAR.ADDBUTTON "tbMain", "btnCut", "Cut", ENV.APPDIR + "/icons/cut.png", "Cut"
TOOLBAR.ADDBUTTON "tbMain", "btnCopy", "Copy", ENV.APPDIR + "/icons/copy.png", "Copy"
TOOLBAR.ADDBUTTON "tbMain", "btnPaste", "Paste", ENV.APPDIR + "/icons/paste.png", "Paste"
TOOLBAR.ADDSEPARATOR "tbMain"
TOOLBAR.ADDBUTTON "tbMain", "btnFind", "Find", ENV.APPDIR + "/icons/find.png", "Find / Replace"
TOOLBAR.ADDBUTTON "tbMain", "btnCode", "CODE", ENV.APPDIR + "/icons/code.png", "SUB.FN.ID view"
TOOLBAR.ADDBUTTON "tbMain", "btnGui", "GUI", ENV.APPDIR + "/icons/gui.png", "List GUI elements"
TOOLBAR.ADDBUTTON "tbMain", "btnVars", "VARS", ENV.APPDIR + "/icons/vars.png", "List variables"
TOOLBAR.ADDBUTTON "tbMain", "btnCloseTab", "Close", ENV.APPDIR + "/icons/close.png", "Close the current tab"
TOOLBAR.ADDSEPARATOR "tbMain"
TOOLBAR.ADDBUTTON "tbMain", "btnRun", "Run", ENV.APPDIR + "/icons/run.png", "Run (F5)"

' ---------------------------------------------------------------- navigation
' Docked LEFT: a full-height strip; the panel keeps its width (210). Its
' children are packed by a vertical sizer - the caption stays its natural
' height and the list gets FLEX 1, so it grows with the panel.
WCONTROL wPanel 0 0 210 0 0 "navPanel" "mainWindow"
SETDOCK "navPanel", "LEFT"
LAYOUT.SET "navPanel", "VERTICAL"
LAYOUT.SPACING "navPanel", 6
WCONTROL wStatic 0 0 0 0 "navPanel" "lblOutline" "mainWindow"
SETTEXT "lblOutline", "Code Navigation"
WCONTROL wListbox 0 0 0 0 "navPanel" "lbOutline" "mainWindow"
SETCONTROLPROP "lbOutline", "FLEX", 1

' ---------------------------------------------------------------- tabbed editors
' Docked FILL: whatever client area the toolbar and the navigation panel
' did not take. Each tab PAGE is layout-managed too (see openBuffer), so
' the code editor fills its page without a single coordinate.
WCONTROL wTabcontrol 0 0 0 0 0 "tabs" "mainWindow"
SETDOCK "tabs", "FILL"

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
SUBID "btnSaveAs" ON CLICK
    doSaveAs()
ENDSUB
SUBID "btnCode" ON CLICK
    scanOutline()
ENDSUB
SUBID "btnCloseTab" ON CLICK
    closeTab()
ENDSUB
SUBID "btnUndo" ON CLICK
    CODE.UNDO curEditor()
ENDSUB
SUBID "btnCut" ON CLICK
    CODE.CUT curEditor()
ENDSUB
SUBID "btnCopy" ON CLICK
    CODE.COPY curEditor()
ENDSUB
SUBID "btnPaste" ON CLICK
    CODE.PASTE curEditor()
ENDSUB
SUBID "btnFind" ON CLICK
    showFind()
ENDSUB
SUBID "btnGui" ON CLICK
    scanGuiElements()
ENDSUB
SUBID "btnVars" ON CLICK
    scanVariables()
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
SUBID "mCloseTab" ON CLICK
    closeTab()
ENDSUB
SUBID "mExit" ON CLICK
    APP.EXIT
ENDSUB
SUBID "mUndo" ON CLICK
    CODE.UNDO curEditor()
ENDSUB
SUBID "mCut" ON CLICK
    CODE.CUT curEditor()
ENDSUB
SUBID "mCopy" ON CLICK
    CODE.COPY curEditor()
ENDSUB
SUBID "mPaste" ON CLICK
    CODE.PASTE curEditor()
ENDSUB
SUBID "mFind" ON CLICK
    showFind()
ENDSUB
SUBID "mSelAll" ON CLICK
    CODE.SELECTALL curEditor()
ENDSUB
SUBID "mRun" ON CLICK
    doRun()
ENDSUB
SUBID "mAbout" ON CLICK
    MESSAGEBOX "ABasic code editor (layout edition) - written in ABasic.", "About"
ENDSUB

SUBID "mOptDark" ON CLICK
    setEditorTheme("DARK")
ENDSUB

SUBID "mOptLight" ON CLICK
    setEditorTheme("LIGHT")
ENDSUB

SUBID "mOptFont" ON CLICK
    DEFSTR spec
    spec = FONTDIALOG.CHOOSE()
    IF ISNULL(spec) = FALSE THEN
        DEFSTR parts
        parts = SPLIT$(spec, ",")
        editorFont = spec
        editorSize = VAL(parts[1])
        applyEditorFont()
    ENDIF
ENDSUB

SUBID "mOptBigger" ON CLICK
    bumpFontSize(1)
ENDSUB

SUBID "mOptSmaller" ON CLICK
    bumpFontSize(-1)
ENDSUB

SUBID "mOptBlock" ON CLICK
    DEFINT i
    IF caretBlock THEN
        caretBlock = FALSE
        FOR i = 0 TO tabEditors.COUNT - 1
            CODE.SETCARET tabEditors[i], "LINE"
        NEXT
        SETMENUCHECKED "mOptBlock", FALSE
    ELSE
        caretBlock = TRUE
        FOR i = 0 TO tabEditors.COUNT - 1
            CODE.SETCARET tabEditors[i], "BLOCK"
        NEXT
        SETMENUCHECKED "mOptBlock", TRUE
    ENDIF
ENDSUB

SUBID "mainWindow" ON CLOSE
    DEFSTR answer
    IF anyDirty() THEN
        answer = ASK("Unsaved changes", "Save changes before quitting?", "YESNOCANCEL", "WARNING")
        IF answer = "CANCEL" THEN
            EVENT.CANCEL = TRUE
        ELSEIF answer = "YES" THEN
            saveAll()
        ENDIF
    ENDIF
ENDSUB

HOTKEY "F5", "hkRun"
SUBID "hkRun" ON HOTKEY
    doRun()
ENDSUB

' debounced poll: tracks dirty state and rescans the outline while typing
WCONTROL wTimer 0 0 0 0 0 "tmScan" "mainWindow"
TIMER.SETINTERVAL "tmScan", 300
TIMER.START "tmScan"
SUBID "tmScan" ON TICK
    syncCurrentTab()
    refreshStatus()
    checkRun()
ENDSUB

SUBID "tabs" ON SELECT
    refreshAll()
    SETFOCUS curEditor()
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
        CODE.SETCURSOR curEditor(), jumpLine, 0
        SETFOCUS curEditor()
    ENDIF
ENDSUB

SUBID "mRecent0" ON CLICK
    openRecent(0)
ENDSUB
SUBID "mRecent1" ON CLICK
    openRecent(1)
ENDSUB
SUBID "mRecent2" ON CLICK
    openRecent(2)
ENDSUB
SUBID "mRecent3" ON CLICK
    openRecent(3)
ENDSUB
SUBID "mRecent4" ON CLICK
    openRecent(4)
ENDSUB
SUBID "btnFindNext" ON CLICK
    findNext()
ENDSUB
SUBID "btnReplaceOne" ON CLICK
    replaceOne()
ENDSUB
SUBID "btnReplaceAll" ON CLICK
    replaceAll()
ENDSUB

' ---------------------------------------------------------------- helpers
FUNCTION curIndex() AS INTEGER
    DEFINT i
    i = TAB.GETSELECTED("tabs")
    IF ISNULL(i) THEN
        RETURN 0
    ENDIF
    RETURN i
ENDFUNCTION

FUNCTION curEditor() AS STRING
    IF tabEditors.COUNT = 0 THEN
        RETURN ""
    ENDIF
    RETURN tabEditors[curIndex()]
ENDFUNCTION

FUNCTION curPath() AS STRING
    DEFINT i
    i = curIndex()
    IF i >= openPaths.COUNT THEN
        RETURN ""
    ENDIF
    RETURN openPaths[i]
ENDFUNCTION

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

FUNCTION nthToken(s AS STRING, n AS INTEGER) AS STRING
    DEFSTR cur
    DEFINT i, count
    cur = ""
    count = 0
    i = 0
    WHILE i < STRLEN(s)
        IF MID$(s, i, 1) = " " THEN
            IF cur <> "" THEN
                count = count + 1
                IF count = n THEN
                    RETURN cur
                ENDIF
                cur = ""
            ENDIF
        ELSE
            cur = cur + MID$(s, i, 1)
        ENDIF
        i = i + 1
    ENDWHILE
    IF cur <> "" THEN
        count = count + 1
        IF count = n THEN
            RETURN cur
        ENDIF
    ENDIF
    RETURN ""
ENDFUNCTION

FUNCTION lastQuoted(s AS STRING) AS STRING
    DEFINT i, endQ
    endQ = -1
    i = STRLEN(s) - 1
    WHILE i >= 0
        IF MID$(s, i, 1) = "\"" THEN
            IF endQ < 0 THEN
                endQ = i
            ELSE
                RETURN MID$(s, i + 1, endQ - i - 1)
            ENDIF
        ENDIF
        i = i - 1
    ENDWHILE
    RETURN ""
ENDFUNCTION

FUNCTION typeLabel(kwd AS STRING) AS STRING
    IF kwd = "INT" THEN
        RETURN "INTEGER"
    ELSEIF kwd = "NUM" THEN
        RETURN "NUMBER"
    ELSEIF kwd = "STR" THEN
        RETURN "STRING"
    ELSEIF kwd = "BOOL" THEN
        RETURN "BOOLEAN"
    ENDIF
    RETURN kwd
ENDFUNCTION

' ---------------------------------------------------------------- options
SUB setEditorTheme(name AS STRING)
    DEFINT i
    editorTheme = name
    FOR i = 0 TO tabEditors.COUNT - 1
        CODE.SETTHEME tabEditors[i], name
    NEXT
    IF name = "DARK" THEN
        SETMENUCHECKED "mOptDark", TRUE
        SETMENUCHECKED "mOptLight", FALSE
    ELSE
        SETMENUCHECKED "mOptDark", FALSE
        SETMENUCHECKED "mOptLight", TRUE
    ENDIF
    STATUS.SETPANELTEXT "mainWindow", 1, "theme: " + name
ENDSUB

SUB applyEditorFont()
    DEFINT i
    FOR i = 0 TO tabEditors.COUNT - 1
        CODE.SETFONT tabEditors[i], editorFont
    NEXT
    STATUS.SETPANELTEXT "mainWindow", 1, "font: " + editorFont
ENDSUB

SUB bumpFontSize(delta AS INTEGER)
    editorSize = editorSize + delta
    IF editorSize < 8 THEN
        editorSize = 8
    ENDIF
    IF editorSize > 28 THEN
        editorSize = 28
    ENDIF
    editorFont = LEFT$(editorFont, INSTR(editorFont, ",")) + "," + STR$(editorSize)
    applyEditorFont()
ENDSUB

' ---------------------------------------------------------------- refresh
SUB refreshTitle()
    DEFSTR caption
    caption = "ABasic layout:" + baseName(curPath())
    IF tabDirty[curIndex()] THEN
        caption = caption + " *"
    ENDIF
    SETWINCAPTION "mainWindow", caption
ENDSUB

SUB refreshStatus()
    DEFSTR where
    DEFINT ln, col
    IF curPath() = "" THEN
        where = "untitled.bas"
    ELSE
        where = curPath()
    ENDIF
    IF curEditor() = "" THEN
        STATUS.SETTEXT "mainWindow", "Location: " + where
        RETURN
    ENDIF
    ln = CODE.GETLINE(curEditor())
    col = CODE.GETCOLUMN(curEditor())
    STATUS.SETTEXT "mainWindow", "Location: " + where
    STATUS.SETPANELTEXT "mainWindow", 1, "Ln " + STR$(ln + 1) + ", Col " + STR$(col + 1) + "  Lines: " + STR$(CODE.LINECOUNT(curEditor()))
ENDSUB

SUB refreshAll()
    refreshTitle()
    refreshStatus()
    IF panelMode = "GUI" THEN
        scanGuiElements()
    ELSEIF panelMode = "VARS" THEN
        scanVariables()
    ELSE
        scanOutline()
    ENDIF
ENDSUB

' ---------------------------------------------------------------- scans
SUB fillOutline(entries AS LIST, lines AS LIST)
    DEFINT i, count
    LISTBOX.CLEAR "lbOutline"
    count = entries.COUNT
    i = 0
    WHILE i < count
        LISTBOX.ADD "lbOutline", entries[i]
        i = i + 1
    ENDWHILE
    outlineLines = lines
ENDSUB

SUB scanOutline()
    DEFINT total, i, q1, q2, paren, onPos, cPos
    DEFSTR line, upper, name, entry, eventText
    DEFLIST entries, lines
    panelMode = "CODE"
    total = CODE.LINECOUNT(curEditor())
    i = 0
    WHILE i < total
        line = CODE.GETLINECONTENT(curEditor(), i)
        upper = UPPER$(TRIM$(line))
        name = ""
        entry = ""
        IF INSTR(upper, "SUBID ") >= 0 AND INSTR(upper, " ON ") >= 0 THEN
            q1 = INSTR(line, "\"")
            IF q1 >= 0 THEN
                q2 = INSTR(q1 + 1, line, "\"")
                IF q2 > q1 THEN
                    name = MID$(line, q1 + 1, q2 - q1 - 1)
                    onPos = INSTR(upper, " ON ")
                    eventText = TRIM$(MID$(line, onPos + 4, STRLEN(line) - onPos - 4))
                    cPos = INSTR(eventText, "'")
                    IF cPos > 0 THEN
                        eventText = TRIM$(LEFT$(eventText, cPos))
                    ENDIF
                    entry = "SUBID:: " + name + " ON " + eventText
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
            entries.ADD(entry)
            lines.ADD(i)
        ENDIF
        i = i + 1
    ENDWHILE
    fillOutline(entries, lines)
ENDSUB

SUB scanGuiElements()
    DEFINT total, i
    DEFSTR line, upper, ctype, name, entry
    DEFLIST entries, lines
    panelMode = "GUI"
    total = CODE.LINECOUNT(curEditor())
    i = 0
    WHILE i < total
        line = TRIM$(CODE.GETLINECONTENT(curEditor(), i))
        upper = UPPER$(line)
        IF LEFT$(upper, 9) = "WCONTROL " THEN
            ctype = nthToken(line, 2)
            name = lastQuoted(line)
            IF name <> "" THEN
                entries.ADD("GUI:: " + ctype + " \"" + name + "\"")
                lines.ADD(i)
            ENDIF
        ENDIF
        i = i + 1
    ENDWHILE
    fillOutline(entries, lines)
ENDSUB

SUB scanVariables()
    DEFINT total, i, eq
    DEFSTR line, upper, trimmed, rest, kwd, namesPart, one, entry
    DEFLIST entries, lines, names
    panelMode = "VARS"
    total = CODE.LINECOUNT(curEditor())
    i = 0
    WHILE i < total
        line = CODE.GETLINECONTENT(curEditor(), i)
        trimmed = TRIM$(line)
        upper = UPPER$(trimmed)
        entry = ""
        IF LEFT$(upper, 3) = "DEF" AND INSTR(upper, " ") > 0 THEN
            rest = MID$(trimmed, 3, STRLEN(trimmed) - 3)
            kwd = nthToken(rest, 1)
            namesPart = TRIM$(MID$(rest, STRLEN(kwd) + 1, STRLEN(rest) - STRLEN(kwd)))
            names = SPLIT$(namesPart, ",")
            IF names.COUNT > 0 THEN
                one = TRIM$(names[0])
                IF one <> "" THEN
                    entries.ADD("VAR:: " + one + "  " + typeLabel(UPPER$(kwd)))
                    lines.ADD(i)
                ENDIF
                IF names.COUNT > 1 THEN
                    one = TRIM$(names[1])
                    IF one <> "" THEN
                        entries.ADD("VAR:: " + one + "  " + typeLabel(UPPER$(kwd)))
                        lines.ADD(i)
                    ENDIF
                ENDIF
                IF names.COUNT > 2 THEN
                    one = TRIM$(names[2])
                    IF one <> "" THEN
                        entries.ADD("VAR:: " + one + "  " + typeLabel(UPPER$(kwd)))
                        lines.ADD(i)
                    ENDIF
                ENDIF
            ENDIF
        ELSEIF LEFT$(upper, 6) = "CONST " THEN
            eq = INSTR(trimmed, "=")
            IF eq > 6 THEN
                entries.ADD("VAR:: " + TRIM$(MID$(trimmed, 6, eq - 6)) + "  CONST")
                lines.ADD(i)
            ENDIF
        ENDIF
        IF entry <> "" THEN
            entries.ADD(entry)
            lines.ADD(i)
        ENDIF
        i = i + 1
    ENDWHILE
    fillOutline(entries, lines)
ENDSUB

SUB syncCurrentTab()
    DEFINT i
    DEFBOOL wasDirty
    i = curIndex()
    IF i >= tabDirty.COUNT THEN
        RETURN
    ENDIF
    wasDirty = tabDirty[i]
    IF loading THEN
        RETURN
    ENDIF
    IF CODE.ISMODIFIED(curEditor()) THEN
        tabDirty[i] = TRUE
        IF wasDirty = FALSE THEN
            refreshTitle()
            IF panelMode = "CODE" THEN
                scanOutline()
            ENDIF
        ENDIF
    ENDIF
ENDSUB

' ---------------------------------------------------------------- buffers
SUB openBuffer(path AS STRING, title AS STRING)
    DEFSTR edName, pageName
    loading = TRUE
    TAB.ADD "tabs", title
    pageName = "tabs.tab" + STR$(bufferCount)
    LAYOUT.SET pageName, "VERTICAL"
    LAYOUT.SPACING pageName, 2
    edName = "ed" + STR$(bufferCount)
    bufferCount = bufferCount + 1
    WCONTROL wCodeEditor 0 0 0 0 pageName edName "mainWindow"
    SETCONTROLPROP edName, "FLEX", 1
    CODE.SETLANGUAGE edName, "ABASIC"
    CODE.SETTHEME edName, editorTheme
    CODE.SETFONT edName, editorFont
    CODE.SETLINENUMBERS edName, TRUE
    CODE.SETAUTINDENT edName, TRUE
    CODE.SETFOLDING edName, TRUE
    IF path <> "" THEN
        SETTEXT edName, FILE.READ(path)
        CODE.SETSAVEPOINT edName
    ENDIF
    openPaths.ADD(path)
    tabDirty.ADD(FALSE)
    tabEditors.ADD(edName)
    loading = FALSE
    TAB.SELECT "tabs", TAB.COUNT("tabs") - 1
    panelMode = "CODE"
    refreshAll()
    SETFOCUS edName
ENDSUB

SUB openPath(path AS STRING)
    DEFINT i, total
    rememberRecent(path)
    total = openPaths.COUNT
    i = 0
    WHILE i < total
        IF openPaths[i] = path THEN
            TAB.SELECT "tabs", i
            refreshAll()
            RETURN
        ENDIF
        i = i + 1
    ENDWHILE
    openBuffer(path, baseName(path))
ENDSUB

FUNCTION anyDirty() AS BOOLEAN
    DEFINT i
    i = 0
    WHILE i < tabDirty.COUNT
        IF tabDirty[i] THEN
            RETURN TRUE
        ENDIF
        i = i + 1
    ENDWHILE
    RETURN FALSE
ENDFUNCTION

SUB closeTab()
    DEFINT i, count
    count = TAB.COUNT("tabs")
    IF count = 0 THEN
        RETURN
    ENDIF
    DEFSTR answer
    i = curIndex()
    IF tabDirty[i] THEN
        answer = ASK("Unsaved changes", "Save changes to " + baseName(curPath()) + "?", "YESNOCANCEL", "WARNING")
        IF answer = "CANCEL" THEN
            RETURN
        ELSEIF answer = "YES" THEN
            doSave()
            IF tabDirty[i] THEN
                RETURN
            ENDIF
        ENDIF
    ENDIF
    TAB.DELETE "tabs", i
    openPaths.REMOVE(i)
    tabDirty.REMOVE(i)
    tabEditors.REMOVE(i)
    count = TAB.COUNT("tabs")
    IF count = 0 THEN
        openBuffer("", "untitled.bas")
        RETURN
    ENDIF
    IF i >= count THEN
        i = count - 1
    ENDIF
    TAB.SELECT "tabs", i
    refreshAll()
    SETFOCUS curEditor()
ENDSUB

' ---------------------------------------------------------------- file actions
SUB openRecent(idx AS INTEGER)
    IF idx >= recentPaths.COUNT THEN
        RETURN
    ENDIF
    openPath(recentPaths[idx])
ENDSUB

SUB loadRecent()
    DEFINT i
    DEFSTR path
    FOR i = 0 TO 4
        path = CONFIG.GET("recent" + STR$(i))
        IF ISNULL(path) THEN
            path = ""
        ENDIF
        IF path <> "" THEN
            recentPaths.ADD(path)
        ENDIF
    NEXT
    refreshRecentMenu()
ENDSUB

SUB refreshRecentMenu()
    ' the Recent submenu is rebuilt on every change: the live items are
    ' removed and re-added from recentPaths, so the menu is always exactly
    ' as long as the list
    DEFINT i
    DEFSTR item
    FOR i = 0 TO recentItems.COUNT - 1
        REMOVEMENUITEM recentItems[i]
    NEXT
    recentItems.CLEAR()
    FOR i = 0 TO recentPaths.COUNT - 1
        item = "mRecent" + STR$(i)
        ADDMENUITEM "mainMenu.File.Recent", recentPaths[i], item
        recentItems.ADD(item)
    NEXT
ENDSUB

SUB rememberRecent(path AS STRING)
    DEFINT i
    DEFSTR one
    IF path = "" THEN
        RETURN
    ENDIF
    DEFLIST updated
    updated.ADD(path)
    FOR i = 0 TO recentPaths.COUNT - 1
        IF recentPaths[i] <> path AND updated.COUNT < 5 THEN
            updated.ADD(recentPaths[i])
        ENDIF
    NEXT
    recentPaths = updated
    FOR i = 0 TO 4
        IF i < recentPaths.COUNT THEN
            CONFIG.SET "recent" + STR$(i), recentPaths[i]
        ENDIF
    NEXT
    refreshRecentMenu()
ENDSUB

SUB doOpen()
    DEFSTR path
    path = FILEDIALOG.OPEN("*.bas")
    IF ISNULL(path) THEN
        RETURN
    ENDIF
    openPath(path)
ENDSUB

SUB doSaveAs()
    DEFSTR path
    path = FILEDIALOG.SAVE()
    IF ISNULL(path) THEN
        RETURN
    ENDIF
    openPaths[curIndex()] = path
    TAB.SETTITLE "tabs", curIndex(), baseName(path)
    doSave()
ENDSUB

SUB doSave()
    DEFSTR path
    path = curPath()
    IF path = "" THEN
        doSaveAs()
        RETURN
    ENDIF
    FILE.WRITE path, GETTEXT(curEditor())
    CODE.SETSAVEPOINT curEditor()
    tabDirty[curIndex()] = FALSE
    refreshTitle()
    refreshStatus()
    STATUS.SETPANELTEXT "mainWindow", 1, "Saved " + baseName(path)
ENDSUB

SUB saveAll()
    DEFINT i, total
    total = TAB.COUNT("tabs")
    FOR i = 0 TO total - 1
        IF tabDirty[i] THEN
            TAB.SELECT "tabs", i
            syncCurrentTab()
            doSave()
        ENDIF
    NEXT
ENDSUB

SUB doNew()
    DEFSTR title
    IF TAB.COUNT("tabs") = 0 THEN
        title = "untitled.bas"
    ELSE
        title = "untitled" + STR$(TAB.COUNT("tabs")) + ".bas"
    ENDIF
    openBuffer("", title)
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
    IF curPath() = "" THEN
        RETURN
    ENDIF
    runJob = PROCESS.START(pythonCommand(), "-m", "abasic", curPath())
    runActive = TRUE
    STATUS.SETPANELTEXT "mainWindow", 1, "Running " + baseName(curPath()) + "..."
ENDSUB

SUB checkRun()
    DEFSTR out
    IF runActive = FALSE THEN
        RETURN
    ENDIF
    IF PROCESS.DONE(runJob) = FALSE THEN
        RETURN
    ENDIF
    runActive = FALSE
    out = PROCESS.RESULT(runJob)
    IF out <> "" THEN
        PRINT out
    ENDIF
    STATUS.SETPANELTEXT "mainWindow", 1, "Run finished"
ENDSUB

' ---------------------------------------------------------------- find / replace
' The Find / Replace window is built once on first use - its controls are
' arranged with a vertical sizer of horizontal rows, no coordinates.
SUB showFind()
    IF findBuilt THEN
        SHOWWIN "findWin"
        SETFOCUS "txtFind"
        RETURN
    ENDIF
    findBuilt = TRUE
    WIN "findWin" 380 210 "Find / Replace"
    WCONTROL wVbox 0 0 0 0 "findWin" "fbox" "findWin"
    LAYOUT.SET "fbox", "VERTICAL"
    LAYOUT.SPACING "fbox", 10
    WCONTROL wHbox 0 0 0 0 "fbox" "frow1" "findWin"
    WCONTROL wStatic 0 0 0 0 "frow1" "lblFind" "findWin"
    SETTEXT "lblFind", "Find:"
    WCONTROL wEditbox 0 0 0 0 "frow1" "txtFind" "findWin"
    SETCONTROLPROP "txtFind", "FLEX", 1
    WCONTROL wHbox 0 0 0 0 "fbox" "frow2" "findWin"
    WCONTROL wStatic 0 0 0 0 "frow2" "lblReplace" "findWin"
    SETTEXT "lblReplace", "Replace:"
    WCONTROL wEditbox 0 0 0 0 "frow2" "txtReplace" "findWin"
    SETCONTROLPROP "txtReplace", "FLEX", 1
    WCONTROL wHbox 0 0 0 0 "fbox" "frow3" "findWin"
    WCONTROL wCheckbox 0 0 0 0 "frow3" "chkCase" "findWin"
    SETTEXT "chkCase", "Match case"
    WCONTROL wCheckbox 0 0 0 0 "frow3" "chkRegex" "findWin"
    SETTEXT "chkRegex", "Regex"
    WCONTROL wHbox 0 0 0 0 "fbox" "frow4" "findWin"
    WCONTROL wButton 0 0 0 0 "frow4" "btnFindNext" "findWin"
    SETTEXT "btnFindNext", "Find Next"
    WCONTROL wButton 0 0 0 0 "frow4" "btnReplaceOne" "findWin"
    SETTEXT "btnReplaceOne", "Replace"
    WCONTROL wButton 0 0 0 0 "frow4" "btnReplaceAll" "findWin"
    SETTEXT "btnReplaceAll", "Replace All"
    SHOWWIN "findWin"
    SETFOCUS "txtFind"
ENDSUB

FUNCTION findCase() AS BOOLEAN
    RETURN GETCONTROLPROP("chkCase", "CHECKED")
ENDFUNCTION

FUNCTION findRegex() AS BOOLEAN
    RETURN GETCONTROLPROP("chkRegex", "CHECKED")
ENDFUNCTION

SUB findNext()
    DEFSTR needle
    needle = GETTEXT("txtFind")
    IF needle = "" THEN
        CODE.CLEARMARKS curEditor()
        RETURN
    ENDIF
    CODE.FIND curEditor(), needle, findCase(), FALSE, findRegex()
ENDSUB


SUB replaceOne()
    DEFSTR needle, replacement
    needle = GETTEXT("txtFind")
    replacement = GETTEXT("txtReplace")
    IF needle = "" THEN
        RETURN
    ENDIF
    CODE.REPLACE curEditor(), needle, replacement, findCase(), findRegex()
    IF CODE.ISMODIFIED(curEditor()) THEN
        tabDirty[curIndex()] = TRUE
        refreshTitle()
    ENDIF
ENDSUB

SUB replaceAll()
    DEFSTR needle, replacement
    needle = GETTEXT("txtFind")
    replacement = GETTEXT("txtReplace")
    IF needle = "" THEN
        RETURN
    ENDIF
    CODE.REPLACEALL curEditor(), needle, replacement, findCase(), findRegex()
    IF CODE.ISMODIFIED(curEditor()) THEN
        tabDirty[curIndex()] = TRUE
        refreshTitle()
    ENDIF
ENDSUB

' ---------------------------------------------------------------- start
loadRecent()
IF KWARGS.COUNT > 0 THEN
    IF FILE.EXISTS(KWARGS.GET(0)) THEN
        openPath(KWARGS.GET(0))
    ELSE
        openBuffer("", "untitled.bas")
        MESSAGEBOX "File not found: " + KWARGS.GET(0), "ABasic"
    ENDIF
ELSE
    openBuffer("", "untitled.bas")
ENDIF

WAIT
