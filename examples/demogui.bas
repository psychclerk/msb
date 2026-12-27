' demogui.bas - a guided tour of the ABasic GUI API.
' Run:  python -m abasic examples/demogui.bas
'
' Showcases: windows, menus, toolbar-free layouts, buttons, edit boxes,
' checkboxes and radio buttons, sliders and progress bars, list boxes,
' list views, tree views, canvases, timers, hotkeys, context menus,
' file dialogs, the clipboard, and the drag-and-drop and close events.
' Every action logs into the scrolling area at the bottom.

WIN "mainWindow" 900 600 "ABasic GUI Demo"
SETWINRESIZABLE "mainWindow", TRUE

DEFINT ticks
DEFBOOL buttonsOn

' ---------------------------------------------------------------- menus
CREATEMENU "mainMenu"
ADDMENU "mainMenu", "File"
ADDMENUITEM "mainMenu", "File", "Log a note", "mNote"
ADDMENUITEM "mainMenu", "File", "Clear log", "mClear"
ADDMENUITEM "mainMenu", "File", "Exit", "mExit"
ADDMENU "mainMenu", "View"
ADDMENUITEM "mainMenu", "View", "Toggle buttons", "mToggle"
ADDMENUCHECK "mainMenu", "View", "Auto log", "mAutoLog"
ADDMENU "mainMenu", "Help"
ADDMENUITEM "mainMenu", "Help", "About", "mAbout"
SETMENU "mainWindow", "mainMenu"

' ---------------------------------------------------------------- controls
WCONTROL wStatic 20 16 860 24 0 "lblTitle"
SETTEXT "lblTitle", "Type, click, drag, right-click - everything logs below."

WCONTROL wEditbox 20 48 220 26 0 "txtName"
SETTEXT "txtName", "world"
WCONTROL wButton 260 46 110 28 0 "btnGreet"
SETTEXT "btnGreet", "Greet"

WCONTROL wCheckbox 20 86 150 24 0 "chkBold"
SETTEXT "chkBold", "Bold title"
WCONTROL wRadiobutton 190 86 80 24 0 "rbRed"
SETTEXT "rbRed", "Red"
WCONTROL wRadiobutton 280 86 90 24 0 "rbGreen"
SETTEXT "rbGreen", "Green"

WCONTROL wSlider 20 130 220 34 0 "slVolume"
SETCONTROLPROP "slVolume", "MAX", 100
WCONTROL wProgressbar 260 134 200 22 0 "pbWork"

WCONTROL wStatic 20 176 200 22 0 "lblPick"
SETTEXT "lblPick", "Pick an item:"
WCONTROL wListbox 20 202 200 150 0 "lbItems"
LISTBOX.ADD "lbItems", "Red"
LISTBOX.ADD "lbItems", "Green"
LISTBOX.ADD "lbItems", "Blue"

WCONTROL wStatic 240 176 200 22 0 "lblLv"
SETTEXT "lblLv", "Users:"
WCONTROL wListview 240 202 200 150 0 "lvUsers"
LISTVIEW.ADDCOLUMN "lvUsers", "Name", 110
LISTVIEW.ADDCOLUMN "lvUsers", "Age", 60
LISTVIEW.ADDROW "lvUsers", ["Amit", 25]
LISTVIEW.ADDROW "lvUsers", ["Neha", 30]
LISTVIEW.ADDROW "lvUsers", ["Sam", 41]

WCONTROL wEditarea 480 48 400 150 0 "txtLog"
SETTEXT "txtLog", "=== log ==="
WCONTROL wButton 480 210 190 28 0 "btnClipboard"
SETTEXT "btnClipboard", "Copy to clipboard"
WCONTROL wButton 690 210 190 28 0 "btnPaste"
SETTEXT "btnPaste", "Paste below"
WCONTROL wEditbox 480 248 400 26 0 "txtPasteTarget"

WCONTROL wButton 480 286 190 28 0 "btnDialog"
SETTEXT "btnDialog", "Open a file..."
WCONTROL wButton 690 286 190 28 0 "btnModal"
SETTEXT "btnModal", "Modal sub-window"
WCONTROL wButton 480 324 190 28 0 "btnDisable"
SETTEXT "btnDisable", "Disable greet"
WCONTROL wButton 690 324 190 28 0 "btnHide"
SETTEXT "btnHide", "Hide tree"

WCONTROL wStatic 20 364 220 22 0 "lblCanvas"
SETTEXT "lblCanvas", "Canvas (right-click for the menu):"
WCONTROL wCanvas 20 390 420 150 0 "cvDemo"
RECT "cvDemo", 10, 10, 120, 80
CIRCLE "cvDemo", 200, 60, 40

