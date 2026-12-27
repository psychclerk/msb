' demogui.bas - the comprehensive tour of the ABasic GUI API.
' Run:  python -m abasic examples/demogui.bas
'
' Page "Controls":      edit boxes, buttons, static box, radio group, checkbox,
'                       slider, progress bar, date picker, image, combobox,
'                       list box, list view, live status polling
' Page "Canvas/Tree":   canvas drawing, right-click context menu, tree view
' Page "Dialogs/Windows": file/color/font dialogs, input box, modal window,
'                       dynamic menu items, enable/disable/show/hide, clipboard
' Plus: toolbar with icons, menu bar with checkable items and dynamic items,
'       themes, hotkey, drag-and-drop, close veto, timer, status bar.

WIN "mainWindow" 900 640 "ABasic GUI Demo"
SETWINRESIZABLE "mainWindow", TRUE

' ---------------------------------------------------------------- menus
CREATEMENU "mainMenu"
ADDMENU "mainMenu", "File"
ADDMENUITEM "mainMenu", "File", "Say hello", "mHello"
ADDMENUITEM "mainMenu", "File", "Clear log", "mClear"
ADDMENUSEPARATOR "mainMenu", "File"
ADDMENUITEM "mainMenu", "File", "Exit", "mExit"
ADDMENU "mainMenu", "View"
ADDMENUCHECK "mainMenu", "View", "Dark theme", "mDark"
ADDMENUCHECK "mainMenu", "View", "Light theme", "mLight"
ADDMENUSEPARATOR "mainMenu", "View"
ADDMENUITEM "mainMenu", "View", "Toggle buttons", "mToggle"
ADDMENU "mainMenu", "Help"
ADDMENUITEM "mainMenu", "Help", "About", "mAbout"
SETMENU "mainWindow", "mainMenu"
SETMENUCHECKED "mLight", TRUE

' ---------------------------------------------------------------- toolbar
WCONTROL wToolbar 0 0 900 36 0 "tbMain" "mainWindow"
TOOLBAR.ADDBUTTON "tbMain", "tbHello", "Hello", ENV.APPDIR + "/icons/new.png", "Say hello"
TOOLBAR.ADDBUTTON "tbMain", "tbOpen", "Open", ENV.APPDIR + "/icons/open.png", "Open a file"
TOOLBAR.ADDBUTTON "tbMain", "tbCopy", "Copy", ENV.APPDIR + "/icons/copy.png", "Copy a note"
TOOLBAR.ADDBUTTON "tbMain", "tbPaste", "Paste", ENV.APPDIR + "/icons/paste.png", "Paste below"
TOOLBAR.ADDSEPARATOR "tbMain"
TOOLBAR.ADDBUTTON "tbMain", "tbAbout", "About", ENV.APPDIR + "/icons/gui.png", "About"

' ---------------------------------------------------------------- tabbed pages
WCONTROL wTabcontrol 16 44 868 556 0 "tabs"
TAB.ADD "tabs", "Controls"
TAB.ADD "tabs", "Canvas/Tree"
TAB.ADD "tabs", "Dialogs/Windows"
TAB.ADD "tabs", "More"
TAB.ADD "tabs", "Web"
TAB.ADD "tabs", "Log"

DEFSTR pg1, pg2, pg3, pg4, pg5, pg6
pg1 = TAB.GETNAME("tabs", 0)
pg2 = TAB.GETNAME("tabs", 1)
pg3 = TAB.GETNAME("tabs", 2)
pg4 = TAB.GETNAME("tabs", 3)
pg5 = TAB.GETNAME("tabs", 4)
pg6 = TAB.GETNAME("tabs", 5)

' -- page 1: plain controls
WCONTROL wEditbox 16 16 200 26 pg1 "txtName"
SETTEXT "txtName", "world"
WCONTROL wButton 232 14 100 28 pg1 "btnGreet"
SETTEXT "btnGreet", "Greet"
SETTOOLTIP "btnGreet", "Greets the name typed on the left"
WCONTROL wImage 700 10 48 48 pg1 "imgLogo"
SETCONTROLPROP "imgLogo", "IMAGE", ENV.APPDIR + "/icons/run.png"

WCONTROL wStaticbox 16 56 300 48 pg1 "sbPick"
WCONTROL wRadiobutton 12 16 80 24 "sbPick" "rbRed"
SETTEXT "rbRed", "Red"
WCONTROL wRadiobutton 100 16 90 24 "sbPick" "rbGreen"
SETTEXT "rbGreen", "Green"
WCONTROL wCheckbox 340 68 170 24 pg1 "chkBold"
SETTEXT "chkBold", "Bold title"

