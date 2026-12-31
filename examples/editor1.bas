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
ADDMENUITEM "mainMenu", "Help", "Contents (F1)", "mHelp"
ADDMENUITEM "mainMenu", "Help", "Search Help...", "mHelpSearch"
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
HOTKEY "F1", "mHelp"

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
WCONTROL wToolbar 0 0 0 34 "tbMain" "mainWindow"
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
WCONTROL wPanel 0 0 210 0 "navPanel" "mainWindow"
SETDOCK "navPanel", "LEFT"
LAYOUT.SET "navPanel", "VERTICAL"
LAYOUT.SPACING "navPanel", 6
WCONTROL wStatic 0 0 0 0 "lblOutline" "navPanel"
SETTEXT "lblOutline", "Code Navigation"
WCONTROL wListbox 0 0 0 0 "lbOutline" "navPanel"
SETCONTROLPROP "lbOutline", "FLEX", 1

' ---------------------------------------------------------------- tabbed editors
' Docked FILL: whatever client area the toolbar and the navigation panel
' did not take. Each tab PAGE is layout-managed too (see openBuffer), so
' the code editor fills its page without a single coordinate.
WCONTROL wTabcontrol 0 0 0 0 "tabs" "mainWindow"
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
WCONTROL wTimer 0 0 0 0 "tmScan" "mainWindow"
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
            name = nthToken(line, 7)
            IF LEFT$(name, 1) = "\"" THEN
                name = MID$(name, 1, STRLEN(name) - 2)
            ENDIF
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
    WCONTROL wCodeEditor 0 0 0 0 edName pageName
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
    WCONTROL wVbox 0 0 0 0 "fbox" "findWin"
    LAYOUT.SET "fbox", "VERTICAL"
    LAYOUT.SPACING "fbox", 10
    WCONTROL wHbox 0 0 0 0 "frow1" "fbox"
    WCONTROL wStatic 0 0 0 0 "lblFind" "frow1"
    SETTEXT "lblFind", "Find:"
    WCONTROL wEditbox 0 0 0 0 "txtFind" "frow1"
    SETCONTROLPROP "txtFind", "FLEX", 1
    WCONTROL wHbox 0 0 0 0 "frow2" "fbox"
    WCONTROL wStatic 0 0 0 0 "lblReplace" "frow2"
    SETTEXT "lblReplace", "Replace:"
    WCONTROL wEditbox 0 0 0 0 "txtReplace" "frow2"
    SETCONTROLPROP "txtReplace", "FLEX", 1
    WCONTROL wHbox 0 0 0 0 "frow3" "fbox"
    WCONTROL wCheckbox 0 0 0 0 "chkCase" "frow3"
    SETTEXT "chkCase", "Match case"
    WCONTROL wCheckbox 0 0 0 0 "chkRegex" "frow3"
    SETTEXT "chkRegex", "Regex"
    WCONTROL wHbox 0 0 0 0 "frow4" "fbox"
    WCONTROL wButton 0 0 0 0 "btnFindNext" "frow4"
    SETTEXT "btnFindNext", "Find Next"
    WCONTROL wButton 0 0 0 0 "btnReplaceOne" "frow4"
    SETTEXT "btnReplaceOne", "Replace"
    WCONTROL wButton 0 0 0 0 "btnReplaceAll" "frow4"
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


' -------------------------------------------------------------- help system
' QBASIC-style help: pages are embedded below and rendered in a
' browser window. Links use the help:// scheme and are routed back
' through the NAVIGATE event. F1 or Help > Contents opens it.

DEFDICT helpPages
DEFBOOL helpBuilt, helpWinBuilt
DEFLIST helpHistory
DEFINT helpPos
helpPos = -1

FUNCTION helpHead(title AS STRING) AS STRING
    RETURN REPLACE$("""<!DOCTYPE html><html><head><meta charset="utf-8"><title>%TITLE%</title><style>
body{background:#000080;color:#FFFFFF;font-family:'Segoe UI',Verdana,sans-serif;font-size:14px;margin:14px;line-height:1.45}
h1{color:#FFFF55;font-size:20px;border-bottom:2px solid #FFFF55;padding-bottom:4px;margin-top:0}
h2{color:#55FFFF;font-size:15px;margin-top:26px}
.syn{background:#000060;color:#55FFFF;font-family:Consolas,monospace;font-weight:bold;padding:7px 12px;margin:6px 0;border:1px solid #5555AA}
.ex{background:#000060;color:#FFFFFF;font-family:Consolas,monospace;font-size:13px;padding:7px 12px;margin:6px 0;white-space:pre-wrap;border:1px solid #5555AA}
a{color:#FFFF55}
table{border-collapse:collapse;width:100%;margin:8px 0}
td,th{border:1px solid #5555AA;padding:4px 8px;font-size:13px;text-align:left;vertical-align:top}
th{color:#FFFF55}
.note{color:#BBBBDD;font-size:12px}
code{font-family:Consolas,monospace;color:#55FFFF}
.home{margin-top:22px}
</style></head><body>""", "%TITLE%", title)
ENDFUNCTION

FUNCTION fixupHelp(html AS STRING) AS STRING
    DEFSTR threeq
    threeq = CHR$(34) + CHR$(34) + CHR$(34)
    RETURN REPLACE$(REPLACE$(html, "%Q%", threeq), "%S%", "$")
ENDFUNCTION