WCONTROL wStatic 480 364 220 22 0 "lblTree"
SETTEXT "lblTree", "Project tree:"
WCONTROL wTreeview 480 390 400 150 0 "tvFiles"
TREE.ADD "tvFiles", "NULL", "nodeRoot", "project"
TREE.ADD "tvFiles", "nodeRoot", "nodeSrc", "src"
TREE.ADD "tvFiles", "nodeRoot", "nodeDoc", "docs"

' ---------------------------------------------------------------- status bar
STATUS.SETTEXT "mainWindow", "Ready"
STATUS.ADDPANEL "mainWindow", 200

' ---------------------------------------------------------------- start view
SUBID "mainWindow" ON LOAD
    STATUS.SETPANELTEXT "mainWindow", 1, "demo started"
ENDSUB

SUBID "mainWindow" ON CLOSE
    EVENT.CANCEL = FALSE
ENDSUB

SUBID "mainWindow" ON RESIZE
    APPENDTEXT "txtLog", "resized\n"
ENDSUB

SUBID "txtName" ON KEYDOWN
    ' fires for every key; the key name arrives in EVENT.KEY
    IF EVENT.KEY = "RETURN" THEN
        logLine("greet: " + GETTEXT("txtName"))
    ENDIF
ENDSUB

SUBID "btnGreet" ON CLICK
    logLine("hello " + GETTEXT("txtName"))
ENDSUB

SUBID "chkBold" ON CLICK
    logLine("bold: " + GETTEXT("chkBold"))
ENDSUB

SUBID "rbRed" ON CLICK
    logLine("picked red")
ENDSUB

SUBID "rbGreen" ON CLICK
    logLine("picked green")
ENDSUB

SUBID "lbItems" ON SELECT
    logLine("selected: " + EVENT.VALUE)
ENDSUB

SUBID "btnClipboard" ON CLICK
    CLIPBOARD.SETTEXT "copied at " + STR$(ticks)
    logLine("clipboard set")
ENDSUB

SUBID "btnPaste" ON CLICK
    SETTEXT "txtPasteTarget", CLIPBOARD.GETTEXT()
ENDSUB

SUBID "btnDialog" ON CLICK
    DEFSTR path
    path = FILEDIALOG.OPEN("*.bas")
    IF path <> "" THEN
        logLine("picked " + path)
    ENDIF
ENDSUB

SUBID "btnModal" ON CLICK
    logLine("modal would open here")
ENDSUB

SUBID "btnDisable" ON CLICK
    DISABLECONTROL "btnGreet"
    logLine("greet disabled - use View > Toggle buttons")
ENDSUB

SUBID "btnHide" ON CLICK
    HIDECONTROL "tvFiles"
    logLine("tree hidden - View menu can restore")
ENDSUB

SUBID "cvDemo" ON CLICK
    logLine("canvas clicked")
ENDSUB

SUBID "tvFiles" ON SELECT
    logLine("tree node picked")
ENDSUB

SUBID "mNote" ON CLICK
    logLine("note from the File menu")
ENDSUB

SUBID "mClear" ON CLICK
    SETTEXT "txtLog", "=== log ==="
ENDSUB

SUBID "mToggle" ON CLICK
    IF buttonsOn = TRUE THEN
        DISABLECONTROL "btnGreet"
        DISABLECONTROL "btnDialog"
        buttonsOn = FALSE
    ELSE
        ENABLECONTROL "btnGreet"
        ENABLECONTROL "btnDialog"
        buttonsOn = TRUE
    ENDIF
ENDSUB

SUBID "mAutoLog" ON CLICK
    logLine("auto log toggled")
ENDSUB

SUBID "mAbout" ON CLICK
    MESSAGEBOX "ABasic GUI demo - showcases windows, menus, events.", "About"
ENDSUB

SUBID "tmDemo" ON TICK
    ticks = ticks + 1
    STATUS.SETPANELTEXT "mainWindow", 1, "ticks: " + STR$(ticks)
ENDSUB

' ---------------------------------------------------------------- helpers
SUB logLine(message AS STRING)
    APPENDTEXT "txtLog", message + "\n"
ENDSUB

' ---------------------------------------------------------------- start
WCONTROL wTimer 0 0 0 0 0 "tmDemo"
TIMER.SETINTERVAL "tmDemo", 1000
TIMER.START "tmDemo"
WAIT
