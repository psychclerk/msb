' notepad.bas - a Notepad-style plain text editor (ABasic GUI example).
' Run: abasic notepad.bas
'
' Classic Notepad features: File New / Open / Save / Save As / Exit,
' Time/Date stamp (Edit menu or F5, like Notepad's F5), About box,
' an unsaved-changes prompt when closing, and a title bar plus status
' bar that track the file name and the modified state. The document is
' one wEditarea anchored to all four window edges, so it grows with
' the window. Layout follows the house style: GUI-first at the top,
' the subs and functions they call after WAIT.

' ---------------------------------------------------------------- state
DEFSTR docPath
DEFSTR statusMsg
DEFBOOL dirty
docPath = ""
statusMsg = "New document"
dirty = FALSE

' ---------------------------------------------------------------- interface
WIN "mainWindow" 640 480 "Untitled - Notepad"

WCONTROL wEditarea 0 0 640 440 "txtDoc" 0
SETCONTROLPROP "txtDoc", "FONT", "Consolas,11"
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
ADDMENU "mainMenu", "Help"
ADDMENUITEM "mainMenu", "Help", "About Notepad", "mAbout"
SETMENU "mainWindow", "mainMenu"

' Status bar: panel 0 shows the document state, panel 1 the file path.
STATUS.SETTEXT "mainWindow", "New document"
STATUS.ADDPANEL "mainWindow", 240
STATUS.SETPANELTEXT "mainWindow", 1, "no file"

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
SUBID "mAbout" ON CLICK
    showAbout()
ENDSUB

SUBID "txtDoc" ON CHANGE
    dirty = TRUE
    statusMsg = "Modified"
    refreshChrome()
ENDSUB

' Closing the window (X button or File > Exit) asks about unsaved work;
' the close is cancelled while the document is still dirty.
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
        STATUS.SETPANELTEXT "mainWindow", 1, "no file"
    ELSE
        STATUS.SETPANELTEXT "mainWindow", 1, docPath
    ENDIF
ENDSUB

' Shared by the X button and File > Exit: offer to save, cancel the
' close while the document is still dirty.
SUB tryClose()
    IF dirty THEN
        IF CONFIRM("Save changes before closing?") THEN
            doSave()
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

' Notepad's F5 inserts at the caret; the ABasic text API has no caret
' access, so the stamp is appended on its own line instead.
SUB insertTimeDate()
    DEFSTR stamp
    stamp = FORMATDATE(DATE.NOW, "%H:%M  %Y-%m-%d")
    APPENDTEXT "txtDoc", stamp + CHR$(10)
    statusMsg = "Modified"
    dirty = TRUE
    refreshChrome()
ENDSUB

SUB showAbout()
    MESSAGEBOX "ABasic Notepad\n\nA Notepad-style editor written in ABasic.\nMenus, file I/O, events, hotkeys and anchored layout.", "About Notepad"
ENDSUB