WCONTROL wSlider 16 120 220 34 pg1 "slVolume"
SETCONTROLPROP "slVolume", "MAX", 100
WCONTROL wProgressbar 252 124 180 22 pg1 "pbWork"
WCONTROL wStatic 450 124 140 22 pg1 "lblVol"
SETTEXT "lblVol", "volume: 0"

WCONTROL wStatic 16 166 110 22 pg1 "lblDate"
SETTEXT "lblDate", "Date picker:"
WCONTROL wDatepicker 130 164 120 26 pg1 "dpWhen"
WCONTROL wStatic 265 166 90 22 pg1 "lblTime"
SETTEXT "lblTime", "Time picker:"
WCONTROL wTimepicker 359 164 120 26 pg1 "tpWhen"
WCONTROL wStatic 495 166 110 22 pg1 "lblCombo"
SETTEXT "lblCombo", "Combo box:"
WCONTROL wCombobox 609 164 150 26 pg1 "cbColor"
COMBO.ADD "cbColor", "Red"
COMBO.ADD "cbColor", "Green"
COMBO.ADD "cbColor", "Blue"

WCONTROL wStatic 16 202 180 22 pg1 "lblList"
SETTEXT "lblList", "List box:"
WCONTROL wListbox 16 226 180 150 pg1 "lbItems"
LISTBOX.ADD "lbItems", "Red"
LISTBOX.ADD "lbItems", "Green"
LISTBOX.ADD "lbItems", "Blue"
WCONTROL wStatic 210 202 300 22 pg1 "lblLv"
SETTEXT "lblLv", "List view:"
WCONTROL wListview 210 226 300 150 pg1 "lvUsers"
LISTVIEW.ADDCOLUMN "lvUsers", "Name", 150
LISTVIEW.ADDCOLUMN "lvUsers", "Age", 80
LISTVIEW.ADDROW "lvUsers", ["Amit", 25]
LISTVIEW.ADDROW "lvUsers", ["Neha", 30]
LISTVIEW.ADDROW "lvUsers", ["Sam", 41]
LISTVIEW.GRID "lvUsers", TRUE
LISTVIEW.SETCOLUMNWIDTH "lvUsers", 0, 120
LISTVIEW.SETCOLUMNWIDTH "lvUsers", 1, 60
SETTOOLTIP "lvUsers", "Grid lines on; columns sized via LISTVIEW.SETCOLUMNWIDTH"

' -- page 2: canvas, context menu, tree
WCONTROL wCanvas 16 16 420 350 pg2 "cvDemo"
RECT "cvDemo", 10, 10, 120, 80
CIRCLE "cvDemo", 200, 60, 40
WCONTROL wTreeview 460 16 380 350 pg2 "tvFiles"
TREE.ADD "tvFiles", "NULL", "nodeRoot", "project"
TREE.ADD "tvFiles", "nodeRoot", "nodeSrc", "src"
TREE.ADD "tvFiles", "nodeRoot", "nodeDoc", "docs"

CREATEMENU "ctxMenu"
ADDMENUITEM "ctxMenu", "Redraw shapes", "ctxRedraw"
ADDMENUITEM "ctxMenu", "Log a line", "ctxLog"
SETCONTEXTMENU "cvDemo", "ctxMenu"

' -- page 3: dialogs, windows, clipboard, dynamic state
WCONTROL wButton 16 16 190 28 pg3 "btnFileDialog"
SETTEXT "btnFileDialog", "File dialog..."
WCONTROL wButton 222 16 190 28 pg3 "btnColorDialog"
SETTEXT "btnColorDialog", "Color dialog..."
WCONTROL wButton 428 16 190 28 pg3 "btnFontDialog"
SETTEXT "btnFontDialog", "Font dialog..."
WCONTROL wButton 16 60 190 28 pg3 "btnInput"
SETTEXT "btnInput", "Input box..."
WCONTROL wButton 222 60 190 28 pg3 "btnModal"
SETTEXT "btnModal", "Modal window..."
WCONTROL wButton 428 60 190 28 pg3 "btnDynMenu"
SETTEXT "btnDynMenu", "Add menu item"
WCONTROL wButton 16 190 190 28 pg3 "btnAsk"
SETTEXT "btnAsk", "Ask dialog..."
WCONTROL wButton 222 190 190 28 pg3 "btnFolder"
SETTEXT "btnFolder", "Folder dialog..."

