' notepad.bas - a Notepad-style plain text editor (ABasic GUI example).
' Run: abasic notepad.bas
'
' Classic Notepad features: File New / Open / Save / Save As / Exit,
' Time/Date stamp (Edit menu or F5, like Notepad's F5), Format menu with
' Word Wrap and Font..., About box, an unsaved-changes prompt when
' closing, a title bar that tracks the file name and modified state,
' and a status bar with the document state, Ln/Col/Lines and the file
' path. The document is a plain-text wCodeEditor (no syntax language),
' anchored to all four window edges; the status bar is created before
' the anchor so the text area's margins are measured with the final
' client area and resizing keeps it clear of the status bar.
' Layout follows the house style: GUI-first at the top, the subs and
' functions they call after WAIT.

' ---------------------------------------------------------------- state
DEFSTR docPath
DEFSTR statusMsg
DEFBOOL dirty
DEFBOOL wrapOn
docPath = ""
statusMsg = "New document"
dirty = FALSE
wrapOn = FALSE

' ---------------------------------------------------------------- interface
WIN "mainWindow" 640 480 "Untitled - Notepad"

' Status bar first, so SETANCHOR below measures the final client area:
' panel 0 document state, panel 1 Ln/Col/Lines, panel 2 file path.
STATUS.SETTEXT "mainWindow", "New document"
STATUS.ADDPANEL "mainWindow", 190
STATUS.ADDPANEL "mainWindow", 280
STATUS.SETPANELTEXT "mainWindow", 2, "no file"

WCONTROL wCodeEditor 0 0 640 420 "txtDoc" 0
CODE.SETLINENUMBERS "txtDoc", TRUE
CODE.SETWORDWRAP "txtDoc", wrapOn
CODE.SETFONT "txtDoc", "Consolas,11"
SETANCHOR "txtDoc", "LEFT", "TOP", "RIGHT", "BOTTOM"

CREATEMENU "mainMenu"
ADDMENU "mainMenu", "File"
ADDMENUITEM "mainMenu", "File", "New", "mNew"
ADDMENUITEM "mainMenu", "File", "Open...", "mOpen"
ADDMENUITEM "mainMenu", "File", "Save", "mSave"
ADDMENUITEM "mainMenu", "File", "Save As...", "mSaveAs"
ADDMENUSEPARATOR "mainMenu", "File"
ADDMENUITEM "mainMenu", "File", "Exit", "mExit"
ADDMENU "mainMenu", "Edit"
ADDMENUITEM "mainMenu", "Edit", "Time/Date  (F5)", "mTimeDate"
ADDMENU "mainMenu", "Format"
ADDMENUCHECK "mainMenu", "Format", "Word Wrap", "mWrap"
ADDMENUITEM "mainMenu", "Format", "Font...", "mFont"
ADDMENU "mainMenu", "Help"
ADDMENUITEM "mainMenu", "Help", "About Notepad", "mAbout"
SETMENU "mainWindow", "mainMenu"

' ---------------------------------------------------------------- events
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
    tryClose()
ENDSUB
SUBID "mTimeDate" ON CLICK
    insertTimeDate()
ENDSUB
SUBID "mWrap" ON CLICK
    wrapOn = NOT wrapOn
    SETMENUCHECKED "mWrap", wrapOn
    CODE.SETWORDWRAP "txtDoc", wrapOn
ENDSUB
SUBID "mFont" ON CLICK
    chooseFont()
ENDSUB
SUBID "mAbout" ON CLICK
    showAbout()
ENDSUB

SUBID "txtDoc" ON CHANGE
    dirty = TRUE
    statusMsg = "Modified"
    refreshChrome()
ENDSUB

SUBID "txtDoc" ON CURSORCHANGE
    updateCaretStatus()
ENDSUB

' Closing the window (X button or File > Exit) asks about unsaved work;
' answering No discards the changes and exits, and the close is only
' cancelled when a save was offered but not completed.
SUBID "mainWindow" ON CLOSE
    tryClose()
ENDSUB