SUB buildHelp()
    IF helpBuilt THEN
        RETURN
    ENDIF
    helpBuilt = TRUE
    helpPages.ADD("index", fixupHelp(helpHead("ABasic Help - Contents") + """

<h1>ABasic Help</h1>
<p>Welcome to ABasic - a typed BASIC with a built-in wxPython GUI toolkit.
Click a category, then a keyword, or type a word in the <b>Search</b> box
at the top of this window to find one by name. Press <b>F1</b> anywhere
in the editor to reopen this help.</p>
<table>
<tr><th>Category</th><th>Contents</th></tr>
<tr><td><a href='help://types'>Types and variables</a></td><td>DEFINT, DEFSTR, DEFBOOL, DEFNUM, DEFLIST, DEFDICT, DEFDATE, DEFTIME, DEFDATETIME, DEFBYTES, DEFFILE, DEFDB, DEFOBJ, CONST</td></tr>
<tr><td><a href='help://statements'>Statements</a></td><td>IF, FOR, WHILE, DO, EXIT, CONTINUE, SUB, FUNCTION, TRY, PRINT, comments</td></tr>
<tr><td><a href='help://console'>Console input and output</a></td><td>INPUT, CLS, COLOR, BEEP, SOUND</td></tr>
<tr><td><a href='help://oop'>Classes and modules</a></td><td>CLASS, NEW, ME, EXTENDS, MODULE, module scoping</td></tr>
<tr><td><a href='help://strfun'>String functions</a></td><td>STRLEN, LEFT$, RIGHT$, MID$, UPPER$, LOWER$, TRIM$, REPLACE$, SPLIT$, JOIN$, CHR$, INSTR, STR$, VAL, CONVERT</td></tr>
<tr><td><a href='help://mathfun'>Math functions</a></td><td>ABS, SGN, INT, SQR, MIN, MAX, SIN, COS, TAN, LN, LOG, EXP, RND, PI, E, MATH.*</td></tr>
<tr><td><a href='help://dates'>Date and time</a></td><td>DATE, TIME, DATETIME, NOW, TODAY, DATEADD, DATEDIFF, FORMATDATE, FORMATTIME, DATE.*, TIME.*</td></tr>
<tr><td><a href='help://files'>Files and directories</a></td><td>FILE.*, DIR.*, OPENFILE, WRITEFILE, READLINE, EOF</td></tr>
<tr><td><a href='help://jsoncsv'>JSON and CSV</a></td><td>JSON.PARSE, JSON.STRINGIFY, CSV.READ, CSV.WRITE, CSV.READDICT</td></tr>
<tr><td><a href='help://ziplog'>ZIP and LOG</a></td><td>ZIP.CREATE, ZIP.ADD, ZIP.LIST, ZIP.EXTRACT, LOG.INFO, LOG.SETFILE, LOG.SETLEVEL</td></tr>
<tr><td><a href='help://db'>Database (DB)</a></td><td>DB.OPEN, EXEC, QUERY, transactions, parameters, EXECMANY, MIGRATE, LASTID</td></tr>
<tr><td><a href='help://http'>HTTP</a></td><td>HTTP.GET, POST, REQUEST, DOWNLOAD, STREAM - timeouts, headers, cookies</td></tr>
<tr><td><a href='help://ws'>WebSockets</a></td><td>WSOCKET.OPEN, SEND, RECV, CLOSE, ON - real-time connections</td></tr>
<tr><td><a href='help://tasks'>Background tasks</a></td><td>TASK.RUN, AWAIT, TASK.YIELD, CANCEL, ON DONE, JOBS.*</td></tr>
<tr><td><a href='help://process'>Process, ENV, ARGS</a></td><td>PROCESS.OUTPUT, START, READLINE, ENV.*, ARGS, KWARGS</td></tr>
<tr><td><a href='help://config'>CONFIG and PASSWORD</a></td><td>CONFIG.SET, GET, HAS, DELETE, USE - PASSWORD.STRENGTH, LABEL, VALID</td></tr>
<tr><td><a href='help://print'>Printing (PDF)</a></td><td>PRINT.TEXT, PAGEBREAK, PDFSAVE, CLEAR, DIALOG, PREVIEW</td></tr>
<tr><td><a href='help://guiwin'>GUI: windows</a></td><td>WIN, captions, size, position, maximize, modal, APP.*</td></tr>
<tr><td><a href='help://guictrl'>GUI: controls</a></td><td>WCONTROL order, parents, names, SETCONTROLPROP, generic commands</td></tr>
<tr><td><a href='help://guiinput'>GUI: input widgets</a></td><td>wEditbox, wEditarea, wButton, wCheckbox, wRadiobutton, wToggle, wSlider, wProgressbar, wSpinner, wCombobox, wListbox, wPassword, wMasked</td></tr>
<tr><td><a href='help://guipick'>GUI: pickers and viewers</a></td><td>wDatepicker (FORMAT), wTimepicker, wCalendar, wColorPicker, wFilePicker, wHyperlink, wImage, wMarkdown, wRichedit, wCanvas</td></tr>
<tr><td><a href='help://guicoll'>GUI: collections</a></td><td>LISTVIEW.*, TREE.*, TAB.*</td></tr>
<tr><td><a href='help://guimenu'>GUI: menus, toolbar, statusbar</a></td><td>CREATEMENU, ADDMENU, ADDMENUITEM, MENU.SHORTCUT, TOOLBAR.*, STATUS.*</td></tr>
<tr><td><a href='help://guimod'>GUI: tool modules</a></td><td>CODE.*, BROWSER.*, THEME, LAYOUT, MOUSE, FOCUS, TOAST, TRAY, PROGRESS, RICH, WIZARD</td></tr>
<tr><td><a href='help://guievents'>GUI: events</a></td><td>SUBID ... ON ..., EVENT object, SUBAPP ON START/EXIT, event reference</td></tr>
<tr><td><a href='help://compiler'>Running and compiling</a></td><td>python -m abasic, --check, --jit, --build, packaging</td></tr>
</table>
"""))
    helpPages.ADD("types", fixupHelp(helpHead("Types and variables") + """

<h1>Types and variables</h1>
<p>Every variable is declared with its type before use. Types are static:
assigning the wrong type raises <code>TypeException</code>.</p>
<h2>DEFINT</h2><div class='syn'>DEFINT name [, name...]</div><p>Whole numbers (unbounded integer).</p><div class='ex'>DEFINT age, counter</div><h2>DEFNUM</h2><div class='syn'>DEFNUM name [, name...]</div><p>Floating-point numbers.</p><div class='ex'>DEFNUM price</div><h2>DEFSTR</h2><div class='syn'>DEFSTR name [, name...]</div><p>Text strings.</p><div class='ex'>DEFSTR userName</div><h2>DEFBOOL</h2><div class='syn'>DEFBOOL name [, name...]</div><p>TRUE / FALSE.</p><div class='ex'>DEFBOOL isReady</div><h2>DEFLIST</h2><div class='syn'>DEFLIST name [, name...]</div><p>A growable list. Items of any type.</p><div class='ex'>DEFLIST items</div><h2>DEFDICT</h2><div class='syn'>DEFDICT name [, name...]</div><p>A dictionary: STRING or NUMBER keys, any values.</p><div class='ex'>DEFDICT ages</div><h2>DEFDATE / DEFTIME / DEFDATETIME</h2><div class='syn'>DEFDATE d<br>DEFTIME t<br>DEFDATETIME dt</div><p>Calendar date, time of day, or both. Default NULL.</p><div class='ex'>
DEFDATE due
DEFINT wait = 0
due = DATE(2025, 6, 15)</div><h2>DEFBYTES</h2><div class='syn'>DEFBYTES name</div><p>Raw bytes; convert with <code>CONVERT(text, "BYTES")</code> and back.</p><div class='ex'>DEFBYTES raw
raw = CONVERT("hello", "BYTES")</div><h2>DEFFILE</h2><div class='syn'>DEFFILE name</div><p>A file handle for OPENFILE.</p><div class='ex'>DEFFILE fh</div><h2>DEFDB</h2><div class='syn'>DEFDB name</div><p>A database handle from DB.OPEN.</p><div class='ex'>DEFDB db</div><h2>DEFOBJ</h2><div class='syn'>DEFOBJ name</div><p>An object instance (class) or NULL.</p><div class='ex'>DEFOBJ thing</div><h2>CONST</h2><div class='syn'>CONST NAME = value</div><p>A named value that never changes; assigning to it is an error.</p><div class='ex'>CONST APPNAME = "My Tool"
CONST MAXRETRIES = 3</div><h2>CONVERT</h2><div class='syn'>CONVERT(value, "BYTES" | "STRING")</div><p>Convert between text and raw bytes.</p><div class='ex'>
DEFBYTES raw
DEFSTR text
raw = CONVERT("abc", "BYTES")
text = CONVERT(raw, "STRING")</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("statements", fixupHelp(helpHead("Statements") + """

<h1>Statements</h1>
<p>Statements are single lines; separate several with a semicolon. A line
ending in <code>...</code> continues on the next line.</p>
<h2>IF / ELSEIF / ELSE</h2><div class='syn'>IF condition THEN
    statements
ELSEIF condition2 THEN
    statements
ELSE
    statements
ENDIF</div><p>Conditional execution. Single-line form: <code>IF x = 1 THEN a = 2 ELSE a = 3</code></p><div class='ex'>
IF score >= 90 THEN
    grade = "A"
ELSEIF score >= 80 THEN
    grade = "B"
ELSE
    grade = "C"
ENDIF</div><h2>FOR / NEXT</h2><div class='syn'>FOR i = start TO end [STEP step]
    statements
NEXT i</div><p>Counting loop. Step may be negative.</p><div class='ex'>
FOR i = 1 TO 10 STEP 2
    PRINT i
NEXT i</div><h2>WHILE / ENDWHILE</h2><div class='syn'>WHILE condition
    statements
ENDWHILE</div><p>Repeat while the condition holds.</p><div class='ex'>
WHILE NOT FILE.EXISTS("flag.txt")
    TIMER.SLEEP(0.2)
ENDWHILE</div><h2>DO / UNTIL</h2><div class='syn'>DO
    statements
UNTIL condition</div><p>Runs the body at least once, then repeats until the condition holds.</p><div class='ex'>
DO
    answer = INPUTBOX("say when")
UNTIL answer <> </div><h2>EXIT</h2><div class='syn'>EXIT FOR | WHILE | DO</div><p>Leave the innermost loop early.</p><div class='ex'>
FOR i = 1 TO 100
    IF found THEN
        EXIT FOR
    ENDIF
NEXT i</div><h2>CONTINUE</h2><div class='syn'>CONTINUE FOR | WHILE | DO</div><p>Skip to the next iteration.</p><div class='ex'>
FOR i = 1 TO 10
    IF i MOD 2 = 0 THEN
        CONTINUE FOR
    ENDIF
    PRINT i
NEXT i</div><h2>SUB</h2><div class='syn'>SUB name(param [AS TYPE], ...)
    statements
ENDSUB</div><p>A callable block; subs return no value. Parameters may be typed; calls are resolved by name (hoisting) so subs can be defined anywhere.</p><div class='ex'>
SUB greet(name AS STRING)
    PRINT "Hello " + name
ENDSUB</div><h2>FUNCTION</h2><div class='syn'>FUNCTION name(params) [AS TYPE]
    statements
    RETURN value
ENDFUNCTION</div><p>Returns a value. Default parameter values and keyword arguments are supported.</p><div class='ex'>
FUNCTION power(base AS NUMBER, exp AS INTEGER = 2) AS NUMBER
    RETURN base ^ exp
ENDFUNCTION
PRINT power(3)          ' 9
PRINT power(2, 10)      ' 1024
PRINT power(exp = 3, base = 2)</div><h2>TRY / CATCH / FINALLY</h2><div class='syn'>TRY
    statements
CATCH KindException AS e
    statements
CATCH Exception
    statements
FINALLY
    statements
ENDTRY</div><p>Error handling. CATCH matches one exception kind or all with <code>Exception</code>. FINALLY always runs. Inside CATCH, the <code>ERR</code> object exposes <code>ERR.TYPE</code>, <code>ERR.MESSAGE</code> and <code>ERR.LINE</code>.</p><div class='ex'>
TRY
    x = 1 / 0
CATCH DivisionByZeroException AS e
    PRINT ERR.TYPE + " at line " + STR$(ERR.LINE)
FINALLY
    PRINT "done"
ENDTRY</div><h2>PRINT</h2><div class='syn'>PRINT expression [; expression]</div><p>Write a line to the console (stdout).</p><div class='ex'>PRINT "total: " + STR$(total)</div><h2>Comments</h2><div class='syn'>' text</div><p>A single quote starts a comment, at end of line too.</p><div class='ex'>DEFINT x  ' trailing comment</div><h2>Line continuation</h2><div class='syn'>expression ...</div><p>End a line with <code>...</code> to continue it on the next line.</p><div class='ex'>
total = 1 + ...
    2 + ...
    3</div><h2>String interpolation</h2><div class='syn'>"...%S%{expression}..."</div><p>Inside a string, <code>%S%{...}</code> evaluates an expression.</p><div class='ex'>PRINT "Hello %S%{name}, you have %S%{COUNT} items"</div><h2>Heredoc (triple-quoted string)</h2><div class='syn'>s = %Q%...several lines...%Q%</div><p>A string spanning multiple lines - handy for SQL and HTML.</p><div class='ex'>
sql = %Q%SELECT *
FROM users
WHERE active = 1%Q%</div><h2>WAIT</h2><div class='syn'>WAIT</div><p>Run the GUI event loop until the app exits. Every GUI program ends with it.</p><div class='ex'>WAIT</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("console", fixupHelp(helpHead("Console input and output") + """

<h1>Console input and output</h1>
<p>These statements work in console runs (no WAIT/GUI). On Windows the
terminal is switched to ANSI mode automatically.</p>
<h2>INPUT</h2><div class='syn'>INPUT [prompt] [,|;] variable [, variable...]</div><p>Read one line from the keyboard. A prompt followed by <code>;</code> gets a question mark appended; with <code>,</code> it is shown as-is (no prompt prints <code>? </code>). Several variables read comma-separated values. Values are converted to the declared type - STRING, INTEGER, NUMBER or BOOLEAN; anything else re-prompts with <code>? Redo from start</code>. Hitting end of input (Ctrl+Z then Enter on Windows, Ctrl+D on Linux) raises an IOException.</p><div class='ex'>
DEFSTR name
DEFINT age
INPUT "Name: ", name
INPUT "Age: "; age
PRINT "Hello " + name + ", age " + STR$(age)</div><h2>CLS</h2><div class='syn'>CLS</div><p>Clear the terminal and home the cursor.</p><div class='ex'>
CLS
PRINT "fresh screen"</div><h2>COLOR</h2><div class='syn'>COLOR [fg] [, bg]</div><p>Console colors. 0-15 use the classic QBasic palette (0 black, 1 blue, 2 green, 3 cyan, 4 red, 5 magenta, 6 brown, 7 light gray, 8-15 the bright versions), 16-255 pick from the xterm-256 palette. Omitted slots keep the current color; bare COLOR restores the terminal default.</p><div class='ex'>
COLOR 14
PRINT "yellow text"
COLOR</div><h2>BEEP</h2><div class='syn'>BEEP</div><p>A short console beep (also used when a runtime error is reported).</p><div class='ex'>BEEP</div><h2>SOUND</h2><div class='syn'>SOUND freq [, ticks]</div><p>Play a tone of the given frequency in Hz for the given number of clock ticks (~18.2 per second, like QBasic). SOUND 0 pauses.</p><div class='ex'>SOUND 440, 9</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("oop", fixupHelp(helpHead("Classes and modules") + """

<h1>Classes and modules</h1>
<h2>CLASS</h2><div class='syn'>CLASS Name
    DEFSTR field
    DEFINT field2
    CONST VALUE = 1

    SUB init(args)
        ME.field = args
    ENDSUB

    FUNCTION method() AS TYPE
        RETURN ME.field
    ENDFUNCTION
ENDCLASS</div><p>Defines a type with fields, constants and methods. <code>init</code> is the constructor.</p><div class='ex'>
CLASS Invoice
    DEFSTR customer
    DEFNUM amount

    SUB init(customer, amount)
        ME.customer = customer
        ME.amount = amount
    ENDSUB

    FUNCTION total() AS NUMBER
        RETURN ME.amount * 1.2
    ENDFUNCTION
ENDCLASS</div><h2>NEW</h2><div class='syn'>SET obj = NEW Name(args...)</div><p>Create an instance; calls init.</p><div class='ex'>
DEFOBJ inv
inv = NEW Invoice("Acme", 100)
PRINT inv.total()</div><h2>ME</h2><div class='syn'>ME.field / ME.method(...)</div><p>Inside a method, the current instance.</p><div class='ex'>ME.amount = 0</div><h2>EXTENDS</h2><div class='syn'>CLASS Child EXTENDS Parent</div><p>Inheritance. Override methods; call the parent's with <code>Parent.method(ME)</code>.</p><div class='ex'>
CLASS Customer EXTENDS Invoice
    FUNCTION total() AS NUMBER
        RETURN Invoice.total(ME) * 0.9
    ENDFUNCTION
ENDCLASS</div><h2>MODULE</h2><div class='syn'>MODULE Name
    CONST K = v

    FUNCTION f(...) [AS TYPE]
    ENDFUNCTION

    SUB s(...)
    ENDSUB
ENDMODULE</div><p>A namespace of functions, subs and constants. Members are called with dot syntax; the module has its own scope. Command form works for subs: <code>NAME.subname</code>.</p><div class='ex'>
MODULE Geometry
    CONST TAU = 6.283185

    FUNCTION circumference(r AS NUMBER) AS NUMBER
        RETURN TAU * r
    ENDFUNCTION
ENDMODULE
PRINT Geometry.circumference(2)</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("strfun", fixupHelp(helpHead("String functions") + """

<h1>String functions</h1>
<h2>STRLEN</h2><div class='syn'>STRLEN(s)</div><p>Length of a string.</p><div class='ex'>PRINT STRLEN("hello")   ' 5</div><h2>LEFT$</h2><div class='syn'>LEFT$(s, n)</div><p>First n characters.</p><div class='ex'>PRINT LEFT$("hello", 2)  ' he</div><h2>RIGHT$</h2><div class='syn'>RIGHT$(s, n)</div><p>Last n characters.</p><div class='ex'>PRINT RIGHT$("hello", 2) ' lo</div><h2>MID$</h2><div class='syn'>MID$(s, start [, length])</div><p>Substring from start (0-based); without length, to the end.</p><div class='ex'>PRINT MID$("hello", 1, 3) ' ell</div><h2>UPPER$ / LOWER$</h2><div class='syn'>UPPER$(s) / LOWER$(s)</div><p>Change case.</p><div class='ex'>PRINT UPPER$("abc")  ' ABC</div><h2>TRIM$</h2><div class='syn'>TRIM$(s)</div><p>Strip whitespace from both ends.</p><div class='ex'>PRINT TRIM$("  hi  ")</div><h2>REPLACE$</h2><div class='syn'>REPLACE$(s, old, new)</div><p>Replace every occurrence.</p><div class='ex'>PRINT REPLACE$("a-b", "-", "+") ' a+b</div><h2>SPLIT$</h2><div class='syn'>SPLIT$(s, sep)</div><p>Split into a LIST.</p><div class='ex'>SPLIT$("a,b,c", ",")[1]  ' "b"</div><h2>JOIN$</h2><div class='syn'>JOIN$(list, sep)</div><p>Join a LIST into a string.</p><div class='ex'>PRINT JOIN$(SPLIT$("a,b", ","), "-") ' a-b</div><h2>CHR$</h2><div class='syn'>CHR$(code)</div><p>Character from a character code.</p><div class='ex'>PRINT CHR$(65)  ' A</div><h2>INSTR</h2><div class='syn'>INSTR([start,] hay, needle)</div><p>Position of needle in hay (0-based), or -1 when missing.</p><div class='ex'>PRINT INSTR("hello world", "world") ' 6</div><h2>STR$</h2><div class='syn'>STR$(value)</div><p>Convert any value to its string form.</p><div class='ex'>PRINT "n=" + STR$(42)</div><h2>VAL</h2><div class='syn'>VAL(text)</div><p>Parse a string into a number.</p><div class='ex'>PRINT VAL("2.5") + 1  ' 3.5</div><h2>STRING module</h2><div class='syn'>STRING.FUNC(...)</div><p>Aliases for the builtins plus extras: REPEAT, REVERSE, FORMAT, LEN, LEFT, RIGHT, MID, UPPER, LOWER, TRIM, REPLACE, SPLIT, JOIN, INSTR, CHAR, FROMNUMBER, TONUMBER.</p><div class='ex'>
PRINT STRING.REPEAT("ab", 3)     ' ababab
PRINT STRING.REVERSE("abc")      ' cba
PRINT STRING.FORMAT("x={0}", 1)  ' x=1</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("mathfun", fixupHelp(helpHead("Math functions") + """

<h1>Math functions</h1>
<h2>ABS</h2><div class='syn'>ABS(x)</div><p>Absolute value.</p><div class='ex'>PRINT ABS(-2.5)  ' 2.5</div><h2>SGN</h2><div class='syn'>SGN(x)</div><p>-1, 0 or 1.</p><div class='ex'>PRINT SGN(-9)  ' -1</div><h2>INT</h2><div class='syn'>INT(x)</div><p>Floor.</p><div class='ex'>PRINT INT(3.9)  ' 3</div><h2>SQR</h2><div class='syn'>SQR(x)</div><p>Square root.</p><div class='ex'>PRINT SQR(16)  ' 4</div><h2>MIN / MAX</h2><div class='syn'>MIN(a, b, ...) / MAX(a, b, ...)</div><p>Smallest / largest of any number of arguments.</p><div class='ex'>PRINT MAX(1, 5, 3)  ' 5</div><h2>SIN / COS / TAN</h2><div class='syn'>SIN(x) / COS(x) / TAN(x)</div><p>Trigonometry, radians.</p><div class='ex'>PRINT COS(0)  ' 1</div><h2>LN / LOG / EXP</h2><div class='syn'>LN(x) / LOG(x) / EXP(x)</div><p>Natural log, log base 10, e to the power.</p><div class='ex'>PRINT LOG(100)  ' 2</div><h2>RND</h2><div class='syn'>RND() / RND(n)</div><p>Random NUMBER in [0,1) or [0,n).</p><div class='ex'>PRINT RND(6)  ' 0 .. 5.99</div><h2>PI / E</h2><div class='syn'>PI / E</div><p>Constants.</p><div class='ex'>PRINT PI</div><h2>MATH module</h2><div class='syn'>MATH.POW(b, e), MATH.HYPOT(a, b), MATH.RANDOM(lo, hi)</div><p>Extra math helpers.</p><div class='ex'>PRINT MATH.HYPOT(3, 4)  ' 5</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("dates", fixupHelp(helpHead("Date and time") + """

<h1>Date and time</h1>
<h2>DATE / TIME / DATETIME</h2><div class='syn'>DATE(y, m, d) / TIME(h, m, s) / DATETIME(y, m, d, h, m, s)</div><p>Construct date/time values.</p><div class='ex'>due = DATE(2025, 6, 15)</div><h2>NOW / TODAY</h2><div class='syn'>NOW() / TODAY()</div><p>Current DATETIME / DATE.</p><div class='ex'>PRINT FORMATDATE(TODAY(), "%Y-%m-%d")</div><h2>DATEADD / DATEDIFF</h2><div class='syn'>DATEADD(unit, n, d) / DATEDIFF(unit, a, b)</div><p>Add or compare dates; units: day, month, year.</p><div class='ex'>later = DATEADD("month", 1, due)</div><h2>FORMATDATE / FORMATTIME</h2><div class='syn'>FORMATDATE(d, fmt) / FORMATTIME(t, fmt)</div><p>Render with a format (strftime-style: %Y %m %d %H %M %S).</p><div class='ex'>PRINT FORMATDATE(due, "%d/%m/%Y")</div><h2>DATE.PARSE / DATE.MAKE</h2><div class='syn'>DATE.PARSE(text, fmt) / DATE.MAKE(y, m, d)</div><p>Parse or build a DATE.</p><div class='ex'>d = DATE.PARSE("15/06/2025", "%d/%m/%Y")</div><h2>TIME.MAKE / TIME.FORMAT</h2><div class='syn'>TIME.MAKE(h, m, s) / TIME.FORMAT(t, fmt)</div><p>Build or render a TIME.</p><div class='ex'>PRINT TIME.FORMAT(TIME.NOW, "%H:%M")</div><h2>TIMER module</h2><div class='syn'>TIMER.MILLIS(), TIMER.SECONDS, TIMER.SLEEP(secs)</div><p>Wall-clock helpers; SLEEP pauses the current thread.</p><div class='ex'>TIMER.SLEEP(0.5)</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("files", fixupHelp(helpHead("Files and directories") + """

<h1>Files and directories</h1>
<h2>FILE.WRITE / FILE.READ</h2><div class='syn'>FILE.WRITE path, text / FILE.READ(path)</div><p>Write or read a whole text file.</p><div class='ex'>FILE.WRITE "note.txt", "hello"
PRINT FILE.READ("note.txt")</div><h2>FILE.APPEND</h2><div class='syn'>FILE.APPEND path, text</div><p>Append to a file.</p><div class='ex'>FILE.APPEND "log.txt", CHR$(10) + "more"</div><h2>FILE.EXISTS / FILE.SIZE</h2><div class='syn'>FILE.EXISTS(path) / FILE.SIZE(path)</div><p>Existence check and byte size.</p><div class='ex'>PRINT FILE.SIZE("note.txt")</div><h2>FILE.NAME / FILE.EXTENSION</h2><div class='syn'>FILE.NAME(path) / FILE.EXTENSION(path)</div><p>Filename or extension part.</p><div class='ex'>PRINT FILE.NAME("/a/b/c.txt")  ' c.txt</div><h2>FILE.COPY / FILE.MOVE / FILE.DELETE</h2><div class='syn'>FILE.COPY src, dst / FILE.MOVE src, dst / FILE.DELETE path</div><p>Copy, move or delete a file.</p><div class='ex'>FILE.COPY "a.txt", "b.txt"</div><h2>FILE.WRITEBYTES / FILE.READBYTES</h2><div class='syn'>FILE.WRITEBYTES path, bytes / FILE.READBYTES(path)</div><p>Binary files via DEFBYTES values.</p><div class='ex'>FILE.WRITEBYTES "b.bin", CONVERT("ABC", "BYTES")</div><h2>FILE.LINES</h2><div class='syn'>FILE.LINES(path)</div><p>The file as a LIST of lines.</p><div class='ex'>PRINT FILE.LINES("note.txt").COUNT()</div><h2>OPENFILE / WRITEFILE / READLINE / EOF / CLOSEFILE</h2><div class='syn'>OPENFILE fh, path, "WRITE" | "READ"
WRITEFILE fh, text
line = fh.READLINE()
fh.EOF()
fh.READ()
fh.CLOSE()</div><p>Handle-based access; READLINE consumes lines until EOF.</p><div class='ex'>
OPENFILE fh, "lines.txt", "WRITE"
WRITEFILE fh, "one\\ntwo\\n"
CLOSEFILE fh
OPENFILE fh, "lines.txt", "READ"
WHILE NOT fh.EOF()
    PRINT fh.READLINE()
ENDWHILE
CLOSEFILE fh</div><h2>DIR module</h2><div class='syn'>DIR.CREATE, DIR.EXISTS, DIR.DELETE, DIR.LIST, DIR.CURRENT</div><p>Directory management; DIR.LIST returns the entries.</p><div class='ex'>
DIR.CREATE "out"
PRINT DIR.LIST("out").COUNT()
PRINT DIR.CURRENT()</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("jsoncsv", fixupHelp(helpHead("JSON and CSV") + """

<h1>JSON and CSV</h1>
<h2>JSON.PARSE</h2><div class='syn'>JSON.PARSE(text)</div><p>Parse JSON into DICTs, LISTs and values.</p><div class='ex'>d = JSON.PARSE("{\\"a\\": 1}")</div><h2>JSON.STRINGIFY</h2><div class='syn'>JSON.STRINGIFY(value)</div><p>Serialize any value to JSON text.</p><div class='ex'>PRINT JSON.STRINGIFY([1, 2])</div><h2>CSV.READ / CSV.WRITE</h2><div class='syn'>CSV.READ(path) / CSV.WRITE path, rows</div><p>Read/write CSV as a LIST of row LISTs.</p><div class='ex'>CSV.WRITE "p.csv", [["name"], ["Ada"]]</div><h2>CSV.READDICT</h2><div class='syn'>CSV.READDICT(path)</div><p>Rows as DICTs keyed by the header row.</p><div class='ex'>people = CSV.READDICT("p.csv")
PRINT people[0]["name"]</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("ziplog", fixupHelp(helpHead("ZIP and LOG") + """

<h1>ZIP archives and logging</h1>
<h2>ZIP.CREATE / ZIP.ADD</h2><div class='syn'>ZIP.CREATE zip, file / ZIP.ADD zip, file</div><p>Create an archive and add files to it.</p><div class='ex'>
ZIP.CREATE "arch.zip", "a.txt"
ZIP.ADD "arch.zip", "b.txt"</div><h2>ZIP.LIST / ZIP.EXTRACT</h2><div class='syn'>ZIP.LIST(zip) / ZIP.EXTRACT zip, folder</div><p>List contents or extract everything.</p><div class='ex'>
PRINT ZIP.LIST("arch.zip").COUNT()
ZIP.EXTRACT "arch.zip", "out"</div><h2>LOG.SETFILE / LOG.SETLEVEL</h2><div class='syn'>LOG.SETFILE path / LOG.SETLEVEL "DEBUG|INFO|WARN|ERROR"</div><p>Send log lines to a file and set the minimum level.</p><div class='ex'>LOG.SETFILE "app.log"
LOG.SETLEVEL "WARN"</div><h2>LOG.DEBUG / INFO / WARN / ERROR</h2><div class='syn'>LOG.WARN text, ...</div><p>Write a timestamped log line (also to the console).</p><div class='ex'>LOG.ERROR "disk full"</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("db", fixupHelp(helpHead("Database (DB)") + """

<h1>Database - SQLite</h1>
<h2>DB.OPEN</h2><div class='syn'>db = DB.OPEN(path)</div><p>Open (or create) a SQLite database; ":memory:" for a private one.</p><div class='ex'>db = DB.OPEN("app.db")</div><h2>DB.EXEC / db.EXECUTE</h2><div class='syn'>DB.EXEC db, sql [, params] / db.EXECUTE(sql, params)</div><p>Run a statement; parameters (?) are the safe way to pass values - they cannot be used for SQL injection.</p><div class='ex'>n = db.EXECUTE("INSERT INTO t VALUES (?)", name)</div><h2>db.QUERY</h2><div class='syn'>db.QUERY(sql [, params])</div><p>Run a SELECT; returns a LIST of row DICTs.</p><div class='ex'>
rows = db.QUERY("SELECT * FROM t WHERE age > ?", 18)
PRINT rows[0]["name"]</div><h2>Transactions</h2><div class='syn'>DB.BEGIN db / DB.COMMIT db / DB.ROLLBACK db</div><p>Group changes so they succeed or fail together.</p><div class='ex'>
DB.BEGIN db
DB.EXEC db, "INSERT INTO t VALUES (1)"
DB.COMMIT db</div><h2>DB.EXECMANY</h2><div class='syn'>DB.EXECMANY db, sql, rows</div><p>Insert many rows in one call.</p><div class='ex'>DB.EXECMANY db, "INSERT INTO t VALUES (?)", rows</div><h2>DB.LASTID</h2><div class='syn'>DB.LASTID(db)</div><p>The id the last INSERT generated.</p><div class='ex'>PRINT DB.LASTID(db)</div><h2>DB.MIGRATE</h2><div class='syn'>DB.MIGRATE(db, appName, version, sql)</div><p>Versioned schema migrations; each version applies once.</p><div class='ex'>DB.MIGRATE(db, "myapp", 1, "CREATE TABLE meta (k TEXT)")</div><h2>db.CLOSE</h2><div class='syn'>db.CLOSE()</div><p>Close the database (a FINALLY block is a good place).</p><div class='ex'>db.CLOSE()</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("http", fixupHelp(helpHead("HTTP") + """

<h1>HTTP</h1>
<h2>HTTP.GET / POST / PUT / PATCH / DELETE</h2><div class='syn'>HTTP.GET(url) / HTTP.POST(url, body [, options])</div><p>Simple requests returning the response body.</p><div class='ex'>body = HTTP.GET("https://example.com")</div><h2>HTTP.REQUEST</h2><div class='syn'>HTTP.REQUEST(method, url [, options])</div><p>Full response: a DICT with status, headers, cookies, body and url. Options: TIMEOUT (seconds), HEADERS (DICT), BODY.</p><div class='ex'>
r = HTTP.REQUEST("GET", "https://api.example.com", {"TIMEOUT": 10})
PRINT r["status"]</div><h2>HTTP.DOWNLOAD</h2><div class='syn'>HTTP.DOWNLOAD(url, path [, options])</div><p>Stream a response to a file; returns bytes written.</p><div class='ex'>HTTP.DOWNLOAD "https://example.com/f.zip", "f.zip"</div><h2>HTTP.STREAM</h2><div class='syn'>HTTP.STREAM(url, "chunkHandler" [, options])</div><p>Stream a GET in 64 KiB chunks; calls your SUB with (chunk, bytesSoFar, totalBytes). Run it inside a TASK for large downloads.</p><div class='ex'>
SUB onChunk(c AS STRING, soFar AS INTEGER, total AS INTEGER)
    PRINT soFar
ENDSUB
HTTP.STREAM "https://example.com/big", "onChunk"</div><h2>Errors</h2><div class='syn'>HttpException</div><p>Network failures and non-2xx responses raise HttpException - wrap calls in TRY when the network may be down.</p><div class='ex'>
TRY
    body = HTTP.GET("https://example.com")
CATCH HttpException
    body = ""
ENDTRY</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("ws", fixupHelp(helpHead("WebSockets") + """

<h1>WebSockets (WSOCKET)</h1>
<p>Real-time connections to ws:// and wss:// endpoints. Poll with RECV
or use event-driven ON.</p>
<h2>WSOCKET.OPEN</h2><div class='syn'>WSOCKET.OPEN name, "ws://host/path"</div><p>Connect; raises ConnectionException when the handshake fails.</p><div class='ex'>WSOCKET.OPEN "chat", "ws://127.0.0.1:8080/feed"</div><h2>WSOCKET.SEND</h2><div class='syn'>WSOCKET.SEND name, text</div><p>Send a text message.</p><div class='ex'>WSOCKET.SEND "chat", "hello"</div><h2>WSOCKET.RECV</h2><div class='syn'>WSOCKET.RECV(name [, timeoutSecs])</div><p>Next message as a STRING, NULL on timeout, ConnectionException when the connection closes.</p><div class='ex'>
msg = WSOCKET.RECV("chat", 5)
IF NOT ISNULL(msg) THEN
    PRINT msg
ENDIF</div><h2>WSOCKET.OPENED / CLOSE / COUNT</h2><div class='syn'>WSOCKET.OPENED(name) / WSOCKET.CLOSE name / WSOCKET.COUNT()</div><p>State checks and disconnect.</p><div class='ex'>WSOCKET.CLOSE "chat"</div><h2>WSOCKET.ON (event-driven)</h2><div class='syn'>WSOCKET.ON name, "reader"</div><p>A background reader delivers MESSAGE, CLOSED and ERROR events on the main thread - handlers may update the GUI directly.</p><div class='ex'>
SUBID "chat" ON MESSAGE
    LISTBOX.ADD "lbLog", EVENT.VALUE
ENDSUB
WSOCKET.ON "chat", "reader"</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("tasks", fixupHelp(helpHead("Background tasks") + """

<h1>Background tasks - TASK and AWAIT</h1>
<p>Run a SUB or FUNCTION on a worker thread so long work never freezes
the GUI. <b>The one rule:</b> worker threads must not touch the GUI -
return the result and update widgets in the main thread.</p>
<h2>TASK.RUN</h2><div class='syn'>TASK.RUN "taskId", "subOrFunction" [, args...]</div><p>Start a background task with arguments.</p><div class='ex'>TASK.RUN "fetch", "fetchTotal", 7</div><h2>AWAIT</h2><div class='syn'>result = AWAIT(taskId [, timeoutSecs])</div><p>Block until the task ends and return its result; task failures raise JobException.</p><div class='ex'>
DEFSTR summary
summary = AWAIT("fetch")</div><h2>TASK.YIELD</h2><div class='syn'>TASK.YIELD</div><p>Cooperative checkpoint inside the worker - where cancellation takes effect. Call it regularly in long loops.</p><div class='ex'>
FOR i = 1 TO 1000000
    TASK.YIELD
NEXT i</div><h2>TASK.RESULT / ERROR / DONE / RUNNING</h2><div class='syn'>TASK.RESULT(id) / TASK.ERROR(id) / TASK.DONE(id) / TASK.RUNNING(id)</div><p>Poll task state: the result, the error text (NULL when none), and the done/running flags.</p><div class='ex'>
WHILE TASK.RUNNING("scan")
    TIMER.SLEEP(0.1)
ENDWHILE
PRINT TASK.RESULT("scan")</div><h2>TASK.CANCEL / CANCELLED</h2><div class='syn'>TASK.CANCEL id / TASK.CANCELLED(id)</div><p>Ask a task to stop (takes effect at its next TASK.YIELD).</p><div class='ex'>TASK.CANCEL "scan"</div><h2>TASK.ON and completion events</h2><div class='syn'>SUBID "taskId" ON DONE ... ENDSUB</div><p>DONE and ERROR handlers fire on the main thread with the result or error in EVENT.VALUE - safe for GUI updates.</p><div class='ex'>
SUBID "fetch" ON DONE
    SETTEXT "lblStatus", "done: " + EVENT.VALUE
ENDSUB</div><h2>TASK.WAIT / COUNT</h2><div class='syn'>TASK.WAIT(id [, secs]) / TASK.COUNT()</div><p>Wait for a task to finish; number of tasks.</p><div class='ex'>TASK.WAIT "scan", 10</div><h2>JOBS (alias)</h2><div class='syn'>JOBS.SPAWN name, sub / JOBS.WAIT / JOBS.RESULT / JOBS.ERROR</div><p>The older parameterless API, still supported.</p><div class='ex'>JOBS.SPAWN "work1", "doWork"</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("process", fixupHelp(helpHead("Process, ENV, ARGS") + """

<h1>Processes, environment and program arguments</h1>
<h2>PROCESS.OUTPUT</h2><div class='syn'>PROCESS.OUTPUT(cmd, args...)</div><p>Run a command and capture its stdout (up to 120s).</p><div class='ex'>out = PROCESS.OUTPUT("git", "status")</div><h2>PROCESS.RUN / PROCESS.START</h2><div class='syn'>PROCESS.RUN(cmd, ...) / job = PROCESS.START(cmd, ...)</div><p>RUN waits and returns the exit code; START returns immediately with a job id.</p><div class='ex'>job = PROCESS.START("notepad", "notes.txt")</div><h2>PROCESS.DONE / READLINE / RESULT</h2><div class='syn'>PROCESS.DONE(job) / PROCESS.READLINE(job) / PROCESS.RESULT(job)</div><p>Track a START job: DONE polls completion, READLINE returns the next output line (NULL when none pending) - ideal for streaming a child's output live - RESULT returns the full output.</p><div class='ex'>
line = PROCESS.READLINE(job)
WHILE NOT ISNULL(line)
    PRINT line
    line = PROCESS.READLINE(job)
ENDWHILE</div><h2>ENV</h2><div class='syn'>ENV.OS, ENV.HOME, ENV.CWD, ENV.TEMP, ENV.ARCH, ENV.EXEDIR, ENV.SETVAR, ENV.GETVAR</div><p>Platform info and environment variables.</p><div class='ex'>ENV.SETVAR "MODE", "demo"
PRINT ENV.GETVAR("MODE")</div><h2>ARGS / KWARGS</h2><div class='syn'>ARGS.SCRIPT, ARGS.COUNT, ARGS.GET(i), KWARGS.COUNT, KWARGS.GET(i)</div><p>Command-line arguments: SCRIPT is the program path; the rest are positional ARGS, then named KWARGS.</p><div class='ex'>PRINT ARGS.GET(1)</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("config", fixupHelp(helpHead("CONFIG and PASSWORD") + """

<h1>Settings and password strength</h1>
<h2>CONFIG.USE</h2><div class='syn'>CONFIG.USE "appName"</div><p>Select the per-user settings store (a JSON file in the user profile).</p><div class='ex'>CONFIG.USE "myapp"</div><h2>CONFIG.SET / GET</h2><div class='syn'>CONFIG.SET key, value / CONFIG.GET(key [, default])</div><p>Persist typed values (strings, numbers, booleans).</p><div class='ex'>CONFIG.SET "volume", 80
PRINT CONFIG.GET("volume", 50)</div><h2>CONFIG.HAS / DELETE</h2><div class='syn'>CONFIG.HAS(key) / CONFIG.DELETE key</div><p>Existence check and removal.</p><div class='ex'>CONFIG.DELETE "volume"</div><h2>PASSWORD.STRENGTH / LABEL</h2><div class='syn'>PASSWORD.STRENGTH(pw) / PASSWORD.LABEL(pw)</div><p>Score 0-100 and a label from VERY WEAK to VERY STRONG.</p><div class='ex'>PRINT PASSWORD.LABEL("abc")  ' VERY WEAK</div><h2>PASSWORD.VALID</h2><div class='syn'>PASSWORD.VALID(pw, minLength)</div><p>TRUE when long enough and mixing character classes.</p><div class='ex'>IF PASSWORD.VALID(pw, 8) THEN ...</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("print", fixupHelp(helpHead("Printing - reports and PDF") + """

<h1>PRINT module - reports and PDF export</h1>
<p>Note: the <code>PRINT</code> statement writes to the console; the
<code>PRINT.*</code> module builds printable report pages.</p>
<h2>PRINT.TEXT / PRINT.PAGEBREAK</h2><div class='syn'>PRINT.TEXT text / PRINT.PAGEBREAK</div><p>Accumulate lines on report pages.</p><div class='ex'>
PRINT.TEXT "Quarterly report"
PRINT.PAGEBREAK</div><h2>PRINT.PDFSAVE</h2><div class='syn'>pages = PRINT.PDFSAVE(path, title)</div><p>Write the buffer to a PDF; returns the page count.</p><div class='ex'>pages = PRINT.PDFSAVE("report.pdf", "Report")</div><h2>PRINT.CLEAR</h2><div class='syn'>PRINT.CLEAR</div><p>Empty the report buffer.</p><div class='ex'>PRINT.CLEAR</div><h2>PRINT.DIALOG / PREVIEW / SETUP</h2><div class='syn'>PRINT.DIALOG / PRINT.PREVIEW / PRINT.SETUP</div><p>Platform print dialogs (need a GUI; they block until dismissed).</p><div class='ex'>PRINT.PREVIEW</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("guiwin", fixupHelp(helpHead("GUI: windows") + """

<h1>GUI: windows</h1>
<h2>WIN</h2><div class='syn'>WIN "name" width height "title"</div><p>Create a window. Coordinates are logical pixels - DPI scaling is automatic.</p><div class='ex'>WIN "mainWindow" 600 400 "My App"</div><h2>Window commands</h2><div class='syn'>SETWINCAPTION, SETWINSIZE, SETWINPOSITION, CENTERWIN, SETWINMINSIZE</div><p>Adjust windows by name.</p><div class='ex'>SETWINCAPTION "mainWindow", "Edited - " + file</div><h2>SHOWWIN / HIDEWIN</h2><div class='syn'>SHOWWIN name / HIDEWIN name</div><p>Visibility; GETWINVISIBLE(name) reads it back.</p><div class='ex'>SHOWWIN "mainWindow"</div><h2>MAXIMIZEWIN / MINIMIZEWIN / RESTOREWIN</h2><div class='syn'>MAXIMIZEWIN name / ...</div><p>Window state.</p><div class='ex'>MAXIMIZEWIN "mainWindow"</div><h2>SETWINRESIZABLE / SETWINMINSIZE</h2><div class='syn'>SETWINRESIZABLE name, BOOL / SETWINMINSIZE name, w, h</div><p>Resize behaviour.</p><div class='ex'>SETWINRESIZABLE "mainWindow", TRUE</div><h2>SETWINMODAL / CLOSEWIN</h2><div class='syn'>SETWINMODAL name / CLOSEWIN name</div><p>Modal windows disable the other windows until closed; CLOSEWIN closes one.</p><div class='ex'>CLOSEWIN "findWin"</div><h2>SETWINONTOP / SETWINICON / SETWINDROP</h2><div class='syn'>SETWINONTOP name, BOOL / SETWINICON name, iconFile / SETWINDROP name, truthy</div><p>Always-on-top, the window icon, and file drag &amp; drop. Dropped files fire the DROPFILES event on the window (EVENT.VALUE holds the path); bind it with SUBID "mainWindow" ON DROPFILES.</p><div class='ex'>SETWINDROP "mainWindow", TRUE\nSUBID "mainWindow" ON DROPFILES\n  PRINT "dropped: " + EVENT.VALUE\nENDSUB</div><h2>APP</h2><div class='syn'>APP.TITLE text / APP.VERSION / APP.EXIT / APP.SETICON file</div><p>Application-level settings; APP.EXIT ends the program.</p><div class='ex'>APP.TITLE "My Application"</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("guictrl", fixupHelp(helpHead("GUI: controls") + """

<h1>GUI: controls - creating and addressing</h1>
<h2>WCONTROL</h2><div class='syn'>WCONTROL type x y width height name parent</div><p>Create a control. The order after the geometry is fixed: the widget's unique name first, then the parent - which is also the owner: 0 means the most recent window, or name a window, panel, layout container or tab page ("tc.tab0").</p><div class='ex'>WCONTROL wButton 20 20 120 32 "btnSave" 0</div><h2>Parents and containers</h2><div class='syn'>parent = window | panel | wHbox | wVbox | "tcMain.tab0"</div><p>Any container can host children; naming the parent pins the control to that window even when several exist.</p><div class='ex'>WCONTROL wEditbox 0 0 0 0 "txtName" "row1"</div><h2>Addressing</h2><div class='syn'>Every control is addressed by name</div><p>Commands take the control's unique name; there are no numeric ids.</p><div class='ex'>SETTEXT "btnSave", "Save now"</div><h2>SETCONTROLPROP / GETCONTROLPROP</h2><div class='syn'>SETCONTROLPROP name, prop, value / GETCONTROLPROP(name, prop)</div><p>Properties: TEXT, BGCOLOR/BG, FGCOLOR/FG, FONT, CHECKED, VALUE, MIN, MAX, ITEMS, IMAGE, URL, PLACEHOLDER, READONLY, MASK, FORMAT, FLEX, SPACING, PULSE.</p><div class='ex'>
SETCONTROLPROP "btnSave", "BGCOLOR", "#3366CC"
SETCONTROLPROP "sld", "VALUE", 60</div><h2>Generic commands</h2><div class='syn'>SETTEXT, CLEARTEXT, APPENDTEXT, SHOWCONTROL, HIDECONTROL, ENABLECONTROL, DISABLECONTROL, SETCONTROLXY, SETCONTROLSIZE, SETFOCUS, DESTROYCONTROL, SETTOOLTIP, SETDOCK, SETANCHOR, SETCONTEXTMENU</div><p>Work on every control type.</p><div class='ex'>
SETTEXT "lbl", "Ready"
DISABLECONTROL "btnSave"</div><h2>Generic functions</h2><div class='syn'>GETTEXT(name), GETCONTROLVISIBLE(name), GETCONTROLENABLED(name), GETCONTROLWIDTH(name), GETCONTROLHEIGHT(name)</div><p>Read back control state.</p><div class='ex'>PRINT GETTEXT("txtName")</div><h2>Docking and layout</h2><div class='syn'>SETDOCK name, TOP|BOTTOM|LEFT|RIGHT|FILL|NONE / SETANCHOR name, ...</div><p>Position without absolute coordinates; docks are allocated in creation order on every resize.</p><div class='ex'>SETDOCK "txtLog", "FILL"</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("guiinput", fixupHelp(helpHead("GUI: input widgets") + """

<h1>GUI: input widgets</h1>
<h2>wButton</h2><div class='syn'>WCONTROL wButton x y w h "name" parent</div><p>Click me. Event: CLICK.</p><div class='ex'>
WCONTROL wButton 0 0 0 0 "btnGo" "row1"
SUBID "btnGo" ON CLICK
    PRINT "clicked"
ENDSUB</div><h2>wStatic</h2><div class='syn'>WCONTROL wStatic ...</div><p>A label (also the wStaticbox group box for framed groups).</p><div class='ex'>SETTEXT "lblStatus", "Ready"</div><h2>wEditbox / wEditarea</h2><div class='syn'>single-line / multi-line text input</div><p>SETTEXT / GETTEXT; APPENDTEXT for logs; PLACEHOLDER hint. Events: CHANGE.</p><div class='ex'>
WCONTROL wEditbox 0 0 0 0 "txtName" "row1"
SETCONTROLPROP "txtName", "PLACEHOLDER", "type here"</div><h2>wCheckbox / wRadiobutton / wToggle</h2><div class='syn'>CHECKED property, CHANGE event</div><p>Boolean inputs.</p><div class='ex'>
SETCONTROLPROP "chkAgree", "CHECKED", TRUE
PRINT GETCONTROLPROP("chkAgree", "CHECKED")</div><h2>wSlider</h2><div class='syn'>wSlider with MIN, MAX, VALUE</div><p>Dragging fires CHANGE with the value.</p><div class='ex'>SETCONTROLPROP "sld", "MAX", 100</div><h2>wProgressbar</h2><div class='syn'>wProgressbar with VALUE, MIN, MAX, PULSE</div><p>Show progress; PULSE 1 for busy-indeterminate.</p><div class='ex'>SETCONTROLPROP "pb", "VALUE", 40</div><h2>wSpinner</h2><div class='syn'>wSpinner with MIN, MAX, VALUE</div><p>Numeric up-down.</p><div class='ex'>SETCONTROLPROP "spn", "VALUE", 7</div><h2>wCombobox</h2><div class='syn'>COMBO.ADD / COMBO.SELECT / COMBO.CLEAR</div><p>Dropdown selection; GETTEXT reads the selection.</p><div class='ex'>COMBO.ADD "cmb", "Apple"</div><h2>wListbox</h2><div class='syn'>LISTBOX.ADD / INSERT / REMOVE / SELECT / CLEAR / GETSELECTED</div><p>Single-select list; events SELECT and DOUBLECLICK.</p><div class='ex'>LISTBOX.ADD "lb", "Red"</div><h2>wPassword</h2><div class='syn'>wPassword with GETTEXT</div><p>Password entry (characters masked).</p><div class='ex'>SETTEXT "pwd", "secret"</div><h2>wMasked</h2><div class='syn'>SETCONTROLPROP "msk", "MASK", "###-##"</div><p>Input with a mask: # digit, A letter, any other char literal.</p><div class='ex'>SETCONTROLPROP "msk", "MASK", "####-##-##"</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("guipick", fixupHelp(helpHead("GUI: pickers and viewers") + """

<h1>GUI: pickers, viewers and rich content</h1>
<h2>wDatepicker</h2><div class='syn'>wDatepicker with FORMAT</div><p>Native drop-down date picker. String API in the configured FORMAT: YYYY, MM, DD once each with - / . or space separators. Default YYYY-MM-DD. CHANGE fires with the new value.</p><div class='ex'>
SETCONTROLPROP "dpDue", "FORMAT", "DD-MM-YYYY"
SETTEXT "dpDue", "25-12-2025"
PRINT GETCONTROLPROP("dpDue", "VALUE")</div><h2>wTimepicker</h2><div class='syn'>wTimepicker</div><p>Native time picker; strings HH:MM or HH:MM:SS. Event CHANGE.</p><div class='ex'>SETTEXT "tpWhen", "08:30:00"</div><h2>wCalendar</h2><div class='syn'>wCalendar with VALUE</div><p>Always-visible month calendar; VALUE is YYYY-MM-DD.</p><div class='ex'>SETCONTROLPROP "cal", "VALUE", "2025-06-15"</div><h2>wColorPicker / wFilePicker</h2><div class='syn'>colour chooser button / file chooser button</div><p>Open native dialogs on click; read with GETCONTROLPROP ... VALUE.</p><div class='ex'>WCONTROL wColorPicker 0 0 0 0 "cp" "col"</div><h2>wHyperlink</h2><div class='syn'>wHyperlink with URL</div><p>Clickable link.</p><div class='ex'>SETCONTROLPROP "lnk", "URL", "https://example.com"</div><h2>wImage</h2><div class='syn'>wImage with IMAGE property</div><p>Shows a picture file.</p><div class='ex'>SETCONTROLPROP "img", "IMAGE", "logo.png"</div><h2>wMarkdown</h2><div class='syn'>SETTEXT renders markdown</div><p>Renders markdown text (headings, bold, lists, code).</p><div class='ex'>SETTEXT "md", "# Title\\nsome **bold**"</div><h2>wRichedit</h2><div class='syn'>RICH.BOLD / ITALIC / UNDERLINE / FONTSIZE</div><p>Formatted text editor; styles apply to the selection.</p><div class='ex'>RICH.BOLD "rte"</div><h2>wCanvas</h2><div class='syn'>FILLCOLOR, PSET, LINE, RECT, CIRCLE, ELLIPSE, LOADIMAGE, SHOWIMAGE, SAVEBITMAP</div><p>Immediate drawing surface; SAVEBITMAP writes a PNG.</p><div class='ex'>
FILLCOLOR "cv", "#3366CC"
CIRCLE "cv", 50, 50, 20
SAVEBITMAP "cv", "out.png"</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("guicoll", fixupHelp(helpHead("GUI: collections") + """

<h1>GUI: list views, trees and tabs</h1>
<h2>wListview</h2><div class='syn'>LISTVIEW.ADDCOLUMN / ADDROW / SETCELL / GETCELL / ROWCOUNT / COLUMNCOUNT</div><p>Table view. SELECTROW, GETSELECTEDROW, GETSELECTEDROWS, SELECTMODE (SINGLE, MULTI, EXTENDED, NONE), DELETEROW, CLEAR, SORT column, GRID lines, STRIPES, CHECKBOXES, SETCOLUMNWIDTH/GETCOLUMNWIDTH. Events: CHANGE, SELECT, DOUBLECLICK, CHECK, HEADERCLICK.</p><div class='ex'>
LISTVIEW.ADDCOLUMN "lv", "Name"
LISTVIEW.ADDROW "lv", ["Ada", 36]
LISTVIEW.GRID "lv", TRUE</div><h2>wTreeview</h2><div class='syn'>TREE.ADD tv, "NULL" | parentNode, nodeName, text</div><p>Hierarchy view. EXPAND, COLLAPSE, DELETE, CLEAR, SETCHECKED, GETCHECKED, GETSELECTED. Events: SELECT, DOUBLECLICK, EXPAND, COLLAPSE.</p><div class='ex'>
TREE.ADD "tv", "NULL", "root", "Root"
TREE.ADD "tv", "root", "kid", "Child"</div><h2>wTabcontrol</h2><div class='syn'>TAB.ADD tc, title / page = TAB.GETNAME(tc, i)</div><p>Notebook pages; a page frame is named <code>tcMain.tab0</code> and can parent other controls. SELECT, GETSELECTED, COUNT, SETTITLE, DELETE; event SELECT.</p><div class='ex'>
WCONTROL wTabcontrol 0 0 0 0 "tc" "col"
TAB.ADD "tc", "General"
WCONTROL wButton 0 0 0 0 "btn" "tc.tab0"</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("guimenu", fixupHelp(helpHead("GUI: menus, toolbar, statusbar") + """

<h1>GUI: menus, toolbar and statusbar</h1>
<h2>Menus</h2><div class='syn'>CREATEMENU, ADDMENU, ADDMENUITEM, ADDMENUCHECK, ADDMENUSEPARATOR, SETMENU</div><p>Build a menu bar; items fire CLICK on their handler name.</p><div class='ex'>
CREATEMENU "mnu"
ADDMENU "mnu", "File"
ADDMENUITEM "mnu", "File", "New", "mNew"
SETMENU "mainWindow", "mnu"</div><h2>Menu item operations</h2><div class='syn'>SETMENULABEL, SETMENUCHECKED, MENU.ENABLE, MENU.DISABLE, INSERTMENUITEM, REMOVEMENUITEM</div><p>Update items dynamically (REMOVEMENUITEM takes the item id).</p><div class='ex'>SETMENUCHECKED "mAuto", TRUE</div><h2>MENU.SHORTCUT</h2><div class='syn'>MENU.SHORTCUT "CTRL+S", "handlerName"</div><p>Bind a keyboard shortcut that fires the CLICK event of a menu item or handler.</p><div class='ex'>MENU.SHORTCUT "CTRL+N", "mNew"</div><h2>TOOLBAR</h2><div class='syn'>TOOLBAR.ADDBUTTON, TOOLBAR.ADDSEPARATOR</div><p>Toolbar buttons fire CLICK.</p><div class='ex'>TOOLBAR.ADDBUTTON "tb", "Save", "tbSave"</div><h2>STATUS</h2><div class='syn'>STATUS.SETTEXT win, text / STATUS.ADDPANEL win, width / STATUS.SETPANELTEXT win, i, text</div><p>The window's status bar; works with the window name or a wStatusbar control.</p><div class='ex'>STATUS.SETPANELTEXT "mainWindow", 1, "ready"</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("guimod", fixupHelp(helpHead("GUI: tool modules") + """

<h1>GUI: tool modules</h1>
<h2>CODE (wCodeEditor)</h2><div class='syn'>CODE.SETLANGUAGE, SETTHEME, SETCARET, SETLINENUMBERS, FIND, SELECT, SELECTALL, GETTEXT, LINECOUNT, GETLINECONTENT, SETTEXT, ISMODIFIED</div><p>A syntax-highlighted code editor. Caret styles BLOCK and LINE.</p><div class='ex'>
CODE.SETLANGUAGE "code", "BASIC"
CODE.SETCARET "code", "BLOCK"</div><h2>BROWSER (wBrowser)</h2><div class='syn'>URL property, BROWSER.BACK/FORWARD/RELOAD/STOP, EVALJS, CALLJS, ONNAVIGATE, SETHTML</div><p>Embedded web view. EVALJS runs JavaScript; ONNAVIGATE hooks navigation (EVENT.CANCEL = TRUE vetoes); SETHTML renders a local HTML string.</p><div class='ex'>
SETCONTROLPROP "br", "URL", "https://example.com"
BROWSER.EVALJS "br", "document.title = 'hi'"</div><h2>THEME</h2><div class='syn'>THEME.SET "DARK" | "LIGHT" | "SYSTEM"</div><p>Application-wide colours. Input widgets get an elevated dark shade; native widgets keep their platform rendering.</p><div class='ex'>THEME.SET "DARK"</div><h2>LAYOUT</h2><div class='syn'>LAYOUT.SET name, "VERTICAL" | "HORIZONTAL" | "GRID" / LAYOUT.SPACING</div><p>Turn a wPanel/wVbox/wHbox into a managed layout; children with FLEX 1 stretch.</p><div class='ex'>LAYOUT.SET "col", "VERTICAL"</div><h2>MOUSE</h2><div class='syn'>MOUSE.X, MOUSE.Y, MOUSE.LEFT, MOUSE.RIGHT, MOUSE.SETPOSITION, MOUSE.SETCURSOR</div><p>Mouse state and cursor.</p><div class='ex'>PRINT MOUSE.X</div><h2>FOCUS</h2><div class='syn'>FOCUS.SET name / FOCUS.NEXT win / FOCUS.PREV win</div><p>Move keyboard focus through the tab chain.</p><div class='ex'>FOCUS.NEXT "mainWindow"</div><h2>TOAST</h2><div class='syn'>TOAST.SHOW text, seconds, title</div><p>Non-blocking notification toast.</p><div class='ex'>TOAST.SHOW "Saved", 2, "Info"</div><h2>TRAY</h2><div class='syn'>TRAY.CREATE name, tooltip, icon / TRAY.NOTIFY name, title, message / TRAY.REMOVE name</div><p>System tray icon with balloon notifications; events CLICK and RIGHTCLICK.</p><div class='ex'>TRAY.CREATE "tray", "My App", "icon.png"</div><h2>PROGRESS</h2><div class='syn'>PROGRESS.OPEN name, title, message, range / PROGRESS.UPDATE name, value [, message] / PROGRESS.CLOSE name</div><p>Non-blocking progress dialog for long operations.</p><div class='ex'>
PROGRESS.OPEN "dl", "Downloading", "please wait", 100
PROGRESS.UPDATE "dl", 42, "halfway"
PROGRESS.CLOSE "dl"</div><h2>WIZARD</h2><div class='syn'>WIZARD.START title / WIZARD.PAGE name, title / WIZARD.RUN</div><p>Multi-step dialog flow (RUN blocks until finished).</p><div class='ex'>
WIZARD.START "Setup"
WIZARD.PAGE "pg1", "Step one"
WIZARD.RUN</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("guievents", fixupHelp(helpHead("GUI: events") + """

<h1>GUI: events</h1>
<h2>SUBID ... ON ...</h2><div class='syn'>SUBID "controlName" ON EVENT
    statements
ENDSUB</div><p>Bind an event handler. Common events: CLICK, CHANGE, SELECT, DOUBLECLICK, TICK, CLOSE, HOTKEY.</p><div class='ex'>
SUBID "btnGo" ON CLICK
    PRINT "clicked"
ENDSUB</div><h2>EVENT object</h2><div class='syn'>EVENT.VALUE, EVENT.CONTROL, EVENT.TYPE, EVENT.INDEX, EVENT.KEY, EVENT.X, EVENT.Y, EVENT.CANCEL</div><p>Inside a handler: what happened. Assign EVENT.CANCEL = TRUE to veto (window close, navigation).</p><div class='ex'>
SUBID "mainWindow" ON CLOSE
    IF CONFIRM("Quit?") = FALSE THEN
        EVENT.CANCEL = TRUE
    ENDIF
ENDSUB</div><h2>SUBAPP ON START / EXIT</h2><div class='syn'>SUBAPP ON START
    statements
ENDSUB</div><p>Application lifecycle: START runs before the main loop, EXIT on the way out.</p><div class='ex'>
SUBAPP ON START
    STATUS.SETTEXT "mainWindow", "ready"
ENDSUB</div><h2>Event reference</h2><div class='syn'>widget -> events</div><p>Button/hyperlink/tray: CLICK. Inputs: CHANGE. Listbox/tree/tab: SELECT, DOUBLECLICK. Listview: CHANGE, SELECT, DOUBLECLICK, CHECK, HEADERCLICK. Canvas: mouse events. Timer: TICK. Window: CLOSE. Browser: LOADED, NAVIGATE. Hotkey: HOTKEY.</p><div class='ex'>SUBID "tmClock" ON TICK
    STATUS.SETTEXT "mainWindow", TIME.FORMAT(TIME.NOW, "%H:%M:%S")
ENDSUB</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
    helpPages.ADD("compiler", fixupHelp(helpHead("Running and compiling") + """

<h1>Running and compiling</h1>
<h2>Run</h2><div class='syn'>python -m abasic program.bas [args...]</div><p>Run with the tree-walking interpreter. Extra words after the script become ARGS / KWARGS.</p><div class='ex'>python -m abasic examples/hello.bas</div><h2>--check</h2><div class='syn'>python -m abasic --check program.bas</div><p>Compile without running: syntax and type errors with line numbers (the flag goes before the path).</p><div class='ex'>python -m abasic --check examples/editor.bas</div><h2>--jit</h2><div class='syn'>python -m abasic --jit program.bas</div><p>Compile the program to Python source and run it - several times faster than the tree-walker for hot loops.</p><div class='ex'>python -m abasic --jit examples/benchmark.bas</div><h2>--build</h2><div class='syn'>python -m abasic --build program.bas</div><p>Package a program as a standalone archive (.pyz).</p><div class='ex'>python -m abasic --build app.bas</div><h2>--tokens / --ast / --deps</h2><div class='syn'>python -m abasic --tokens program.bas</div><p>Inspect the tokenizer, the parsed tree, or the required modules.</p><div class='ex'>python -m abasic --deps examples/editor.bas</div><p class='home'><a href='help://index'>Back to contents</a></p>
"""))
ENDSUB

FUNCTION helpEscape(s AS STRING) AS STRING
    DEFSTR r
    r = REPLACE$(s, "&", "&amp;")
    r = REPLACE$(r, "<", "&lt;")
    r = REPLACE$(r, ">", "&gt;")
    RETURN r
ENDFUNCTION

FUNCTION helpTitle(html AS STRING) AS STRING
    DEFSTR t
    IF INSTR(html, "<title>") < 0 THEN
        RETURN ""
    ENDIF
    t = MID$(html, INSTR(html, "<title>") + 7)
    IF INSTR(t, "<") < 0 THEN
        RETURN ""
    ENDIF
    t = LEFT$(t, INSTR(t, "<"))
    IF LEFT$(t, 14) = "ABasic Help - " THEN
        t = MID$(t, 14)
    ENDIF
    RETURN t
ENDFUNCTION

FUNCTION helpPlainText(html AS STRING) AS STRING
    DEFSTR out
    DEFINT a, b, s0, s1
    s0 = INSTR(html, "<style>")
    IF s0 >= 0 THEN
        s1 = INSTR(html, "</style>")
        IF s1 > s0 THEN
            html = LEFT$(html, s0) + MID$(html, s1 + 8)
        ENDIF
    ENDIF
    out = ""
    a = INSTR(html, "<")
    WHILE a >= 0
        out = out + LEFT$(html, a)
        b = INSTR(html, ">")
        IF b < 0 THEN
            RETURN out
        ENDIF
        html = MID$(html, b + 1)
        a = INSTR(html, "<")
    ENDWHILE
    RETURN out + html
ENDFUNCTION

' Search all help pages for a keyword: section headings first (a match
' jumps straight to the page holding the section), then whole-page text.
FUNCTION buildSearchResults(term AS STRING) AS STRING
    DEFSTR headingHits, textHits, results, key, html, lowHtml
    DEFSTR lowTerm, heading, title, entry
    DEFLIST pageKeys
    DEFDICT matched
    DEFINT i, p, h2start, h2end
    DEFBOOL found
    buildHelp()
    lowTerm = LOWER$(term)
    pageKeys = helpPages.KEYS()
    headingHits = ""
    textHits = ""
    found = FALSE
    FOR i = 0 TO helpPages.COUNT() - 1
        key = pageKeys[i]
        IF key = "search" THEN
            CONTINUE FOR
        ENDIF
        html = helpPages[key]
        lowHtml = LOWER$(html)
        title = helpTitle(html)
        p = 0
        WHILE TRUE
            h2start = INSTR(p, lowHtml, "<h2>")
            IF h2start < 0 THEN
                EXIT WHILE
            ENDIF
            h2end = INSTR(h2start, lowHtml, "</h2>")
            IF h2end < 0 THEN
                EXIT WHILE
            ENDIF
            heading = MID$(html, h2start + 4, h2end - h2start - 4)
            IF INSTR(LOWER$(heading), lowTerm) >= 0 THEN
                entry = "<p><a href='help://" + key + "'>" ...
                    + helpEscape(heading) + "</a> <span class='note'>in " ...
                    + helpEscape(title) + "</span></p>"
                headingHits = headingHits + entry
                matched[key] = TRUE
                found = TRUE
            ENDIF
            p = h2end + 5
        ENDWHILE
        IF matched.CONTAINS(key) = FALSE THEN
            IF INSTR(LOWER$(helpPlainText(html)), lowTerm) >= 0 THEN
                entry = "<p><a href='help://" + key + "'>" ...
                    + helpEscape(title) + "</a> <span class='note'>pages " ...
                    + "mentioning " + helpEscape(term) + "</span></p>"
                textHits = textHits + entry
                found = TRUE
            ENDIF
        ENDIF
    NEXT i
    results = helpHead("ABasic Help - Search") ...
        + "<h1>Help search</h1>" ...
        + "<p>Looking for <b>" + helpEscape(term) + "</b>.</p>"
    IF found = FALSE THEN
        results = results + "<p class='note'>No topics match. Try another " ...
            + "word, e.g. <i>string</i>, <i>file</i>, <i>json</i>, " ...
            + "<i>list</i>, <i>input</i>.</p>"
    ELSE
        results = results + headingHits + textHits
    ENDIF
    RETURN results + "<p class='home'><a href='help://index'>Back to contents</a></p>"
ENDFUNCTION

SUB showHelp(topic AS STRING)
    buildHelp()
    IF helpWinBuilt = FALSE THEN
        helpWinBuilt = TRUE
        WIN "helpWin" 800 600 "ABasic Help"
        SETWINRESIZABLE "helpWin", TRUE
        WCONTROL wPanel 0 0 0 34 "helpSearchBar" "helpWin"
        SETDOCK "helpSearchBar", "TOP"
        WCONTROL wButton 8 6 55 22 "helpBack" "helpSearchBar"
        SETTEXT "helpBack", "Back"
        WCONTROL wButton 68 6 55 22 "helpHome" "helpSearchBar"
        SETTEXT "helpHome", "Home"
        WCONTROL wStatic 132 9 46 20 "helpSearchLabel" "helpSearchBar"
        SETTEXT "helpSearchLabel", "Search:"
        WCONTROL wEditbox 180 6 200 22 "helpSearchBox" "helpSearchBar"
        WCONTROL wButton 386 6 70 22 "helpSearchGo" "helpSearchBar"
        SETTEXT "helpSearchGo", "Search"
        WCONTROL wStatic 464 9 320 20 "helpSearchHint" "helpSearchBar"
        SETTEXT "helpSearchHint", "Type a keyword, then click Search"
        WCONTROL wBrowser 0 0 0 0 "helpBrowser" "helpWin"
        SETDOCK "helpBrowser", "FILL"
        BROWSER.ONNAVIGATE "helpBrowser", "helpNav"
    ENDIF
    ' navigation: drop anything ahead of the current entry, then push
    DEFINT keep, last
    keep = helpPos + 1
    last = helpHistory.COUNT() - 1
    WHILE last >= keep
        helpHistory.REMOVE(last)
        last = last - 1
    ENDWHILE
    helpHistory.ADD(topic)
    helpPos = keep
    helpRender(topic)
ENDSUB

' Render a page without touching the navigation history.
SUB helpRender(topic AS STRING)
    IF helpPages.CONTAINS(topic) = FALSE THEN
        topic = "index"
    ENDIF
    BROWSER.SETHTML "helpBrowser", helpPages[topic]
    SHOWWIN "helpWin"
ENDSUB

SUBID "helpSearchGo" ON CLICK
    DEFSTR term
    term = TRIM$(GETTEXT("helpSearchBox"))
    IF term = "" THEN
        term = INPUTBOX("Search the help for:", "ABasic Help Search", "")
        IF ISNULL(term) THEN
            RETURN
        ENDIF
        term = TRIM$(term)
        IF term = "" THEN
            RETURN
        ENDIF
    ENDIF
    helpPages["search"] = buildSearchResults(term)
    showHelp("search")
ENDSUB

SUBID "mHelp" ON CLICK
    showHelp("index")
ENDSUB

SUBID "mHelpSearch" ON CLICK
    showHelp("index")
    FOCUS.SET "helpSearchBox"
ENDSUB

SUBID "helpBrowser" ON NAVIGATE
    DEFSTR helpUrl
    helpUrl = EVENT.VALUE
    IF LEFT$(helpUrl, 7) = "help://" THEN
        EVENT.CANCEL = TRUE
        showHelp(LOWER$(MID$(helpUrl, 7)))
    ELSEIF LEFT$(helpUrl, 4) = "http" THEN
        EVENT.CANCEL = TRUE
    ENDIF
ENDSUB

WAIT