WCONTROL wButton 16 104 190 28 pg3 "btnDisable"
SETTEXT "btnDisable", "Disable greet"
WCONTROL wButton 222 104 190 28 pg3 "btnHide"
SETTEXT "btnHide", "Hide tree"
WCONTROL wButton 428 104 190 28 pg3 "btnShow"
SETTEXT "btnShow", "Show tree"

WCONTROL wButton 16 148 190 28 pg3 "btnCopy"
SETTEXT "btnCopy", "Copy to clipboard"
WCONTROL wButton 222 148 190 28 pg3 "btnPaste"
SETTEXT "btnPaste", "Paste below"
WCONTROL wEditbox 16 192 400 26 pg3 "txtPasteTarget"
WCONTROL wStatic 16 236 700 60 pg3 "lblInfo"
SETTEXT "lblInfo", "Drop files onto the window, press F1, right-click the canvas,\nresize the window - everything is logged on the Log tab."

' -- page 4: spinner, toggle, hyperlink, pickers
WCONTROL wStatic 16 20 110 22 pg4 "lblSpin"
SETTEXT "lblSpin", "Spinner:"
WCONTROL wSpinner 130 16 110 28 pg4 "spCount"
WCONTROL wToggle 270 16 150 28 pg4 "tbToggle"
SETTEXT "tbToggle", "Toggle me"
WCONTROL wHyperlink 16 60 320 26 pg4 "hlDocs"
SETTEXT "hlDocs", "ABasic on GitHub"
SETCONTROLPROP "hlDocs", "URL", "https://github.com/psychclerk/msb"
WCONTROL wStatic 16 104 110 22 pg4 "lblColor"
SETTEXT "lblColor", "Color:"
WCONTROL wColorPicker 130 100 110 28 pg4 "cpColor"
WCONTROL wStatic 16 148 110 22 pg4 "lblFile"
SETTEXT "lblFile", "File:"
WCONTROL wFilePicker 130 144 320 28 pg4 "fpFile"

' -- page 5: browser and markdown viewer
WCONTROL wEditbox 16 16 700 26 pg5 "txtUrl"
SETCONTROLPROP "txtUrl", "PLACEHOLDER", "https://example.com"
SETTEXT "txtUrl", "https://example.com"
WCONTROL wButton 724 14 80 28 pg5 "btnGo"
SETTEXT "btnGo", "Go"
WCONTROL wBrowser 16 52 836 210 pg5 "brView"
SETCONTROLPROP "brView", "URL", "https://example.com"
WCONTROL wMarkdown 16 276 836 226 pg5 "mdView"
SETTEXT "mdView", "# Markdown viewer\n\nThis is **bold**, this is *italic*, this is `code`.\n\n- first bullet\n- second bullet\n\n1. numbered one\n2. numbered two\n\nA [link](https://www.example.com)."

' ---------------------------------------------------------------- log + status
WCONTROL wEditarea 16 16 836 512 pg6 "txtLog"
SETTEXT "txtLog", "=== log ==="
STATUS.SETTEXT "mainWindow", "Ready"
STATUS.ADDPANEL "mainWindow", 220
STATUS.SETPANELTEXT "mainWindow", 0, "ticks: 0"

' ---------------------------------------------------------------- events
SUBID "mainWindow" ON CLOSE
    IF CONFIRM("Quit the demo?") = FALSE THEN
        EVENT.CANCEL = TRUE
    ENDIF
ENDSUB

SUBID "mainWindow" ON RESIZE
    ' fires while the user drags the frame; keeps the log busy
ENDSUB

SUBID "mainWindow" ON DROPFILES
    logLine("files dropped onto the window")
ENDSUB

HOTKEY "F1", "hkHelp"
SUBID "hkHelp" ON HOTKEY
    MESSAGEBOX "ABasic GUI demo - the full API tour.", "Help"
ENDSUB

SUBID "txtName" ON KEYDOWN
    IF EVENT.KEY = "RETURN" THEN
        logLine("greet: " + GETTEXT("txtName"))
    ENDIF
ENDSUB

SUBID "btnGreet" ON CLICK
    logLine("hello " + GETTEXT("txtName"))
ENDSUB

SUBID "rbRed" ON CLICK
    logLine("picked red")
ENDSUB

SUBID "rbGreen" ON CLICK
    logLine("picked green")
ENDSUB

SUBID "chkBold" ON CLICK
    logLine("bold: " + STR$(GETCONTROLPROP("chkBold", "CHECKED")))
ENDSUB

SUBID "tvFiles" ON SELECT
    logLine("tree node picked")
ENDSUB

SUBID "cvDemo" ON CLICK
    logLine("canvas clicked")