HOTKEY "F5", "keyF5"
SUBID "keyF5" ON HOTKEY
    insertTimeDate()
ENDSUB

WAIT

' ---------------------------------------------------------------- logic

SUB refreshChrome()
    DEFSTR title
    IF docPath = "" THEN
        title = "Untitled"
    ELSE
        title = FILE.NAME(docPath)
    ENDIF
    IF dirty THEN
        title = title + " *"
    ENDIF
    SETWINCAPTION "mainWindow", title + " - Notepad"
    STATUS.SETTEXT "mainWindow", statusMsg
    IF docPath = "" THEN
        STATUS.SETPANELTEXT "mainWindow", 2, "no file"
    ELSE
        STATUS.SETPANELTEXT "mainWindow", 2, docPath
    ENDIF
    updateCaretStatus()
ENDSUB

SUB updateCaretStatus()
    DEFSTR loc
    loc = "Ln " + STR$(CODE.GETLINE("txtDoc") + 1)
    loc = loc + ", Col " + STR$(CODE.GETCOLUMN("txtDoc") + 1)
    loc = loc + "  Lines: " + STR$(CODE.LINECOUNT("txtDoc"))
    STATUS.SETPANELTEXT "mainWindow", 1, loc
ENDSUB

' Shared by the X button and File > Exit: offer to save; No means
' discard the changes and exit; the close is cancelled only when a
' save was requested but cancelled (still dirty).
SUB tryClose()
    IF dirty THEN
        IF CONFIRM("Save changes before closing?") THEN
            doSave()
        ELSE
            dirty = FALSE
        ENDIF
    ENDIF
    IF dirty THEN
        EVENT.CANCEL = TRUE
        RETURN
    ENDIF
    APP.EXIT
ENDSUB

SUB doNew()
    IF dirty THEN
        IF CONFIRM("Save changes?") THEN
            doSave()
        ELSE
            dirty = FALSE
        ENDIF
    ENDIF
    IF NOT dirty THEN
        SETTEXT "txtDoc", ""
        docPath = ""
        statusMsg = "New document"
        dirty = FALSE
        refreshChrome()
    ENDIF
ENDSUB

SUB doOpen()
    DEFSTR path, content
    path = FILEDIALOG.OPEN("*.txt")
    IF ISNULL(path) THEN
        RETURN
    ENDIF
    content = FILE.READ(path)
    SETTEXT "txtDoc", content
    docPath = path
    statusMsg = "Opened " + FILE.NAME(path)
    dirty = FALSE
    refreshChrome()
ENDSUB

SUB doSave()
    IF docPath = "" THEN
        doSaveAs()
        RETURN
    ENDIF
    FILE.WRITE docPath, GETTEXT("txtDoc")
    statusMsg = "Saved " + FILE.NAME(docPath)
    dirty = FALSE
    refreshChrome()
ENDSUB

SUB doSaveAs()
    DEFSTR path
    path = FILEDIALOG.SAVE()
    IF ISNULL(path) THEN
        RETURN
    ENDIF
    docPath = path
    doSave()
ENDSUB

' Notepad's F5 inserts at the caret; CODE has no insert-at-position
' command, so the stamp is appended on its own line instead.
SUB insertTimeDate()
    DEFSTR stamp
    stamp = FORMATDATE(DATE.NOW, "%H:%M  %Y-%m-%d")
    APPENDTEXT "txtDoc", stamp + CHR$(10)
    statusMsg = "Modified"
    dirty = TRUE
    refreshChrome()
ENDSUB

SUB chooseFont()
    DEFSTR spec
    spec = FONTDIALOG.CHOOSE()
    IF ISNULL(spec) = FALSE THEN
        CODE.SETFONT "txtDoc", spec
    ENDIF
ENDSUB

SUB showAbout()
    MESSAGEBOX "ABasic Notepad\n\nA Notepad-style editor written in ABasic.\nMenus, file I/O, events, hotkeys, word wrap and anchored layout.", "About Notepad"
ENDSUB