ENDSUB

SUBID "lbItems" ON SELECT
    logLine("list picked: " + EVENT.VALUE)
ENDSUB

SUBID "cbColor" ON SELECT
    logLine("combo picked: " + EVENT.VALUE)
ENDSUB

SUBID "dpWhen" ON CHANGE
    logLine("date: " + EVENT.VALUE)
ENDSUB

SUBID "tpWhen" ON CHANGE
    logLine("time: " + EVENT.VALUE)
ENDSUB

SUBID "ctxRedraw" ON CLICK
    RECT "cvDemo", 10, 10, 120, 80
    CIRCLE "cvDemo", 200, 60, 40
    logLine("redrawn")
ENDSUB

SUBID "ctxLog" ON CLICK
    logLine("context menu click")
ENDSUB

SUBID "tbHello" ON CLICK
    logLine("hello from the toolbar")
ENDSUB

SUBID "tbOpen" ON CLICK
    pickFile()
ENDSUB

SUBID "tbCopy" ON CLICK
    copyNote()
ENDSUB

SUBID "tbPaste" ON CLICK
    pasteNote()
ENDSUB

SUBID "tbAbout" ON CLICK
    showAbout()
ENDSUB

SUBID "btnFileDialog" ON CLICK
    pickFile()
ENDSUB

SUBID "btnColorDialog" ON CLICK
    DEFSTR color
    color = COLORDIALOG.CHOOSE()
    IF ISNULL(color) = FALSE THEN
        SETCONTROLPROP "txtLog", "BGCOLOR", color
        logLine("log background: " + color)
    ENDIF
ENDSUB

SUBID "btnFontDialog" ON CLICK
    DEFSTR font
    font = FONTDIALOG.CHOOSE()
    IF ISNULL(font) = FALSE THEN
        SETCONTROLPROP "txtLog", "FONT", font
        logLine("log font: " + font)
    ENDIF
ENDSUB

SUBID "btnInput" ON CLICK
    DEFSTR note
    note = INPUTBOX("Type a note:", "Input box")
    IF ISNULL(note) = FALSE THEN
        logLine("note: " + note)
    ENDIF
ENDSUB

SUBID "btnModal" ON CLICK
    openSubWindow()
ENDSUB

SUBID "btnAsk" ON CLICK
    DEFSTR answer
    answer = ASK("Save changes", "Do you want to save the changes?", "YESNOCANCEL", "WARNING")
    logLine("ask answered: " + answer)
ENDSUB

SUBID "btnFolder" ON CLICK
    DEFSTR folder
    folder = FILEDIALOG.FOLDER()
    IF ISNULL(folder) = FALSE THEN
        logLine("folder: " + folder)
    ENDIF
ENDSUB

SUBID "btnDynMenu" ON CLICK
    IF dynAdded THEN
        RETURN
    ENDIF
    INSERTMENUITEM "mainMenu.File", 0, "Dynamic item", "mDynamic"
    dynAdded = TRUE
    logLine("dynamic File item added")
ENDSUB

SUBID "mDynamic" ON CLICK
    logLine("dynamic item clicked - removing it again")
    REMOVEMENUITEM "mDynamic"
    dynAdded = FALSE
ENDSUB

SUBID "btnDisable" ON CLICK
    IF greetOn THEN
        DISABLECONTROL "btnGreet"
        SETTEXT "btnDisable", "Enable greet"
        greetOn = FALSE
        logLine("greet disabled")
    ELSE
        ENABLECONTROL "btnGreet"
        SETTEXT "btnDisable", "Disable greet"
        greetOn = TRUE
        logLine("greet enabled")
    ENDIF
ENDSUB

SUBID "btnHide" ON CLICK
    HIDECONTROL "tvFiles"
    logLine("tree hidden")
ENDSUB

SUBID "btnShow" ON CLICK
    SHOWCONTROL "tvFiles"
    logLine("tree shown")
ENDSUB

SUBID "btnCopy" ON CLICK
    copyNote()
ENDSUB

SUBID "btnPaste" ON CLICK
    pasteNote()
ENDSUB

SUBID "mHello" ON CLICK
    logLine("hello from the File menu")
ENDSUB

SUBID "mClear" ON CLICK
    SETTEXT "txtLog", "=== log ==="
ENDSUB

SUBID "mDark" ON CLICK
    THEME.SET "DARK"
    SETMENUCHECKED "mDark", TRUE
    SETMENUCHECKED "mLight", FALSE
    logLine("dark theme")
ENDSUB

SUBID "mLight" ON CLICK
    THEME.SET "LIGHT"
    SETMENUCHECKED "mDark", FALSE
    SETMENUCHECKED "mLight", TRUE
    logLine("light theme")
ENDSUB

SUBID "mToggle" ON CLICK
    IF buttonsOn THEN
        DISABLECONTROL "btnGreet"
        DISABLECONTROL "btnFileDialog"
        buttonsOn = FALSE
    ELSE
        ENABLECONTROL "btnGreet"
        ENABLECONTROL "btnFileDialog"
        buttonsOn = TRUE
    ENDIF
ENDSUB

SUBID "mAbout" ON CLICK
    showAbout()
ENDSUB

SUBID "spCount" ON CHANGE
    logLine("spinner: " + STR$(EVENT.VALUE))
ENDSUB

SUBID "tbToggle" ON CLICK
    logLine("toggle: " + STR$(GETCONTROLPROP("tbToggle", "CHECKED")))
ENDSUB

SUBID "hlDocs" ON CLICK
    logLine("hyperlink clicked")
ENDSUB

SUBID "cpColor" ON CHANGE
    logLine("color picked: " + GETCONTROLPROP("cpColor", "VALUE"))
ENDSUB

SUBID "fpFile" ON CHANGE
    logLine("file picked: " + GETCONTROLPROP("fpFile", "VALUE"))
ENDSUB

SUBID "btnGo" ON CLICK
    SETCONTROLPROP "brView", "URL", GETTEXT("txtUrl")
ENDSUB

SUBID "brView" ON LOADED
    logLine("page loaded")
ENDSUB

SUBID "tmDemo" ON TICK
    ticks = ticks + 1
    STATUS.SETPANELTEXT "mainWindow", 0, "ticks: " + STR$(ticks)
    SETCONTROLPROP "pbWork", "VALUE", GETCONTROLPROP("slVolume", "VALUE")
    SETTEXT "lblVol", "volume: " + STR$(GETCONTROLPROP("slVolume", "VALUE"))
ENDSUB

' ---------------------------------------------------------------- helpers
SUB logLine(message AS STRING)
    APPENDTEXT "txtLog", message + "\n"
    STATUS.SETPANELTEXT "mainWindow", 1, message
ENDSUB

SUB pickFile()
    DEFSTR path
    path = FILEDIALOG.OPEN("*.bas")
    IF path <> "" THEN
        logLine("picked " + path)
    ENDIF
ENDSUB

SUB copyNote()
    CLIPBOARD.SETTEXT "copied at tick " + STR$(ticks)
    logLine("clipboard set")
ENDSUB

SUB pasteNote()
    DEFSTR text
    text = CLIPBOARD.GETTEXT()
    SETTEXT "txtPasteTarget", text
    logLine("pasted: " + text)
ENDSUB

SUB showAbout()
    MESSAGEBOX "ABasic GUI demo - the full API tour.", "About"
ENDSUB

SUB openSubWindow()
    WIN "subWin" 340 200 "Modal sub-window"
    WCONTROL wStatic 16 16 300 24 "subWin" "lblSub"
    SETTEXT "lblSub", "Type a note, then Apply:"
    WCONTROL wEditbox 16 44 300 26 "subWin" "txtSub"
    WCONTROL wButton 16 84 130 28 "subWin" "btnApply"
    SETTEXT "btnApply", "Apply"
    WCONTROL wButton 186 84 130 28 "subWin" "btnCloseSub"
    SETTEXT "btnCloseSub", "Close"
    SETWINMODAL "subWin", TRUE
    SHOWWIN "subWin"
    CENTERWIN "subWin"
ENDSUB

SUBID "btnApply" ON CLICK
    logLine("sub-window note: " + GETTEXT("txtSub"))
ENDSUB

SUBID "btnCloseSub" ON CLICK
    SETWINMODAL "subWin", FALSE
    CLOSEWIN "subWin"
    logLine("modal sub-window closed")
ENDSUB

' ---------------------------------------------------------------- start
DEFINT ticks
DEFBOOL buttonsOn, greetOn, dynAdded
buttonsOn = TRUE
greetOn = TRUE
SETTEXT "dpWhen", DATE.FORMAT(DATE.TODAY, "%Y-%m-%d")
SETTEXT "tpWhen", TIME.FORMAT(TIME.NOW, "%H:%M:%S")
WCONTROL wTimer 0 0 0 0 0 "tmDemo"
TIMER.SETINTERVAL "tmDemo", 1000
TIMER.START "tmDemo"
SETWINDROP "mainWindow", TRUE
WAIT
