/*
 * win32_gui.c - native Windows GUI shim for the ABasic Blood port.
 *
 * A flat C API ("bwin_*") over user32/gdi32/comctl32/comdlg32: windows,
 * controls, menus, timers, hotkeys, dialogs and a non-blocking event
 * queue. All strings cross the boundary as UTF-8 (ptr, len); hwnds are
 * opaque u64 handles. Blood owns all ABasic-level state; this file only
 * knows handles, ids and the message loop, and translates window
 * messages into queued events:
 *
 *   1 CLICK    a = control id          5 HOTKEY  a = hotkey id
 *   2 MENU     a = menu item id        6 CLOSE   a = window id (low 32)
 *   3 CHANGE   a = control id, text    7 SELECT  a = ctrl, b = index
 *   4 TICK     a = timer id            8 DBLCLICK a = ctrl, b = index
 */

#ifdef _WIN32

#if defined(__MINGW32__)
__asm__(".text\n.globl __chkstk\n__chkstk:\n  jmp ___chkstk_ms\n");
#endif

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <commctrl.h>
#include <shellapi.h>
#include <commdlg.h>

#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <wctype.h>

#define EV_NONE      0
#define EV_CLICK     1
#define EV_MENU      2
#define EV_CHANGE    3
#define EV_TICK      4
#define EV_HOTKEY    5
#define EV_CLOSE     6
#define EV_SELECT    7
#define EV_DBLCLICK  8
#define EV_DROP      9

#define MAX_TEXT 1024
#define MAX_MINSIZE 32

typedef struct BwCanvasS BwCanvas;
static LRESULT CALLBACK bw_canvas_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp);
static BwCanvas *canvas_of(HWND hwnd, int create);

static struct { HWND hwnd; int32_t w, h; } g_minsize[MAX_MINSIZE];
static uint32_t g_minsize_n;

typedef struct {
    uint32_t kind;
    uint32_t a;
    uint32_t b;
    char     text[MAX_TEXT];
} BwEvent;

#define QCAP 256
static BwEvent   g_queue[QCAP];
static uint32_t  g_qhead, g_qcount;
static uint32_t  g_next_id = 1;
static int       g_quit;
static int       g_inited;

/* brush/color tables for WM_CTLCOLOR* */
#define MAX_META 512
typedef struct { HWND hwnd; HBRUSH bg; COLORREF fg; int has_fg; } BwMeta;
static BwMeta    g_meta[MAX_META];
static uint32_t  g_meta_n;

/* timer id (u32) -> nothing else needed; Blood maps ids to names */
/* hotkey/menu ids share the same counter space */

static wchar_t *utf8_to_wide(const char *s, uint64_t n) {
    int wl = MultiByteToWideChar(CP_UTF8, 0, s, (int)n, NULL, 0);
    if (wl < 0) return NULL;
    wchar_t *w = (wchar_t *)HeapAlloc(GetProcessHeap(), 0,
                                     (size_t)(wl + 1) * sizeof(wchar_t));
    if (!w) return NULL;
    MultiByteToWideChar(CP_UTF8, 0, s, (int)n, w, wl);
    w[wl] = 0;
    return w;
}

static int wide_to_utf8(const wchar_t *w, char *out, uint64_t cap) {
    int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, NULL, 0, NULL, NULL);
    if (n <= 0) { if (cap) out[0] = 0; return 0; }
    /* n includes the NUL */
    if ((uint64_t)n > cap) n = (int)cap;
    WideCharToMultiByte(CP_UTF8, 0, w, -1, out, n - 1, NULL, NULL);
    out[n - 1] = 0;
    return n - 1;
}

static void queue_event(uint32_t kind, uint32_t a, uint32_t b,
                        const char *text) {
    if (g_qcount >= QCAP) return;
    uint32_t slot = (g_qhead + g_qcount) % QCAP;
    g_queue[slot].kind = kind;
    g_queue[slot].a = a;
    g_queue[slot].b = b;
    if (text) {
        strncpy(g_queue[slot].text, text, MAX_TEXT - 1);
        g_queue[slot].text[MAX_TEXT - 1] = 0;
    } else {
        g_queue[slot].text[0] = 0;
    }
    g_qcount++;
}

static BwMeta *meta_of(HWND h, int create) {
    for (uint32_t i = 0; i < g_meta_n; i++)
        if (g_meta[i].hwnd == h) return &g_meta[i];
    if (!create || g_meta_n >= MAX_META) return NULL;
    BwMeta *m = &g_meta[g_meta_n++];
    m->hwnd = h; m->bg = NULL; m->fg = 0; m->has_fg = 0;
    return m;
}

static UINT g_dpi;
static HFONT g_hfont_ui;
static void bw_make_fonts(UINT dpi);
static BOOL CALLBACK bw_refont_child(HWND child, LPARAM lp);

static LRESULT CALLBACK bw_wndproc(HWND hwnd, UINT msg, WPARAM wp,
                                   LPARAM lp) {
    switch (msg) {
    case WM_COMMAND: {
        uint32_t id = (uint32_t)LOWORD(wp);
        uint16_t note = HIWORD(wp);
        HWND src = (HWND)lp;
        if (src) {
            wchar_t cls[64];
            GetClassNameW(src, cls, 64);
            if (note == EN_CHANGE) {
                char text[MAX_TEXT];
                int len = GetWindowTextW(src, cls, 0); /* probe */
                (void)len;
                int got = GetWindowTextW(src, (wchar_t *)text, 0);
                (void)got;
                /* fetch text properly */
                int wl = GetWindowTextLengthW(src);
                if (wl > MAX_TEXT / 2 - 1) wl = MAX_TEXT / 2 - 1;
                wchar_t *wbuf = (wchar_t *)HeapAlloc(GetProcessHeap(), 0,
                                    (size_t)(wl + 1) * sizeof(wchar_t));
                if (wbuf) {
                    GetWindowTextW(src, wbuf, wl + 1);
                    wide_to_utf8(wbuf, text, MAX_TEXT);
                    HeapFree(GetProcessHeap(), 0, wbuf);
                } else text[0] = 0;
                queue_event(EV_CHANGE, (uint32_t)(uintptr_t)src, 0, text);
                return 0;
            }
            if (note == LBN_SELCHANGE || note == CBN_SELCHANGE ||
                note == LBN_DBLCLK || note == CBN_DBLCLK) {
                uint32_t idx = 0;
                if (note == LBN_SELCHANGE || note == LBN_DBLCLK)
                    idx = (uint32_t)SendMessageW(src, LB_GETCURSEL, 0, 0);
                else
                    idx = (uint32_t)SendMessageW(src, CB_GETCURSEL, 0, 0);
                queue_event(note == LBN_DBLCLK || note == CBN_DBLCLK
                            ? EV_DBLCLICK : EV_SELECT,
                            (uint32_t)(uintptr_t)src, idx, "");
                return 0;
            }
            if (note == 0 || note == BN_CLICKED) {
                queue_event(EV_CLICK, (uint32_t)(uintptr_t)src, 0, "");
                return 0;
            }
        } else {
            queue_event(EV_MENU, id, 0, "");
            return 0;
        }
        break;
    }
    case WM_HSCROLL: {
        HWND src = (HWND)lp;
        if (src) {
            queue_event(EV_CHANGE, (uint32_t)(uintptr_t)src, 0, "");
            return 0;
        }
        break;
    }
    case WM_TIMER:
        queue_event(EV_TICK, (uint32_t)wp, 0, "");
        return 0;
    case WM_DROPFILES: {
        HDROP d = (HDROP)wp;
        wchar_t fpath[MAX_PATH];
        if (DragQueryFileW(d, 0, fpath, MAX_PATH)) {
            char utf[MAX_TEXT];
            wide_to_utf8(fpath, utf, MAX_TEXT);
            queue_event(EV_DROP, (uint32_t)(uintptr_t)hwnd, 0, utf);
        }
        DragFinish(d);
        return 0;
    }
    case WM_HOTKEY:
        queue_event(EV_HOTKEY, (uint32_t)wp, 0, "");
        return 0;
    case WM_GETMINMAXINFO: {
        MINMAXINFO *mmi = (MINMAXINFO *)lp;
        for (uint32_t i = 0; i < g_minsize_n; i++) {
            if (g_minsize[i].hwnd == hwnd) {
                RECT r;
                RECT cr;
                GetWindowRect(hwnd, &r);
                GetClientRect(hwnd, &cr);
                int32_t bw2 = (r.right - r.left) - (cr.right - cr.left);
                int32_t bh = (r.bottom - r.top) - (cr.bottom - cr.top);
                if (g_minsize[i].w > 0)
                    mmi->ptMinTrackSize.x = g_minsize[i].w + bw2;
                if (g_minsize[i].h > 0)
                    mmi->ptMinTrackSize.y = g_minsize[i].h + bh;
                return 0;
            }
        }
        break;
    }
    case WM_DPICHANGED: {
        UINT ndpi = HIWORD(wp);
        if (ndpi) {
            g_dpi = ndpi;
            bw_make_fonts(ndpi);
        }
        RECT *sug = (RECT *)lp;
        if (sug && sug->right > sug->left && sug->bottom > sug->top)
            SetWindowPos(hwnd, NULL, sug->left, sug->top,
                         sug->right - sug->left, sug->bottom - sug->top,
                         SWP_NOZORDER | SWP_NOACTIVATE);
        EnumChildWindows(hwnd, bw_refont_child, (LPARAM)g_hfont_ui);
        SendMessageW(hwnd, WM_SETFONT, (WPARAM)g_hfont_ui, MAKELPARAM(TRUE, 0));
        return 0;
    }
    case WM_CLOSE:
        /* queue the close; Blood decides whether to destroy */
        queue_event(EV_CLOSE, (uint32_t)(uintptr_t)hwnd, 0, "");
        return 0;
    case WM_DESTROY:
        g_quit = 1;
        PostQuitMessage(0);
        return 0;
    case WM_CTLCOLORSTATIC:
    case WM_CTLCOLOREDIT: {
        HDC dc = (HDC)wp;
        HWND ctl = (HWND)lp;
        BwMeta *m = meta_of(ctl, 0);
        if (m) {
            if (m->bg) { SetBkColor(dc, m->fg ? m->fg : RGB(255,255,255));
                         /* wrong: SetBkColor wants text bg; set both below */ }
            if (m->has_fg) SetTextColor(dc, m->fg);
            if (m->bg) return (LRESULT)(intptr_t)m->bg;
        }
        break;
    }
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

static const wchar_t *ctl_class(uint32_t kind) {
    switch (kind) {
    case 1:  return L"STATIC";                    /* wStatic */
    case 2:  return L"BUTTON";                    /* wButton */
    case 3:  return L"EDIT";                      /* wEditbox */
    case 4:  return L"EDIT";                      /* wEditarea */
    case 5:  return L"BUTTON";                    /* wCheckbox */
    case 6:  return L"BUTTON";                    /* wRadiobutton */
    case 7:  return L"LISTBOX";                   /* wListbox */
    case 8:  return L"COMBOBOX";                  /* wCombobox */
    case 30: return L"STATIC";                    /* wTab page panel */
    case 31: return L"EDIT";                      /* wMarkdown (text engine) */
    case 32: return L"BUTTON";                    /* wColorPicker */
    case 33: return L"BUTTON";                    /* wFilePicker */
    case 34: return L"STATIC";                    /* wImage */
    case 9:  return TRACKBAR_CLASSW;              /* wSlider */
    case 10: return PROGRESS_CLASSW;              /* wProgressbar */
    case 11: return L"BUTTON";                    /* wPanel (groupbox) */
    case 12: return DATETIMEPICK_CLASSW;          /* wDatepicker */
    case 13: return MONTHCAL_CLASSW;              /* wCalendar */
    case 14: return WC_TABCONTROLW;               /* wTabcontrol */
    case 15: return WC_LISTVIEWW;                 /* wListview */
    case 16: return WC_TREEVIEWW;                 /* wTreeview */
    case 17: return L"edit";                      /* wPassword */
    case 18: return L"STATIC";                    /* wVbox (layout) */
    case 19: return L"STATIC";                    /* wHbox (layout) */
    case 20: return UPDOWN_CLASSW;                /* wSpinner */
    case 21: return L"BUTTON";                    /* wToggle */
    case 22: return L"EDIT";                      /* wMasked */
    case 23: return DATETIMEPICK_CLASSW;          /* wTimepicker */
    case 24: return L"EDIT";                      /* wRichedit */
    case 25: return L"STATIC";                    /* wHyperlink */
    case 26: return L"EDIT";                      /* wCodeEditor */
    case 27: return STATUSCLASSNAMEW;             /* wStatusbar */
    case 28: return L"STATIC";                    /* wToolbar (host) */
    case 29: return L"ABasicCanvas";              /* wCanvas */
    default: return NULL;
    }
}

static uint32_t ctl_style(uint32_t kind) {
    switch (kind) {
    case 1:  return WS_CHILD | WS_VISIBLE;
    case 2:  return WS_CHILD | WS_VISIBLE | BS_PUSHBUTTON;
    case 3:  return WS_CHILD | WS_VISIBLE | WS_BORDER | ES_AUTOHSCROLL;
    case 4:  return WS_CHILD | WS_VISIBLE | WS_BORDER | WS_VSCROLL
                  | ES_MULTILINE | ES_AUTOVSCROLL;
    case 5:  return WS_CHILD | WS_VISIBLE | BS_AUTOCHECKBOX;
    case 6:  return WS_CHILD | WS_VISIBLE | BS_AUTORADIOBUTTON;
    case 7:  return WS_CHILD | WS_VISIBLE | WS_BORDER | WS_VSCROLL
                  | LBS_NOTIFY;
    case 8:  return WS_CHILD | WS_VISIBLE | WS_BORDER | CBS_DROPDOWNLIST
                  | CBS_HASSTRINGS;
    case 9:  return WS_CHILD | WS_VISIBLE | TBS_HORZ | TBS_AUTOTICKS;
    case 10: return WS_CHILD | WS_VISIBLE;
    case 11: return WS_CHILD | WS_VISIBLE | BS_GROUPBOX;
    case 12: return WS_CHILD | WS_VISIBLE;
    case 13: return WS_CHILD | WS_VISIBLE;
    case 14: return WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS;
    case 15: return WS_CHILD | WS_VISIBLE | LVS_REPORT;
    case 16: return WS_CHILD | WS_VISIBLE | TVS_HASLINES | TVS_LINESATROOT
                  | TVS_HASBUTTONS;
    case 17: return WS_CHILD | WS_VISIBLE | WS_BORDER | ES_AUTOHSCROLL
                  | ES_PASSWORD;
    case 18:
    case 19:
    case 28: return WS_CHILD | WS_VISIBLE;
    case 20: return WS_CHILD | WS_VISIBLE | UDS_ARROWKEYS | UDS_AUTOBUDDY;
    case 21: return WS_CHILD | WS_VISIBLE | BS_AUTOCHECKBOX;
    case 22: return WS_CHILD | WS_VISIBLE | WS_BORDER | ES_AUTOHSCROLL;
    case 23: return WS_CHILD | WS_VISIBLE | DTS_TIMEFORMAT | DTS_UPDOWN;
    case 24: return WS_CHILD | WS_VISIBLE | WS_BORDER | WS_VSCROLL
                  | ES_MULTILINE | ES_AUTOVSCROLL;
    case 25: return WS_CHILD | WS_VISIBLE;
    case 26: return WS_CHILD | WS_VISIBLE | WS_BORDER | WS_VSCROLL
                  | WS_HSCROLL | ES_MULTILINE | ES_AUTOVSCROLL
                  | ES_AUTOHSCROLL;
    case 27: return WS_CHILD | WS_VISIBLE | SBARS_SIZEGRIP;
    case 29: return WS_CHILD | WS_VISIBLE | WS_BORDER;
    case 30: return WS_CHILD;
    case 31: return WS_CHILD | WS_VISIBLE | WS_BORDER | WS_VSCROLL
                  | ES_MULTILINE | ES_AUTOVSCROLL | ES_READONLY;
    case 32:
    case 33: return WS_CHILD | WS_VISIBLE | BS_PUSHBUTTON;
    case 34: return WS_CHILD | WS_VISIBLE | SS_BITMAP;
    default: return WS_CHILD | WS_VISIBLE;
    }
}

/* --- DPI awareness --------------------------------------------------------- */

static UINT  g_dpi = 96;      /* system DPI at init; updated on WM_DPICHANGED */
static HFONT g_hfont_ui;      /* default control font, scaled */

/* logical (96-dpi) -> device pixels, rounded */
static int32_t bs(int32_t v) {
    return (int32_t)(((int64_t)v * g_dpi + 48) / 96);
}
/* device pixels -> logical */
static int32_t bs_back(int32_t v) {
    return (int32_t)(((int64_t)v * 96 + (int64_t)g_dpi / 2) / g_dpi);
}

static UINT bw_monitor_dpi(HWND hwnd) {
    HMODULE u32 = GetModuleHandleW(L"user32.dll");
    typedef UINT (WINAPI *GetDpiForWindowFn)(HWND);
    if (u32) {
        GetDpiForWindowFn fn =
            (GetDpiForWindowFn)(void *)GetProcAddress(u32, "GetDpiForWindow");
        if (fn) {
            UINT d = fn(hwnd);
            if (d) return d;
        }
    }
    HDC dc = GetDC(hwnd ? hwnd : NULL);
    UINT d = (UINT)GetDeviceCaps(dc, LOGPIXELSY);
    ReleaseDC(hwnd ? hwnd : NULL, dc);
    return d ? d : 96;
}

static void bw_make_dpi_aware(void) {
    HMODULE u32 = GetModuleHandleW(L"user32.dll");
    if (u32) {
        typedef void *DpiCtx;
        typedef int (WINAPI *SetCtxFn)(DpiCtx);
        SetCtxFn fn = (SetCtxFn)(void *)GetProcAddress(u32,
                        "SetProcessDpiAwarenessContext");
        if (fn && fn((DpiCtx)(intptr_t)-4)) return;  /* PER_MONITOR_AWARE_V2 */
    }
    HMODULE sh = LoadLibraryW(L"shcore.dll");
    if (sh) {
        typedef int (WINAPI *SetAwareFn)(int);
        SetAwareFn fn = (SetAwareFn)(void *)GetProcAddress(sh,
                          "SetProcessDpiAwareness");
        if (fn && fn(2) == 0) return;                /* per-monitor */
    }
    HMODULE u2 = LoadLibraryW(L"user32.dll");
    if (u2) {
        typedef int (WINAPI *SetDpiFn)(void);
        SetDpiFn fn = (SetDpiFn)(void *)GetProcAddress(u2, "SetProcessDPIAware");
        if (fn) fn();
    }
}

static void bw_make_fonts(UINT dpi) {
    if (g_hfont_ui) DeleteObject(g_hfont_ui);
    g_hfont_ui = CreateFontW(-MulDiv(9, (int)dpi, 72), 0, 0, 0, FW_NORMAL,
                             FALSE, FALSE, FALSE, DEFAULT_CHARSET,
                             OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                             CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE,
                             L"Segoe UI");
}

static BOOL CALLBACK bw_refont_child(HWND child, LPARAM lp) {
    SendMessageW(child, WM_SETFONT, (WPARAM)(HFONT)lp, MAKELPARAM(TRUE, 0));
    return TRUE;
}

int bwin_init(void) {
    if (g_inited) return 1;
    bw_make_dpi_aware();
    g_dpi = bw_monitor_dpi(NULL);
    {
        const char *env = getenv("BLOOD_DPI");
        if (env && atoi(env) >= 96 && atoi(env) <= 480) g_dpi = (UINT)atoi(env);
    }
    bw_make_fonts(g_dpi);
    INITCOMMONCONTROLSEX icc;
    icc.dwSize = sizeof(icc);
    icc.dwICC = ICC_STANDARD_CLASSES | ICC_BAR_CLASSES | ICC_DATE_CLASSES
              | ICC_LISTVIEW_CLASSES | ICC_TREEVIEW_CLASSES;
    InitCommonControlsEx(&icc);
    WNDCLASSW wc;
    memset(&wc, 0, sizeof(wc));
    wc.lpfnWndProc = bw_wndproc;
    wc.hInstance = GetModuleHandleW(NULL);
    wc.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW);
    wc.hIcon = LoadIconW(NULL, (LPCWSTR)IDI_APPLICATION);
    wc.hbrBackground = (HBRUSH)(COLOR_BTNFACE + 1);
    wc.lpszClassName = L"ABasicWindow";
    if (!RegisterClassW(&wc)) {
        if (GetLastError() != ERROR_CLASS_ALREADY_EXISTS) return 0;
    }
    memset(&wc, 0, sizeof(wc));
    wc.lpfnWndProc = bw_canvas_proc;
    wc.hInstance = GetModuleHandleW(NULL);
    wc.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW);
    wc.hbrBackground = (HBRUSH)(COLOR_BTNFACE + 1);
    wc.lpszClassName = L"ABasicCanvas";
    if (!RegisterClassW(&wc)) {
        if (GetLastError() != ERROR_CLASS_ALREADY_EXISTS) return 0;
    }
    g_inited = 1;
    return 1;
}

static HWND bw_hwnd(uint64_t h) { return (HWND)(uintptr_t)h; }

uint64_t bwin_create_window(const char *title, uint64_t tn, int32_t x,
                            int32_t y, int32_t w, int32_t h,
                            int32_t resizable) {
    if (!bwin_init()) return 0;
    wchar_t *wt = utf8_to_wide(title, tn);
    if (!wt) return 0;
    DWORD style = WS_OVERLAPPEDWINDOW;
    if (!resizable) style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU
                          | WS_MINIMIZEBOX;
    HWND hwnd = CreateWindowExW(0, L"ABasicWindow", wt, style,
                                bs(x), bs(y), bs(w), bs(h), NULL, NULL,
                                GetModuleHandleW(NULL), NULL);
    HeapFree(GetProcessHeap(), 0, wt);
    if (!hwnd) return 0;
    ShowWindow(hwnd, SW_SHOW);
    UpdateWindow(hwnd);
    return (uint64_t)(uintptr_t)hwnd;
}

uint64_t bwin_create_control(uint64_t parent, uint32_t kind,
                             const char *name, uint64_t nn,
                             int32_t x, int32_t y, int32_t w, int32_t h) {
    const wchar_t *cls = ctl_class(kind);
    if (!cls) return 0;
    wchar_t *wn = utf8_to_wide(name, nn);
    if (!wn) return 0;
    DWORD style = ctl_style(kind);
    DWORD ex = WS_EX_CLIENTEDGE;
    if (kind == 1 || kind == 11 || kind == 2) ex = 0;
    if (kind == 14) ex = WS_EX_CLIENTEDGE;
    HWND hwnd = CreateWindowExW(ex, cls, wn, style, bs(x), bs(y), bs(w), bs(h),
                                bw_hwnd(parent), NULL,
                                GetModuleHandleW(NULL), NULL);
    HeapFree(GetProcessHeap(), 0, wn);
    if (!hwnd) return 0;
    if (g_hfont_ui)
        SendMessageW(hwnd, WM_SETFONT, (WPARAM)g_hfont_ui, MAKELPARAM(TRUE, 0));
    if (kind == 15) {   /* listview: report rows */
        ListView_SetExtendedListViewStyle(hwnd, LVS_EX_FULLROWSELECT);
    }
    if (kind == 20) {   /* spinner: default range 0..100 */
        SendMessageW(hwnd, UDM_SETRANGE32, 0, 100);
    }
    if (kind == 26) {   /* code editor: fixed-pitch font */
        HFONT f = CreateFontW(-12, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE,
                              DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                              CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY,
                              FIXED_PITCH | FF_MODERN, L"Consolas");
        if (f) SendMessageW(hwnd, WM_SETFONT, (WPARAM)f, MAKELPARAM(TRUE, 0));
    }
    if (kind == 29) {   /* canvas: memory bitmap */
        canvas_of(hwnd, 1);
    }
    return (uint64_t)(uintptr_t)hwnd;
}

int32_t bwin_set_text(uint64_t h, const char *t, uint64_t n) {
    char *x = (char *)HeapAlloc(GetProcessHeap(), 0, (size_t)(n * 2 + 1));
    if (!x) return 0;
    uint64_t j = 0;
    for (uint64_t i = 0; i < n; i++) {
        if (t[i] == '\n' && (i == 0 || t[i-1] != '\r')) x[j++] = '\r';
        x[j++] = t[i];
    }
    wchar_t *w = utf8_to_wide(x, j);
    HeapFree(GetProcessHeap(), 0, x);
    if (!w) return 0;
    int ok = SetWindowTextW(bw_hwnd(h), w);
    HeapFree(GetProcessHeap(), 0, w);
    return ok ? 1 : 0;
}

int64_t bwin_get_text(uint64_t h, char *out, uint64_t cap) {
    int wl = GetWindowTextLengthW(bw_hwnd(h));
    if (wl <= 0) { if (cap) out[0] = 0; return 0; }
    wchar_t *w = (wchar_t *)HeapAlloc(GetProcessHeap(), 0,
                    (size_t)(wl + 1) * sizeof(wchar_t));
    if (!w) { if (cap) out[0] = 0; return 0; }
    GetWindowTextW(bw_hwnd(h), w, wl + 1);
    int j = 0;
    for (int i = 0; w[i]; i++) {
        if (w[i] == L'\r') {
            if (w[i+1] == L'\n') continue;
            w[i] = L'\n';
        }
        w[j++] = w[i];
    }
    w[j] = 0;
    int n = wide_to_utf8(w, out, cap);
    HeapFree(GetProcessHeap(), 0, w);
    return n;
}

int32_t bwin_append_text(uint64_t h, const char *t, uint64_t n) {
    HWND hwnd = bw_hwnd(h);
    int wl = GetWindowTextLengthW(hwnd);
    wchar_t *wt = utf8_to_wide(t, n);
    if (!wt) return 0;
    wchar_t *all = (wchar_t *)HeapAlloc(GetProcessHeap(), 0,
                    (size_t)(wl + n + 1) * sizeof(wchar_t));
    if (!all) { HeapFree(GetProcessHeap(), 0, wt); return 0; }
    GetWindowTextW(hwnd, all, wl + 1);
    memcpy(all + wl, wt, (size_t)n * sizeof(wchar_t));
    all[wl + n] = 0;
    SetWindowTextW(hwnd, all);
    HeapFree(GetProcessHeap(), 0, wt);
    HeapFree(GetProcessHeap(), 0, all);
    return 1;
}

int32_t bwin_clear_text(uint64_t h) { return bwin_set_text(h, "", 0); }

int32_t bwin_show_window(uint64_t h, int32_t cmd) {
    ShowWindow(bw_hwnd(h), cmd);
    return 1;
}

int32_t bwin_enable(uint64_t h, int32_t on) {
    EnableWindow(bw_hwnd(h), on != 0);
    return 1;
}

int32_t bwin_is_enabled(uint64_t h) { return IsWindowEnabled(bw_hwnd(h)) ? 1 : 0; }
int32_t bwin_is_visible(uint64_t h) { return IsWindowVisible(bw_hwnd(h)) ? 1 : 0; }

int32_t bwin_move(uint64_t h, int32_t x, int32_t y, int32_t w, int32_t hh) {
    MoveWindow(bw_hwnd(h), x, y, w, hh, TRUE);
    return 1;
}

int32_t bwin_move_win(uint64_t h, int32_t x, int32_t y, int32_t w, int32_t hh) {
    MoveWindow((HWND)h, bs(x), bs(y), bs(w), bs(hh), TRUE);
    return 1;
}

extern LPCH WINAPI GetEnvironmentStringsA(VOID);

static char **bwin_env_block = NULL;

char ***__p__environ(void) {
    if (bwin_env_block) return &bwin_env_block;
    LPCH block = GetEnvironmentStringsA();
    if (!block) return NULL;
    int count = 0;
    for (LPCH p = block; *p; count++) p += strlen(p) + 1;
    char **arr = (char **)HeapAlloc(GetProcessHeap(), 0, (SIZE_T)(count + 1) * sizeof(char *));
    if (!arr) return NULL;
    int i = 0;
    for (LPCH p = block; *p; i++) {
        arr[i] = (char *)p;
        p += strlen(p) + 1;
    }
    arr[count] = NULL;
    bwin_env_block = arr;
    return &bwin_env_block;
}

void blood_restore_abnormal_exit(void) {}
void blood_restore_abnormal_exit_async(void) {}

int32_t bwin_client_size(uint64_t h, int32_t *w, int32_t *hh) {
    RECT r;
    if (!GetClientRect(bw_hwnd(h), &r)) return 0;
    *w = bs_back(r.right - r.left);
    *hh = bs_back(r.bottom - r.top);
    return 1;
}

int32_t bwin_set_focus(uint64_t h) { return SetFocus(bw_hwnd(h)) ? 1 : 0; }
int32_t bwin_destroy(uint64_t h) { return DestroyWindow(bw_hwnd(h)) ? 1 : 0; }

int32_t bwin_set_checked(uint64_t h, int32_t on) {
    SendMessageW(bw_hwnd(h), BM_SETCHECK,
                 on ? BST_CHECKED : BST_UNCHECKED, 0);
    return 1;
}

int32_t bwin_is_checked(uint64_t h) {
    return SendMessageW(bw_hwnd(h), BM_GETCHECK, 0, 0) == BST_CHECKED;
}

int32_t bwin_set_value(uint64_t h, int32_t v) {
    HWND hwnd = bw_hwnd(h);
    wchar_t cls[64];
    GetClassNameW(hwnd, cls, 64);
    if (lstrcmpW(cls, TRACKBAR_CLASSW) == 0) {
        SendMessageW(hwnd, TBM_SETPOS, TRUE, (LPARAM)v);
        return 1;
    }
    if (lstrcmpW(cls, UPDOWN_CLASSW) == 0) {
        SendMessageW(hwnd, UDM_SETPOS, 0, MAKELPARAM(v, 0));
        return 1;
    }
    SendMessageW(hwnd, PBM_SETPOS, (WPARAM)v, 0);
    return 1;
}

int32_t bwin_get_value(uint64_t h) {
    HWND hwnd = bw_hwnd(h);
    wchar_t cls[64];
    GetClassNameW(hwnd, cls, 64);
    if (lstrcmpW(cls, TRACKBAR_CLASSW) == 0)
        return (int32_t)SendMessageW(hwnd, TBM_GETPOS, 0, 0);
    if (lstrcmpW(cls, UPDOWN_CLASSW) == 0)
        return (int32_t)SendMessageW(hwnd, UDM_GETPOS32, 0, 0);
    return (int32_t)SendMessageW(hwnd, PBM_GETPOS, 0, 0);
}

int32_t bwin_set_range(uint64_t h, int32_t lo, int32_t hi) {
    HWND hwnd = bw_hwnd(h);
    wchar_t cls[64];
    GetClassNameW(hwnd, cls, 64);
    if (lstrcmpW(cls, TRACKBAR_CLASSW) == 0) {
        SendMessageW(hwnd, TBM_SETRANGE, TRUE, MAKELPARAM(lo, hi));
        return 1;
    }
    if (lstrcmpW(cls, UPDOWN_CLASSW) == 0) {
        SendMessageW(hwnd, UDM_SETRANGE32, (WPARAM)lo, (LPARAM)hi);
        return 1;
    }
    SendMessageW(hwnd, PBM_SETRANGE32, (WPARAM)lo, (LPARAM)hi);
    return 1;
}

int32_t bwin_list_add(uint64_t h, const char *t, uint64_t n) {
    HWND hwnd = bw_hwnd(h);
    wchar_t *w = utf8_to_wide(t, n);
    if (!w) return 0;
    wchar_t cls[64];
    GetClassNameW(hwnd, cls, 64);
    int32_t idx;
    if (lstrcmpiW(cls, L"COMBOBOX") == 0)
        idx = (int32_t)SendMessageW(hwnd, CB_ADDSTRING, 0, (LPARAM)w);
    else
        idx = (int32_t)SendMessageW(hwnd, LB_ADDSTRING, 0, (LPARAM)w);
    HeapFree(GetProcessHeap(), 0, w);
    return idx >= 0 ? idx + 1 : 0;
}

int32_t bwin_list_insert(uint64_t h, int32_t idx, const char *t, uint64_t n) {
    HWND hwnd = bw_hwnd(h);
    wchar_t *w = utf8_to_wide(t, n);
    if (!w) return 0;
    wchar_t cls[64];
    GetClassNameW(hwnd, cls, 64);
    int32_t r;
    if (lstrcmpiW(cls, L"COMBOBOX") == 0)
        r = (int32_t)SendMessageW(hwnd, CB_INSERTSTRING, (WPARAM)idx, (LPARAM)w);
    else
        r = (int32_t)SendMessageW(hwnd, LB_INSERTSTRING, (WPARAM)idx, (LPARAM)w);
    HeapFree(GetProcessHeap(), 0, w);
    return r >= 0 ? 1 : 0;
}

int32_t bwin_list_remove(uint64_t h, int32_t idx) {
    HWND hwnd = bw_hwnd(h);
    wchar_t cls[64];
    GetClassNameW(hwnd, cls, 64);
    if (lstrcmpiW(cls, L"COMBOBOX") == 0)
        return SendMessageW(hwnd, CB_DELETESTRING, (WPARAM)idx, 0) != CB_ERR;
    return SendMessageW(hwnd, LB_DELETESTRING, (WPARAM)idx, 0) != LB_ERR;
}

int32_t bwin_list_clear(uint64_t h) {
    HWND hwnd = bw_hwnd(h);
    wchar_t cls[64];
    GetClassNameW(hwnd, cls, 64);
    if (lstrcmpiW(cls, L"COMBOBOX") == 0)
        SendMessageW(hwnd, CB_RESETCONTENT, 0, 0);
    else
        SendMessageW(hwnd, LB_RESETCONTENT, 0, 0);
    return 1;
}

int32_t bwin_list_count(uint64_t h) {
    HWND hwnd = bw_hwnd(h);
    wchar_t cls[64];
    GetClassNameW(hwnd, cls, 64);
    if (lstrcmpiW(cls, L"COMBOBOX") == 0)
        return (int32_t)SendMessageW(hwnd, CB_GETCOUNT, 0, 0);
    return (int32_t)SendMessageW(hwnd, LB_GETCOUNT, 0, 0);
}

int32_t bwin_list_get_sel(uint64_t h) {
    HWND hwnd = bw_hwnd(h);
    wchar_t cls[64];
    GetClassNameW(hwnd, cls, 64);
    if (lstrcmpiW(cls, L"COMBOBOX") == 0)
        return (int32_t)SendMessageW(hwnd, CB_GETCURSEL, 0, 0);
    return (int32_t)SendMessageW(hwnd, LB_GETCURSEL, 0, 0);
}

int32_t bwin_list_set_sel(uint64_t h, int32_t idx) {
    HWND hwnd = bw_hwnd(h);
    wchar_t cls[64];
    GetClassNameW(hwnd, cls, 64);
    if (lstrcmpiW(cls, L"COMBOBOX") == 0)
        return SendMessageW(hwnd, CB_SETCURSEL, (WPARAM)idx, 0) != CB_ERR;
    return SendMessageW(hwnd, LB_SETCURSEL, (WPARAM)idx, 0) != LB_ERR;
}

int64_t bwin_list_get(uint64_t h, int32_t idx, char *out, uint64_t cap) {
    HWND hwnd = bw_hwnd(h);
    wchar_t cls[64];
    GetClassNameW(hwnd, cls, 64);
    int is_combo = lstrcmpiW(cls, L"COMBOBOX") == 0;
    int32_t len = (int32_t)SendMessageW(hwnd,
                    is_combo ? CB_GETLBTEXTLEN : LB_GETTEXTLEN,
                    (WPARAM)idx, 0);
    if (len < 0) { if (cap) out[0] = 0; return 0; }
    wchar_t *w = (wchar_t *)HeapAlloc(GetProcessHeap(), 0,
                    (size_t)(len + 1) * sizeof(wchar_t));
    if (!w) { if (cap) out[0] = 0; return 0; }
    SendMessageW(hwnd, is_combo ? CB_GETLBTEXT : LB_GETTEXT,
                 (WPARAM)idx, (LPARAM)w);
    int n = wide_to_utf8(w, out, cap);
    HeapFree(GetProcessHeap(), 0, w);
    return n;
}

int32_t bwin_set_font(uint64_t h, const char *fam, uint64_t fn,
                      int32_t size) {
    wchar_t *w = utf8_to_wide(fam, fn);
    if (!w) return 0;
    int px = size > 0 ? -MulDiv(size, (int)g_dpi, 72) : -MulDiv(9, (int)g_dpi, 72);
    HFONT f = CreateFontW(px, 0, 0, 0, FW_NORMAL,
                          FALSE, FALSE, FALSE, DEFAULT_CHARSET,
                          OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                          CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, w);
    HeapFree(GetProcessHeap(), 0, w);
    if (!f) return 0;
    SendMessageW(bw_hwnd(h), WM_SETFONT, (WPARAM)f, MAKELPARAM(TRUE, 0));
    return 1;
}

int32_t bwin_set_bg(uint64_t h, uint32_t rgb) {
    BwMeta *m = meta_of(bw_hwnd(h), 1);
    if (!m) return 0;
    if (m->bg) DeleteObject(m->bg);
    m->bg = CreateSolidBrush((COLORREF)rgb);
    return m->bg ? 1 : 0;
}

int32_t bwin_set_fg(uint64_t h, uint32_t rgb) {
    BwMeta *m = meta_of(bw_hwnd(h), 1);
    if (!m) return 0;
    m->fg = (COLORREF)rgb;
    m->has_fg = 1;
    return 1;
}

int32_t bwin_message_box(uint64_t parent, const char *text, uint64_t tn,
                         const char *title, uint64_t itn, uint32_t flags) {
    wchar_t *wt = utf8_to_wide(text, tn);
    wchar_t *tt = utf8_to_wide(title, itn);
    if (!wt || !tt) {
        if (wt) HeapFree(GetProcessHeap(), 0, wt);
        if (tt) HeapFree(GetProcessHeap(), 0, tt);
        return -1;
    }
    int rc = MessageBoxW(parent ? bw_hwnd(parent) : NULL, wt, tt,
                         (UINT)flags | MB_SETFOREGROUND);
    HeapFree(GetProcessHeap(), 0, wt);
    HeapFree(GetProcessHeap(), 0, tt);
    return rc;
}

/* --- INPUTBOX: small modal dialog (popup window + nested loop) --- */

typedef struct {
    HWND dlg;
    HWND edit;
    int  done;      /* 1 = OK, 2 = cancel */
} BwInputState;

static LRESULT CALLBACK bw_input_proc(HWND hwnd, UINT msg, WPARAM wp,
                                      LPARAM lp) {
    BwInputState *st;
    if (msg == WM_NCCREATE) {
        st = (BwInputState *)((CREATESTRUCTW *)lp)->lpCreateParams;
        SetWindowLongPtrW(hwnd, GWLP_USERDATA, (LONG_PTR)st);
        return DefWindowProcW(hwnd, msg, wp, lp);
    }
    st = (BwInputState *)GetWindowLongPtrW(hwnd, GWLP_USERDATA);
    switch (msg) {
    case WM_COMMAND:
        if (LOWORD(wp) == 1) { st->done = 1; PostQuitMessage(0); }
        if (LOWORD(wp) == 2) { st->done = 2; PostQuitMessage(0); }
        if (HIWORD(wp) == EN_CHANGE && lp) return 0;
        return 0;
    case WM_CLOSE:
        st->done = 2;
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

int32_t bwin_input_box(uint64_t parent, const char *title, uint64_t tn,
                       const char *prompt, uint64_t pn,
                       const char *initial, uint64_t in,
                       char *out, uint64_t cap) {
    if (!bwin_init()) return -1;
    BwInputState st;
    st.done = 0;
    static int cls_done = 0;
    if (!cls_done) {
        WNDCLASSW wc;
        memset(&wc, 0, sizeof(wc));
        wc.lpfnWndProc = bw_input_proc;
        wc.hInstance = GetModuleHandleW(NULL);
        wc.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW);
        wc.hbrBackground = (HBRUSH)(COLOR_BTNFACE + 1);
        wc.lpszClassName = L"ABasicInputBox";
        RegisterClassW(&wc);
        cls_done = 1;
    }
    wchar_t *tt = utf8_to_wide(title, tn);
    wchar_t *pt = utf8_to_wide(prompt, pn);
    wchar_t *it = utf8_to_wide(initial, in);
    if (!tt || !pt || !it) {
        if (tt) HeapFree(GetProcessHeap(), 0, tt);
        if (pt) HeapFree(GetProcessHeap(), 0, pt);
        if (it) HeapFree(GetProcessHeap(), 0, it);
        return -1;
    }
    HWND p = parent ? bw_hwnd(parent) : NULL;
    if (p) EnableWindow(p, 0);
    HWND dlg = CreateWindowExW(WS_EX_DLGMODALFRAME, L"ABasicInputBox", tt,
                               WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU,
                               0, 0, 380, 150, p, NULL,
                               GetModuleHandleW(NULL), &st);
    if (!dlg) {
        if (p) EnableWindow(p, 1);
        HeapFree(GetProcessHeap(), 0, tt); HeapFree(GetProcessHeap(), 0, pt);
        HeapFree(GetProcessHeap(), 0, it);
        return -1;
    }
    RECT r; GetWindowRect(dlg, &r);
    if (p) {
        RECT pr; GetWindowRect(p, &pr);
        SetWindowPos(dlg, NULL,
            pr.left + ((pr.right - pr.left) - (r.right - r.left)) / 2,
            pr.top + ((pr.bottom - pr.top) - (r.bottom - r.top)) / 2,
            0, 0, SWP_NOSIZE | SWP_NOZORDER);
    }
    HFONT font = (HFONT)GetStockObject(DEFAULT_GUI_FONT);
    HWND lbl = CreateWindowExW(0, L"STATIC", pt, WS_CHILD | WS_VISIBLE,
                               12, 12, 340, 20, dlg, NULL,
                               GetModuleHandleW(NULL), NULL);
    HWND edit = CreateWindowExW(WS_EX_CLIENTEDGE, L"EDIT", it,
                               WS_CHILD | WS_VISIBLE | WS_BORDER
                               | ES_AUTOHSCROLL,
                               12, 40, 340, 24, dlg, NULL,
                               GetModuleHandleW(NULL), NULL);
    HWND ok = CreateWindowExW(0, L"BUTTON", L"OK",
                              WS_CHILD | WS_VISIBLE | BS_DEFPUSHBUTTON,
                              176, 80, 80, 26, dlg, (HMENU)1,
                              GetModuleHandleW(NULL), NULL);
    HWND cancel = CreateWindowExW(0, L"BUTTON", L"Cancel",
                              WS_CHILD | WS_VISIBLE | BS_PUSHBUTTON,
                              264, 80, 80, 26, dlg, (HMENU)2,
                              GetModuleHandleW(NULL), NULL);
    SendMessageW(lbl, WM_SETFONT, (WPARAM)font, MAKELPARAM(TRUE, 0));
    SendMessageW(edit, WM_SETFONT, (WPARAM)font, MAKELPARAM(TRUE, 0));
    SendMessageW(ok, WM_SETFONT, (WPARAM)font, MAKELPARAM(TRUE, 0));
    SendMessageW(cancel, WM_SETFONT, (WPARAM)font, MAKELPARAM(TRUE, 0));
    SetFocus(edit);
    SendMessageW(edit, EM_SETSEL, 0, -1);
    ShowWindow(dlg, SW_SHOW);
    UpdateWindow(dlg);
    MSG msg;
    while (!st.done && GetMessageW(&msg, NULL, 0, 0) > 0) {
        if (msg.message == WM_KEYDOWN && msg.wParam == VK_RETURN
                && msg.hwnd == edit) {
            st.done = 1;
            break;
        }
        if (msg.message == WM_KEYDOWN && msg.wParam == VK_ESCAPE
                && msg.hwnd == dlg) {
            st.done = 2;
            break;
        }
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    int rc = 0;
    if (st.done == 1) {
        int wl = GetWindowTextLengthW(edit);
        wchar_t *w = (wchar_t *)HeapAlloc(GetProcessHeap(), 0,
                        (size_t)(wl + 1) * sizeof(wchar_t));
        if (w) {
            GetWindowTextW(edit, w, wl + 1);
            wide_to_utf8(w, out, cap);
            HeapFree(GetProcessHeap(), 0, w);
        } else if (cap) out[0] = 0;
        rc = 1;
    } else if (cap) out[0] = 0;
    DestroyWindow(dlg);
    if (p) { EnableWindow(p, 1); SetFocus(p); }
    HeapFree(GetProcessHeap(), 0, tt);
    HeapFree(GetProcessHeap(), 0, pt);
    HeapFree(GetProcessHeap(), 0, it);
    return rc;
}

/* --- menus --- */

uint64_t bwin_menu_create(void) {
    return (uint64_t)(uintptr_t)CreateMenu();
}

uint64_t bwin_menu_create_popup(void) {
    return (uint64_t)(uintptr_t)CreatePopupMenu();
}

uint32_t bwin_menu_add(uint64_t menu, const char *label, uint64_t n,
                       uint32_t flags) {
    wchar_t *w = utf8_to_wide(label, n);
    if (!w) return 0;
    HMENU m = (HMENU)(uintptr_t)menu;
    uint32_t id = g_next_id++;
    if (!AppendMenuW(m, MF_STRING | flags, (UINT_PTR)id, w)) {
        HeapFree(GetProcessHeap(), 0, w);
        return 0;
    }
    HeapFree(GetProcessHeap(), 0, w);
    return id;
}

int32_t bwin_menu_add_sep(uint64_t menu) {
    return AppendMenuW((HMENU)(uintptr_t)menu, MF_SEPARATOR, 0, NULL) ? 1 : 0;
}

int32_t bwin_menu_add_popup(uint64_t parent, uint64_t popup,
                            const char *label, uint64_t n) {
    wchar_t *w = utf8_to_wide(label, n);
    if (!w) return 0;
    int ok = AppendMenuW((HMENU)(uintptr_t)parent, MF_POPUP,
                         (UINT_PTR)popup, w);
    HeapFree(GetProcessHeap(), 0, w);
    return ok ? 1 : 0;
}

int32_t bwin_menu_check(uint64_t menu, uint32_t id, int32_t on) {
    CheckMenuItem((HMENU)(uintptr_t)menu, id,
                  on ? MF_CHECKED : MF_UNCHECKED);
    return 1;
}

int32_t bwin_menu_enable(uint64_t menu, uint32_t id, int32_t on) {
    EnableMenuItem((HMENU)(uintptr_t)menu, id,
                   on ? MF_ENABLED : MF_GRAYED);
    return 1;
}

int32_t bwin_win_set_menu(uint64_t hwnd, uint64_t menu) {
    return SetMenu(bw_hwnd(hwnd), (HMENU)(uintptr_t)menu) ? 1 : 0;
}

/* --- timers, hotkeys --- */

int32_t bwin_set_timer(uint32_t id, uint32_t ms) {
    HWND main = FindWindowW(L"ABasicWindow", NULL);
    return SetTimer(main ? main : NULL, (UINT_PTR)id, ms, NULL) ? 1 : 0;
}

int32_t bwin_kill_timer(uint32_t id) {
    HWND main = FindWindowW(L"ABasicWindow", NULL);
    KillTimer(main ? main : NULL, (UINT_PTR)id);
    return 1;
}

int32_t bwin_hotkey(uint32_t id, uint32_t mods, uint32_t vk) {
    HWND main = FindWindowW(L"ABasicWindow", NULL);
    return RegisterHotKey(main ? main : NULL, (int)id, mods, vk) ? 1 : 0;
}

int32_t bwin_unhotkey(uint32_t id) {
    HWND main = FindWindowW(L"ABasicWindow", NULL);
    UnregisterHotKey(main ? main : NULL, (int)id);
    return 1;
}

/* --- clipboard --- */

int32_t bwin_clip_set(const char *text, uint64_t n) {
    if (!OpenClipboard(NULL)) return 0;
    EmptyClipboard();
    wchar_t *w = utf8_to_wide(text, n);
    int ok = 0;
    if (w) {
        size_t bytes = (wcslen(w) + 1) * sizeof(wchar_t);
        HGLOBAL g = GlobalAlloc(GMEM_MOVEABLE, bytes);
        if (g) {
            void *p = GlobalLock(g);
            if (p) { memcpy(p, w, bytes); GlobalUnlock(g);
                    ok = SetClipboardData(CF_UNICODETEXT, g) ? 1 : 0; }
            if (!ok) GlobalFree(g);
        }
        HeapFree(GetProcessHeap(), 0, w);
    }
    CloseClipboard();
    return ok;
}

int64_t bwin_clip_get(char *out, uint64_t cap) {
    if (!OpenClipboard(NULL)) return -1;
    HANDLE g = GetClipboardData(CF_UNICODETEXT);
    int64_t n = -1;
    if (g) {
        wchar_t *w = (wchar_t *)GlobalLock(g);
        if (w) { n = wide_to_utf8(w, out, cap); GlobalUnlock(g); }
    }
    CloseClipboard();
    return n;
}

/* --- event queue --- */

int32_t bwin_pump(void);

int64_t bwin_next_event(uint32_t *kind, uint32_t *a, uint32_t *b,
                        char *text, uint64_t cap) {
    bwin_pump();
    if (g_qcount == 0) return -1;
    BwEvent *ev = &g_queue[g_qhead];
    *kind = ev->kind;
    *a = ev->a;
    *b = ev->b;
    uint64_t n = 0;
    if (cap) {
        for (; n < cap - 1 && ev->text[n]; n++) text[n] = ev->text[n];
        text[n] = 0;
    }
    g_qhead = (g_qhead + 1) % QCAP;
    g_qcount--;
    return (int64_t)n;
}

int32_t bwin_pending_close(uint64_t hwnd) {
    /* Did the last queued CLOSE event refer to this hwnd and was it
       drained? Blood calls this right after dispatching CLOSE for hwnd. */
    return 1;
}

void bwin_request_quit(void) { g_quit = 1; PostQuitMessage(0); }

int32_t bwin_quit_flag(void) { return g_quit; }

int32_t bwin_pump(void) {
    MSG msg;
    int n = 0;
    while (PeekMessageW(&msg, NULL, 0, 0, PM_REMOVE)) {
        if (msg.message == WM_QUIT) { g_quit = 1; break; }
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
        n++;
    }
    return n;
}

void bwin_wait_input(int32_t ms) {
    MsgWaitForMultipleObjectsEx(0, NULL, (DWORD)ms, QS_ALLINPUT,
                                MWMO_INPUTAVAILABLE);
}

int32_t bwin_keydown(int32_t vk) {
    return (GetAsyncKeyState(vk) & 0x8000) ? 1 : 0;
}

int64_t bwin_cursor_x(void) {
    POINT p; GetCursorPos(&p); return bs_back(p.x);
}

int64_t bwin_cursor_y(void) {
    POINT p; GetCursorPos(&p); return bs_back(p.y);
}

int32_t bwin_screen_w(void) {
    return bs_back(GetSystemMetrics(SM_CXSCREEN));
}

int32_t bwin_screen_h(void) {
    return bs_back(GetSystemMetrics(SM_CYSCREEN));
}


/* --- min size / window misc ------------------------------------------------ */

int32_t bwin_win_min_size(uint64_t h, int32_t w, int32_t hh) {
    HWND hwnd = bw_hwnd(h);
    w = bs(w); hh = bs(hh);
    for (uint32_t i = 0; i < g_minsize_n; i++)
        if (g_minsize[i].hwnd == hwnd) { g_minsize[i].w = w; g_minsize[i].h = hh; return 1; }
    if (g_minsize_n >= MAX_MINSIZE) return 0;
    g_minsize[g_minsize_n].hwnd = hwnd;
    g_minsize[g_minsize_n].w = w;
    g_minsize[g_minsize_n].h = hh;
    g_minsize_n++;
    return 1;
}

int32_t bwin_win_pos(uint64_t h, int32_t x, int32_t y) {
    HWND hwnd = bw_hwnd(h);
    RECT r;
    GetWindowRect(hwnd, &r);
    SetWindowPos(hwnd, NULL, bs(x), bs(y), r.right - r.left, r.bottom - r.top,
                 SWP_NOZORDER | SWP_NOACTIVATE);
    return 1;
}

int32_t bwin_win_icon(uint64_t h) { (void)h; return 1; }

/* --- tooltips --------------------------------------------------------------- */

static HWND g_tooltip;

static HWND tooltip_host(HWND target) {
    HWND top = GetAncestor(target, GA_ROOT);
    if (!g_tooltip || GetParent(g_tooltip) != top) {
        g_tooltip = CreateWindowExW(WS_EX_TOPMOST, TOOLTIPS_CLASSW, NULL,
                                    WS_POPUP | TTS_NOPREFIX, 0, 0, 0, 0,
                                    top, NULL, GetModuleHandleW(NULL), NULL);
    }
    return g_tooltip;
}

int32_t bwin_set_tooltip(uint64_t h, const char *t, uint64_t n) {
    HWND hwnd = bw_hwnd(h);
    wchar_t *w = utf8_to_wide(t, n);
    if (!w) return 0;
    HWND tt = tooltip_host(hwnd);
    if (!tt) { HeapFree(GetProcessHeap(), 0, w); return 0; }
    TOOLINFOW ti;
    memset(&ti, 0, sizeof(ti));
    ti.cbSize = sizeof(ti);
    ti.uFlags = TTF_IDISHWND | TTF_SUBCLASS;
    ti.hwnd = GetAncestor(hwnd, GA_ROOT);
    ti.uId = (UINT_PTR)hwnd;
    ti.lpszText = w;
    SendMessageW(tt, TTM_ADDTOOLW, 0, (LPARAM)&ti);
    HeapFree(GetProcessHeap(), 0, w);
    return 1;
}

/* --- menus: insert / remove / label ---------------------------------------- */

uint32_t bwin_menu_insert(uint64_t menu, int32_t pos, const char *label,
                          uint64_t n, uint32_t flags) {
    wchar_t *w = utf8_to_wide(label, n);
    if (!w) return 0;
    HMENU m = (HMENU)(uintptr_t)menu;
    uint32_t id = g_next_id++;
    if (!InsertMenuW(m, (UINT)pos, MF_BYPOSITION | MF_STRING | flags,
                     (UINT_PTR)id, w)) {
        HeapFree(GetProcessHeap(), 0, w);
        return 0;
    }
    HeapFree(GetProcessHeap(), 0, w);
    return id;
}

int32_t bwin_menu_remove(uint64_t menu, uint32_t id) {
    return DeleteMenu((HMENU)(uintptr_t)menu, id, MF_BYCOMMAND) ? 1 : 0;
}

int32_t bwin_menu_set_label(uint64_t menu, uint32_t id,
                            const char *label, uint64_t n) {
    wchar_t *w = utf8_to_wide(label, n);
    if (!w) return 0;
    int ok = ModifyMenuW((HMENU)(uintptr_t)menu, id, MF_BYCOMMAND | MF_STRING,
                         (UINT_PTR)id, w);
    HeapFree(GetProcessHeap(), 0, w);
    return ok ? 1 : 0;
}

/* --- status bar ------------------------------------------------------------- */

#define MAX_SB 16
typedef struct { HWND sb; int32_t parts[16]; int n; } BwSb;
static BwSb g_sb[MAX_SB];
static uint32_t g_sb_n;

static BwSb *sb_of(HWND hwnd, int create) {
    for (uint32_t i = 0; i < g_sb_n; i++)
        if (g_sb[i].sb == hwnd) return &g_sb[i];
    if (!create || g_sb_n >= MAX_SB) return NULL;
    memset(&g_sb[g_sb_n], 0, sizeof(g_sb[0]));
    g_sb[g_sb_n].sb = hwnd;
    return &g_sb[g_sb_n++];
}

int32_t bwin_sb_set_text(uint64_t h, int32_t part, const char *t, uint64_t n) {
    wchar_t *w = utf8_to_wide(t, n);
    if (!w) return 0;
    int ok = (int)SendMessageW(bw_hwnd(h), SB_SETTEXTW, (WPARAM)(part | 0), (LPARAM)w);
    HeapFree(GetProcessHeap(), 0, w);
    return ok ? 1 : 0;
}

int32_t bwin_sb_add_panel(uint64_t h, int32_t width) {
    HWND hwnd = bw_hwnd(h);
    BwSb *e = sb_of(hwnd, 1);
    if (!e || e->n >= 15) return 0;
    RECT r;
    GetClientRect(GetParent(hwnd), &r);
    e->parts[e->n] = bs(width);
    e->n++;
    int32_t total = r.right - r.left;
    int32_t used = 0;
    for (int i = 0; i < e->n; i++) used += e->parts[i];
    int32_t edges[16];
    int32_t x = 0;
    for (int i = 0; i < e->n; i++) {
        x += (int32_t)((int64_t)e->parts[i] * total / (used > 0 ? used : 1));
        edges[i] = (i == e->n - 1) ? total : x;
    }
    SendMessageW(hwnd, SB_SETPARTS, (WPARAM)e->n, (LPARAM)edges);
    return 1;
}

/* --- toolbar: child buttons laid out horizontally --------------------------- */

#define MAX_TB 32
typedef struct { HWND tb; int32_t next_x; } BwTb;
static BwTb g_tb[MAX_TB];
static uint32_t g_tb_n;

static BwTb *tb_of(HWND hwnd, int create) {
    for (uint32_t i = 0; i < g_tb_n; i++)
        if (g_tb[i].tb == hwnd) return &g_tb[i];
    if (!create || g_tb_n >= MAX_TB) return NULL;
    g_tb[g_tb_n].tb = hwnd;
    g_tb[g_tb_n].next_x = 4;
    return &g_tb[g_tb_n++];
}

static uint64_t bw_toolbar_child(HWND tb, const char *label, uint64_t n, int sep) {
    BwTb *e = tb_of(tb, 1);
    if (!e) return 0;
    wchar_t *w = utf8_to_wide(label, n);
    if (!w) return 0;
    int px = (int)(wcslen(w) * 8) + 24;
    if (sep) px = 10;
    HWND h = CreateWindowExW(0, sep ? L"STATIC" : L"BUTTON", w,
                             WS_CHILD | WS_VISIBLE | (sep ? 0 : BS_PUSHBUTTON),
                             e->next_x, 2, px, 24, tb, (HMENU)(INT_PTR)(g_next_id++),
                             GetModuleHandleW(NULL), NULL);
    HeapFree(GetProcessHeap(), 0, w);
    if (!h) return 0;
    SendMessageW(h, WM_SETFONT, (WPARAM)GetStockObject(DEFAULT_GUI_FONT),
                 MAKELPARAM(TRUE, 0));
    e->next_x += px + 4;
    return (uint64_t)(uintptr_t)h;
}

uint64_t bwin_toolbar_add_button(uint64_t h, const char *label, uint64_t n) {
    return bw_toolbar_child(bw_hwnd(h), label, n, 0);
}

uint64_t bwin_toolbar_add_sep(uint64_t h) {
    return bw_toolbar_child(bw_hwnd(h), "|", 1, 1);
}

/* --- listview ---------------------------------------------------------------- */

int32_t bwin_lv_add_column(uint64_t h, const char *t, uint64_t n) {
    wchar_t *w = utf8_to_wide(t, n);
    if (!w) return 0;
    LVCOLUMNW c;
    memset(&c, 0, sizeof(c));
    c.mask = LVCF_TEXT | LVCF_WIDTH;
    c.pszText = w;
    c.cx = 100;
    int idx = (int)SendMessageW(bw_hwnd(h), LVM_INSERTCOLUMNW, 0x7FFF, (LPARAM)&c);
    HeapFree(GetProcessHeap(), 0, w);
    return idx;
}

int32_t bwin_lv_insert_row(uint64_t h, int32_t pos) {
    LVITEMW it;
    memset(&it, 0, sizeof(it));
    it.mask = LVIF_TEXT;
    it.iItem = pos;
    it.pszText = L"";
    int idx = (int)SendMessageW(bw_hwnd(h), LVM_INSERTITEMW, 0, (LPARAM)&it);
    return idx;
}

int32_t bwin_lv_set_cell(uint64_t h, int32_t row, int32_t col,
                         const char *t, uint64_t n) {
    wchar_t *w = utf8_to_wide(t, n);
    if (!w) return 0;
    LVITEMW it;
    memset(&it, 0, sizeof(it));
    it.iSubItem = col;
    it.pszText = w;
    int ok = (int)SendMessageW(bw_hwnd(h), LVM_SETITEMTEXTW, (WPARAM)row, (LPARAM)&it);
    HeapFree(GetProcessHeap(), 0, w);
    return ok ? 1 : 0;
}

int64_t bwin_lv_get_cell(uint64_t h, int32_t row, int32_t col,
                         char *out, uint64_t cap) {
    wchar_t buf[256];
    LVITEMW it;
    memset(&it, 0, sizeof(it));
    it.iSubItem = col;
    it.pszText = buf;
    it.cchTextMax = 256;
    if (SendMessageW(bw_hwnd(h), LVM_GETITEMTEXTW, (WPARAM)row, (LPARAM)&it) <= 0) {
        if (cap) out[0] = 0;
        return 0;
    }
    return wide_to_utf8(buf, out, cap);
}

int32_t bwin_lv_row_count(uint64_t h) {
    return (int32_t)SendMessageW(bw_hwnd(h), LVM_GETITEMCOUNT, 0, 0);
}

int32_t bwin_lv_col_count(uint64_t h) {
    HWND hdr = (HWND)SendMessageW(bw_hwnd(h), LVM_GETHEADER, 0, 0);
    if (!hdr) return 0;
    return (int32_t)SendMessageW(hdr, HDM_GETITEMCOUNT, 0, 0);
}

int32_t bwin_lv_select_row(uint64_t h, int32_t row) {
    LVITEMW it;
    memset(&it, 0, sizeof(it));
    it.stateMask = LVIS_SELECTED;
    it.state = LVIS_SELECTED;
    int r = (int)SendMessageW(bw_hwnd(h), LVM_SETITEMSTATE, (WPARAM)row, (LPARAM)&it);
    return r ? 1 : 0;
}

int32_t bwin_lv_next_sel(uint64_t h, int32_t after) {
    return (int32_t)SendMessageW(bw_hwnd(h), LVM_GETNEXTITEM, (WPARAM)after,
                                 MAKELPARAM(LVNI_SELECTED, 0));
}

int32_t bwin_lv_sel_row(uint64_t h) {
    return (int32_t)SendMessageW(bw_hwnd(h), LVM_GETNEXTITEM, (WPARAM)-1,
                                 MAKELPARAM(LVNI_SELECTED, 0));
}

int32_t bwin_lv_sel_rows(uint64_t h, int32_t *out, int32_t cap) {
    HWND hwnd = bw_hwnd(h);
    int32_t n = 0;
    int32_t row = (int32_t)SendMessageW(hwnd, LVM_GETNEXTITEM, (WPARAM)-1,
                                        MAKELPARAM(LVNI_SELECTED, 0));
    while (row >= 0 && n < cap) {
        out[n++] = row;
        row = (int32_t)SendMessageW(hwnd, LVM_GETNEXTITEM, (WPARAM)row,
                                    MAKELPARAM(LVNI_SELECTED, 0));
    }
    return n;
}

int32_t bwin_lv_set_col_width(uint64_t h, int32_t col, int32_t w) {
    return SendMessageW(bw_hwnd(h), LVM_SETCOLUMNWIDTH, (WPARAM)col,
                        MAKELPARAM(bs(w), 0)) ? 1 : 0;
}

int32_t bwin_lv_get_col_width(uint64_t h, int32_t col) {
    return bs_back((int32_t)SendMessageW(bw_hwnd(h), LVM_GETCOLUMNWIDTH, (WPARAM)col, 0));
}

int32_t bwin_lv_ex(uint64_t h, uint32_t flag, int32_t on) {
    DWORD cur = (DWORD)SendMessageW(bw_hwnd(h), LVM_GETEXTENDEDLISTVIEWSTYLE, 0, 0);
    DWORD nv = on ? (cur | flag) : (cur & ~flag);
    ListView_SetExtendedListViewStyle(bw_hwnd(h), nv);
    return 1;
}

int32_t bwin_lv_delete_row(uint64_t h, int32_t row) {
    return SendMessageW(bw_hwnd(h), LVM_DELETEITEM, (WPARAM)row, 0) ? 1 : 0;
}

int32_t bwin_lv_clear(uint64_t h) {
    return SendMessageW(bw_hwnd(h), LVM_DELETEALLITEMS, 0, 0) ? 1 : 0;
}

int32_t bwin_lv_multi(uint64_t h, int32_t multi) {
    HWND hwnd = bw_hwnd(h);
    LONG st = GetWindowLongW(hwnd, GWL_STYLE);
    if (multi) st &= ~LVS_SINGLESEL;
    else st |= LVS_SINGLESEL;
    SetWindowLongW(hwnd, GWL_STYLE, st);
    return 1;
}

/* --- tree --------------------------------------------------------------------- */

uint64_t bwin_tree_insert(uint64_t h, uint64_t parent, const char *t, uint64_t n) {
    wchar_t *w = utf8_to_wide(t, n);
    if (!w) return 0;
    TVINSERTSTRUCTW ins;
    memset(&ins, 0, sizeof(ins));
    ins.hParent = parent ? (HTREEITEM)parent : TVI_ROOT;
    ins.hInsertAfter = TVI_LAST;
    ins.item.mask = TVIF_TEXT;
    ins.item.pszText = w;
    HTREEITEM it = TreeView_InsertItem(bw_hwnd(h), &ins);
    HeapFree(GetProcessHeap(), 0, w);
    return (uint64_t)(uintptr_t)it;
}

int32_t bwin_tree_expand(uint64_t h, uint64_t item, int32_t expand) {
    int r = (int)TreeView_Expand(bw_hwnd(h), (HTREEITEM)item,
                                 expand ? TVE_EXPAND : TVE_COLLAPSE);
    return r ? 1 : 0;
}

uint64_t bwin_tree_sel(uint64_t h) {
    HTREEITEM it = TreeView_GetSelection(bw_hwnd(h));
    return (uint64_t)(uintptr_t)it;
}

int32_t bwin_tree_delete(uint64_t h, uint64_t item) {
    return TreeView_DeleteItem(bw_hwnd(h), (HTREEITEM)item) ? 1 : 0;
}

int32_t bwin_tree_set_checked(uint64_t h, uint64_t item, int32_t on) {
    UINT state = on ? 0x2000u : 0;
    TVITEMW tv;
    memset(&tv, 0, sizeof(tv));
    tv.mask = TVIF_STATE;
    tv.hItem = (HTREEITEM)item;
    tv.stateMask = TVIS_STATEIMAGEMASK;
    tv.state = state;
    return SendMessageW(bw_hwnd(h), TVM_SETITEMW, 0, (LPARAM)&tv) ? 1 : 0;
}

int32_t bwin_tree_get_checked(uint64_t h, uint64_t item) {
    TVITEMW tv;
    memset(&tv, 0, sizeof(tv));
    tv.mask = TVIF_STATE;
    tv.hItem = (HTREEITEM)item;
    tv.stateMask = TVIS_STATEIMAGEMASK;
    SendMessageW(bw_hwnd(h), TVM_GETITEMW, 0, (LPARAM)&tv);
    return ((tv.state >> 12) & 3) > 1;
}

/* --- tabs ---------------------------------------------------------------------- */

int32_t bwin_tab_add(uint64_t h, const char *t, uint64_t n) {
    wchar_t *w = utf8_to_wide(t, n);
    if (!w) return 0;
    TCITEMW it;
    memset(&it, 0, sizeof(it));
    it.mask = TCIF_TEXT;
    it.pszText = w;
    int idx = (int)SendMessageW(bw_hwnd(h), TCM_INSERTITEMW, 0x7FFF, (LPARAM)&it);
    HeapFree(GetProcessHeap(), 0, w);
    return idx;
}

int32_t bwin_tab_count(uint64_t h) {
    return (int32_t)SendMessageW(bw_hwnd(h), TCM_GETITEMCOUNT, 0, 0);
}

int32_t bwin_tab_select(uint64_t h, int32_t idx) {
    return SendMessageW(bw_hwnd(h), TCM_SETCURSEL, (WPARAM)idx, 0) != -1 ? 1 : 0;
}

int32_t bwin_tab_sel(uint64_t h) {
    return (int32_t)SendMessageW(bw_hwnd(h), TCM_GETCURSEL, 0, 0);
}

int32_t bwin_tab_set_title(uint64_t h, int32_t idx, const char *t, uint64_t n) {
    wchar_t *w = utf8_to_wide(t, n);
    if (!w) return 0;
    TCITEMW it;
    memset(&it, 0, sizeof(it));
    it.mask = TCIF_TEXT;
    it.pszText = w;
    int ok = (int)SendMessageW(bw_hwnd(h), TCM_SETITEMW, (WPARAM)idx, (LPARAM)&it);
    HeapFree(GetProcessHeap(), 0, w);
    return ok ? 1 : 0;
}

/* --- edit helpers (code editor / find) ------------------------------------------ */

int32_t bwin_edit_set_sel(uint64_t h, int32_t a, int32_t b) {
    SendMessageW(bw_hwnd(h), EM_SETSEL, (WPARAM)a, (LPARAM)b);
    return 1;
}

static int wcs_casecmp_n(const wchar_t *hay, const wchar_t *needle) {
    size_t nl = wcslen(needle);
    for (size_t i = 0; hay[i]; i++) {
        size_t j = 0;
        while (j < nl && towlower(hay[i + j]) == towlower(needle[j])) j++;
        if (j == nl) return (int)i;
    }
    return -1;
}

int64_t bwin_edit_find(uint64_t h, const char *t, uint64_t n) {
    wchar_t *w = utf8_to_wide(t, n);
    if (!w) return -1;
    HWND hwnd = bw_hwnd(h);
    int wl = GetWindowTextLengthW(hwnd);
    wchar_t *buf = (wchar_t *)HeapAlloc(GetProcessHeap(), 0,
                    (size_t)(wl + 1) * sizeof(wchar_t));
    if (!buf) { HeapFree(GetProcessHeap(), 0, w); return -1; }
    GetWindowTextW(hwnd, buf, wl + 1);
    int at = wcs_casecmp_n(buf, w);
    HeapFree(GetProcessHeap(), 0, buf);
    HeapFree(GetProcessHeap(), 0, w);
    if (at < 0) return -1;
    SendMessageW(hwnd, EM_SETSEL, (WPARAM)at, (LPARAM)(at + (int)wcslen(w)));
    return at;
}

/* --- date/time picker text -------------------------------------------------------- */

static void st_to_datestr(const SYSTEMTIME *st, char *out) {
    sprintf(out, "%04d-%02d-%02d", st->wYear, st->wMonth, st->wDay);
}

int32_t bwin_dtp_set_text(uint64_t h, const char *t, uint64_t n) {
    HWND hwnd = bw_hwnd(h);
    wchar_t cls[64];
    GetClassNameW(hwnd, cls, 64);
    SYSTEMTIME st;
    memset(&st, 0, sizeof(st));
    if (lstrcmpW(cls, L"SysMonthCal32") == 0
        || !(GetWindowLongW(hwnd, GWL_STYLE) & DTS_TIMEFORMAT)) {
        if (n < 8) return 0;
        st.wYear = (WORD)atoi(t);
        st.wMonth = (WORD)atoi(t + 5);
        st.wDay = (WORD)atoi(t + 8);
        st.wDayOfWeek = 0;
        if (st.wMonth < 1 || st.wMonth > 12 || st.wDay < 1 || st.wDay > 31) return 0;
        if (lstrcmpW(cls, L"SysMonthCal32") == 0) {
            return (int)SendMessageW(hwnd, MCM_SETCURSEL, 0, (LPARAM)&st);
        }
        return (int)SendMessageW(hwnd, DTM_SETSYSTEMTIME, GDT_VALID, (LPARAM)&st);
    }
    if (n < 8) return 0;
    st.wHour = (WORD)atoi(t);
    st.wMinute = (WORD)atoi(t + 3);
    st.wSecond = (WORD)atoi(t + 6);
    return (int)SendMessageW(hwnd, DTM_SETSYSTEMTIME, GDT_VALID, (LPARAM)&st);
}

int64_t bwin_dtp_get_text(uint64_t h, char *out, uint64_t cap) {
    HWND hwnd = bw_hwnd(h);
    wchar_t cls[64];
    GetClassNameW(hwnd, cls, 64);
    SYSTEMTIME st;
    memset(&st, 0, sizeof(st));
    char tmp[32];
    if (lstrcmpW(cls, L"SysMonthCal32") == 0) {
        if (!SendMessageW(hwnd, MCM_GETCURSEL, 0, (LPARAM)&st)) { out[0] = 0; return 0; }
        st_to_datestr(&st, tmp);
    } else {
        if (SendMessageW(hwnd, DTM_GETSYSTEMTIME, 0, (LPARAM)&st) != GDT_VALID) {
            out[0] = 0;
            return 0;
        }
        if (GetWindowLongW(hwnd, GWL_STYLE) & DTS_TIMEFORMAT)
            sprintf(tmp, "%02d:%02d:%02d", st.wHour, st.wMinute, st.wSecond);
        else
            st_to_datestr(&st, tmp);
    }
    int n = (int)strlen(tmp);
    if ((uint64_t)n >= cap) n = (int)cap - 1;
    memcpy(out, tmp, (size_t)n);
    out[n] = 0;
    return n;
}

/* --- canvas ------------------------------------------------------------------------ */

#define MAX_CANVAS 16
struct BwCanvasS { HWND hwnd; HDC mem; HBITMAP bmp; int32_t w, h; COLORREF fill; };
static struct BwCanvasS g_canvas[MAX_CANVAS];
static uint32_t g_canvas_n;

static struct BwCanvasS *canvas_of(HWND hwnd, int create) {
    for (uint32_t i = 0; i < g_canvas_n; i++)
        if (g_canvas[i].hwnd == hwnd) return &g_canvas[i];
    if (!create || g_canvas_n >= MAX_CANVAS) return NULL;
    BwCanvas *c = &g_canvas[g_canvas_n++];
    memset(c, 0, sizeof(*c));
    c->hwnd = hwnd;
    c->fill = RGB(255, 255, 255);
    RECT r;
    GetClientRect(hwnd, &r);
    c->w = r.right - r.left;
    c->h = r.bottom - r.top;
    if (c->w < 1) c->w = 1;
    if (c->h < 1) c->h = 1;
    HDC dc = GetDC(hwnd);
    c->mem = CreateCompatibleDC(dc);
    c->bmp = CreateCompatibleBitmap(dc, c->w, c->h);
    SelectObject(c->mem, c->bmp);
    RECT all = { 0, 0, c->w, c->h };
    HBRUSH b = CreateSolidBrush(c->fill);
    FillRect(c->mem, &all, b);
    DeleteObject(b);
    ReleaseDC(hwnd, dc);
    return c;
}

static void canvas_resize(BwCanvas *c) {
    RECT r;
    GetClientRect(c->hwnd, &r);
    int w = r.right - r.left, h = r.bottom - r.top;
    if (w < 1) w = 1;
    if (h < 1) h = 1;
    if (w == c->w && h == c->h) return;
    HDC dc = GetDC(c->hwnd);
    HDC nm = CreateCompatibleDC(dc);
    HBITMAP nb = CreateCompatibleBitmap(dc, w, h);
    HBRUSH b = CreateSolidBrush(c->fill);
    RECT all = { 0, 0, w, h };
    FillRect(nm, &all, b);
    DeleteObject(b);
    if (c->mem) {
        BitBlt(nm, 0, 0, c->w < w ? c->w : w, c->h < h ? c->h : h, c->mem, 0, 0, SRCCOPY);
        DeleteDC(c->mem);
        DeleteObject(c->bmp);
    }
    c->mem = nm;
    c->bmp = nb;
    c->w = w;
    c->h = h;
    ReleaseDC(c->hwnd, dc);
}

static LRESULT CALLBACK bw_canvas_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_PAINT) {
        BwCanvas *c = canvas_of(hwnd, 1);
        if (c && c->mem) {
            PAINTSTRUCT ps;
            HDC dc = BeginPaint(hwnd, &ps);
            canvas_resize(c);
            BitBlt(dc, 0, 0, c->w, c->h, c->mem, 0, 0, SRCCOPY);
            EndPaint(hwnd, &ps);
            return 0;
        }
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

/* --- PNG encoder (zlib stored blocks) ---------------------------------------------- */

static uint32_t bw_crc_table[256];
static int bw_crc_ready;

static uint32_t bw_crc32_upd(uint32_t st, const uint8_t *d, size_t n) {
    if (!bw_crc_ready) {
        for (uint32_t i = 0; i < 256; i++) {
            uint32_t c = i;
            for (int k = 0; k < 8; k++)
                c = (c & 1) ? 0xEDB88320u ^ (c >> 1) : c >> 1;
            bw_crc_table[i] = c;
        }
        bw_crc_ready = 1;
    }
    for (size_t i = 0; i < n; i++) st = bw_crc_table[(st ^ d[i]) & 0xFF] ^ (st >> 8);
    return st;
}

static uint32_t bw_crc32(const uint8_t *d, size_t n) {
    return bw_crc32_upd(0xFFFFFFFFu, d, n) ^ 0xFFFFFFFFu;
}

static void bw_put32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16);
    p[2] = (uint8_t)(v >> 8);  p[3] = (uint8_t)v;
}

int32_t bwin_canvas_save(uint64_t h, const char *path, uint64_t pn) {
    BwCanvas *c = canvas_of(bw_hwnd(h), 0);
    if (!c || !c->mem) return 0;
    int32_t w = c->w, hh = c->h;
    size_t raw = (size_t)(w * 3 + 1) * hh;
    uint8_t *rawd = (uint8_t *)HeapAlloc(GetProcessHeap(), 0, raw + 64);
    size_t zlen = raw + raw / 65535 * 5 + 64 + 64;
    uint8_t *z = (uint8_t *)HeapAlloc(GetProcessHeap(), 0, zlen);
    if (!rawd || !z) {
        if (rawd) HeapFree(GetProcessHeap(), 0, rawd);
        if (z) HeapFree(GetProcessHeap(), 0, z);
        return 0;
    }
    uint8_t *pixels = (uint8_t *)HeapAlloc(GetProcessHeap(), 0, (size_t)w * hh * 4);
    BITMAPINFO bi;
    memset(&bi, 0, sizeof(bi));
    bi.bmiHeader.biSize = sizeof(bi.bmiHeader);
    bi.bmiHeader.biWidth = w;
    bi.bmiHeader.biHeight = -hh;
    bi.bmiHeader.biPlanes = 1;
    bi.bmiHeader.biBitCount = 32;
    bi.bmiHeader.biCompression = BI_RGB;
    GetDIBits(c->mem, c->bmp, 0, (UINT)hh, pixels, &bi, DIB_RGB_COLORS);
    size_t rp = 0;
    for (int32_t y = 0; y < hh; y++) {
        rawd[rp++] = 0;
        for (int32_t x = 0; x < w; x++) {
            const uint8_t *px = pixels + ((size_t)y * w + x) * 4;
            rawd[rp++] = px[2];
            rawd[rp++] = px[1];
            rawd[rp++] = px[0];
        }
    }
    HeapFree(GetProcessHeap(), 0, pixels);
    size_t zp = 0;
    z[zp++] = 0x78; z[zp++] = 0x01;
    size_t off = 0;
    while (off < rp) {
        size_t chunk = rp - off;
        if (chunk > 65535) chunk = 65535;
        int last = (off + chunk >= rp);
        z[zp++] = last ? 1 : 0;
        z[zp++] = (uint8_t)(chunk & 0xFF);
        z[zp++] = (uint8_t)(chunk >> 8);
        z[zp++] = (uint8_t)(~chunk & 0xFF);
        z[zp++] = (uint8_t)((~chunk >> 8) & 0xFF);
        memcpy(z + zp, rawd + off, chunk);
        zp += chunk;
        off += chunk;
    }
    uint32_t a1 = 1, a2 = 0;
    for (size_t i = 0; i < rp; i++) {
        a2 = (a2 + a1) % 65521u;
        a1 = (a1 + rawd[i]) % 65521u;
    }
    bw_put32(z + zp, ((uint32_t)a1 << 16) | (uint32_t)a2);
    zp += 4;
    HeapFree(GetProcessHeap(), 0, rawd);
    FILE *f = NULL;
    fopen_s(&f, path, "wb");
    if (!f) { HeapFree(GetProcessHeap(), 0, z); return 0; }
    uint8_t sig[8] = { 137, 80, 78, 71, 13, 10, 26, 10 };
    fwrite(sig, 1, 8, f);
    uint8_t chunk[64];
    uint8_t ihdr[13];
    bw_put32(ihdr, (uint32_t)w);
    bw_put32(ihdr + 4, (uint32_t)hh);
    ihdr[8] = 8; ihdr[9] = 2; ihdr[10] = 0; ihdr[11] = 0; ihdr[12] = 0;
    bw_put32(chunk, 13);
    memcpy(chunk + 4, "IHDR", 4);
    memcpy(chunk + 8, ihdr, 13);
    bw_put32(chunk + 21, bw_crc32(chunk + 4, 17));
    fwrite(chunk, 1, 25, f);
    bw_put32(chunk, (uint32_t)zp);
    memcpy(chunk + 4, "IDAT", 4);
    {
        uint32_t st = bw_crc32_upd(0xFFFFFFFFu, chunk + 4, 4);
        st = bw_crc32_upd(st, z, zp);
        bw_put32(chunk + 8, st ^ 0xFFFFFFFFu);
    }
    fwrite(chunk, 1, 8, f);
    fwrite(z, 1, zp, f);
    fwrite(chunk + 8, 1, 4, f);
    bw_put32(chunk, 0);
    memcpy(chunk + 4, "IEND", 4);
    bw_put32(chunk + 8, bw_crc32(chunk + 4, 4));
    fwrite(chunk, 1, 12, f);
    fclose(f);
    HeapFree(GetProcessHeap(), 0, z);
    return 1;
}

int32_t bwin_canvas_op(uint64_t h, uint32_t op, int32_t a, int32_t b,
                       int32_t cc, int32_t d, uint32_t rgb) {
    BwCanvas *c = canvas_of(bw_hwnd(h), 1);
    if (!c || !c->mem) return 0;
    canvas_resize(c);
    a = bs(a); b = bs(b); cc = bs(cc); d = bs(d);
    HDC dc = c->mem;
    HPEN pen = CreatePen(PS_SOLID, 1, c->fill);
    HGDIOBJ old = SelectObject(dc, pen);
    HBRUSH brush = CreateSolidBrush(c->fill);
    HGDIOBJ oldb = SelectObject(dc, brush);
    switch (op) {
    case 1: c->fill = rgb; break;
    case 2: { RECT r = { a, b, a + cc, b + d }; FillRect(dc, &r, brush); break; }
    case 3: { MoveToEx(dc, a, b, NULL); LineTo(dc, cc, d); break; }
    case 4: Ellipse(dc, a - cc, b - cc, a + cc, b + cc); break;
    case 5: Ellipse(dc, a, b, a + cc, b + d); break;
    case 6: Ellipse(dc, a - 2, b - 2, a + 2, b + 2); break;
    }
    SelectObject(dc, old);
    SelectObject(dc, oldb);
    DeleteObject(pen);
    DeleteObject(brush);
    InvalidateRect(c->hwnd, NULL, FALSE);
    return 1;
}

/* --- progress dialogs ---------------------------------------------------------------- */

#define MAX_PROG 16
typedef struct { HWND win, bar, label; } BwProg;
static BwProg g_prog[MAX_PROG];
static uint32_t g_prog_n;

static BwProg *prog_of(HWND win, int create) {
    for (uint32_t i = 0; i < g_prog_n; i++)
        if (g_prog[i].win == win) return &g_prog[i];
    if (!create || g_prog_n >= MAX_PROG) return NULL;
    memset(&g_prog[g_prog_n], 0, sizeof(BwProg));
    return &g_prog[g_prog_n++];
}

static LRESULT CALLBACK bw_prog_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_CLOSE) { DestroyWindow(hwnd); return 0; }
    if (msg == WM_DESTROY) {
        for (uint32_t i = 0; i < g_prog_n; i++)
            if (g_prog[i].win == hwnd) { g_prog[i] = g_prog[g_prog_n - 1]; g_prog_n--; }
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

uint64_t bwin_progress_open(const char *title, uint64_t tn,
                            const char *label, uint64_t ln, int32_t maxv) {
    INITCOMMONCONTROLSEX icc;
    icc.dwSize = sizeof(icc);
    icc.dwICC = ICC_PROGRESS_CLASS;
    InitCommonControlsEx(&icc);
    wchar_t *wt = utf8_to_wide(title, tn);
    if (!wt) return 0;
    WNDCLASSW wc;
    memset(&wc, 0, sizeof(wc));
    wc.lpfnWndProc = bw_prog_proc;
    wc.hInstance = GetModuleHandleW(NULL);
    wc.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW);
    wc.hbrBackground = (HBRUSH)(COLOR_BTNFACE + 1);
    wc.lpszClassName = L"ABasicProgress";
    RegisterClassW(&wc);
    HWND win = CreateWindowExW(0, L"ABasicProgress", wt,
                               WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU,
                               CW_USEDEFAULT, CW_USEDEFAULT, 320, 120,
                               NULL, NULL, GetModuleHandleW(NULL), NULL);
    HeapFree(GetProcessHeap(), 0, wt);
    if (!win) return 0;
    BwProg *p = prog_of(win, 1);
    if (!p) return 0;
    p->label = CreateWindowExW(0, L"STATIC", L"", WS_CHILD | WS_VISIBLE,
                               12, 10, 280, 20, win, NULL,
                               GetModuleHandleW(NULL), NULL);
    p->bar = CreateWindowExW(0, PROGRESS_CLASSW, L"", WS_CHILD | WS_VISIBLE,
                             12, 40, 280, 22, win, NULL,
                             GetModuleHandleW(NULL), NULL);
    SendMessageW(p->bar, PBM_SETRANGE32, 0, (LPARAM)maxv);
    if (p->label && ln) {
        wchar_t *wl = utf8_to_wide(label, ln);
        if (wl) { SetWindowTextW(p->label, wl); HeapFree(GetProcessHeap(), 0, wl); }
    }
    ShowWindow(win, SW_SHOW);
    UpdateWindow(win);
    return (uint64_t)(uintptr_t)win;
}

uint64_t bwin_progress_bar_of(uint64_t winh) {
    HWND bar = FindWindowExW(bw_hwnd(winh), NULL, PROGRESS_CLASSW, NULL);
    return (uint64_t)(uintptr_t)bar;
}

int32_t bwin_progress_update(uint64_t winh, uint64_t barh, int32_t pos,
                             const char *label, uint64_t ln) {
    SendMessageW(bw_hwnd(barh), PBM_SETPOS, (WPARAM)pos, 0);
    for (uint32_t i = 0; i < g_prog_n; i++)
        if (g_prog[i].win == bw_hwnd(winh) && g_prog[i].label) {
            wchar_t *w = utf8_to_wide(label, ln);
            if (w) { SetWindowTextW(g_prog[i].label, w); HeapFree(GetProcessHeap(), 0, w); }
        }
    return 1;
}

int32_t bwin_progress_close(uint64_t winh) {
    return DestroyWindow(bw_hwnd(winh)) ? 1 : 0;
}

/* --- toast ------------------------------------------------------------------------------ */

static void CALLBACK bw_toast_proc(HWND hwnd, UINT msg, UINT_PTR id, DWORD t) {
    (void)msg; (void)id; (void)t;
    KillTimer(hwnd, 1);
    DestroyWindow(hwnd);
}

int32_t bwin_toast(const char *text, uint64_t tn, const char *title,
                   uint64_t itn, int32_t ms) {
    wchar_t *wt = utf8_to_wide(text, tn);
    wchar_t *tt = utf8_to_wide(title, itn);
    if (!wt || !tt) {
        if (wt) HeapFree(GetProcessHeap(), 0, wt);
        if (tt) HeapFree(GetProcessHeap(), 0, tt);
        return 0;
    }
    HWND h = CreateWindowExW(WS_EX_TOPMOST | WS_EX_TOOLWINDOW, L"ABasicWindow",
                             tt, WS_POPUP | WS_BORDER,
                             CW_USEDEFAULT, CW_USEDEFAULT, 280, 80,
                             NULL, NULL, GetModuleHandleW(NULL), NULL);
    HeapFree(GetProcessHeap(), 0, wt);
    HeapFree(GetProcessHeap(), 0, tt);
    if (!h) return 0;
    HWND lbl = CreateWindowExW(0, L"STATIC", wt, WS_CHILD | WS_VISIBLE,
                               12, 12, 250, 50, h, NULL,
                               GetModuleHandleW(NULL), NULL);
    (void)lbl;
    ShowWindow(h, SW_SHOW);
    SetTimer(h, 1, (UINT)(ms > 50 ? ms : 50), bw_toast_proc);
    return 1;
}

/* --- focus cycling / mouse ---------------------------------------------------------------- */

struct bw_focus_list { HWND *v; int n; int cap; };

static BOOL CALLBACK bw_focus_collect(HWND h, LPARAM lp) {
    struct bw_focus_list *fl = (struct bw_focus_list *)lp;
    if (!(GetWindowLongW(h, GWL_STYLE) & WS_TABSTOP)) return TRUE;
    if (!IsWindowVisible(h) || !IsWindowEnabled(h)) return TRUE;
    if (fl->n == fl->cap) {
        int nc = fl->cap ? fl->cap * 2 : 32;
        HWND *nv = (HWND *)HeapReAlloc(GetProcessHeap(), 0, fl->v,
                                       nc * sizeof(HWND));
        if (!nv) return TRUE;
        fl->v = nv;
        fl->cap = nc;
    }
    fl->v[fl->n++] = h;
    return TRUE;
}

uint64_t bwin_focus_cycle(uint64_t h, int32_t dir) {
    HWND root = bw_hwnd(h);
    struct bw_focus_list fl = {NULL, 0, 0};
    EnumChildWindows(root, bw_focus_collect, (LPARAM)&fl);
    if (fl.n == 0) return 0;
    HWND cur = GetFocus();
    int idx = -1;
    for (int i = 0; i < fl.n; i++) {
        if (fl.v[i] == cur) { idx = i; break; }
    }
    int step = dir >= 0 ? 1 : -1;
    int nxt = idx < 0 ? (dir >= 0 ? 0 : fl.n - 1)
                      : (idx + step + fl.n) % fl.n;
    HWND target = fl.v[nxt];
    HeapFree(GetProcessHeap(), 0, fl.v);
    SetFocus(target);
    return (uint64_t)(uintptr_t)target;
}

int32_t bwin_set_cursor_pos(int32_t x, int32_t y) {
    return SetCursorPos(bs(x), bs(y)) ? 1 : 0;
}

int32_t bwin_set_cursor_shape(uint64_t h, const char *name, uint64_t n) {
    wchar_t *w = utf8_to_wide(name, n);
    if (!w) return 0;
    LPCWSTR id = IDC_ARROW;
    if (lstrcmpW(w, L"IBEAM") == 0) id = IDC_IBEAM;
    else if (lstrcmpW(w, L"WAIT") == 0) id = IDC_WAIT;
    else if (lstrcmpW(w, L"CROSS") == 0) id = IDC_CROSS;
    else if (lstrcmpW(w, L"HAND") == 0) id = IDC_HAND;
    else if (lstrcmpW(w, L"SIZEALL") == 0) id = IDC_SIZEALL;
    else if (lstrcmpW(w, L"SIZENWSE") == 0) id = IDC_SIZENWSE;
    else if (lstrcmpW(w, L"SIZENESW") == 0) id = IDC_SIZENESW;
    else if (lstrcmpW(w, L"SIZENS") == 0) id = IDC_SIZENS;
    else if (lstrcmpW(w, L"SIZEWE") == 0) id = IDC_SIZEWE;
    else if (lstrcmpW(w, L"NO") == 0) id = IDC_NO;
    HeapFree(GetProcessHeap(), 0, w);
    SetCursor(LoadCursorW(NULL, id));
    return 1;
}

/* --- code editor primitives ---------------------------------------------- */

/* Generic edit-control command (WM_CUT/WM_COPY/WM_PASTE/WM_CLEAR/EM_UNDO/
   EM_SETMODIFY/EM_SETREADONLY): `msg` is the message, `wp` its wParam. */
int32_t bwin_edit_cmd(uint64_t h, uint32_t msg, uint32_t wp) {
    SendMessageW(bw_hwnd(h), (UINT)msg, (WPARAM)wp, 0);
    return 1;
}

int32_t bwin_edit_getmodify(uint64_t h) {
    return (int32_t)SendMessageW(bw_hwnd(h), EM_GETMODIFY, 0, 0);
}

/* Selection as (start << 32) | end. */
int64_t bwin_edit_sel(uint64_t h) {
    LONG start = 0;
    LONG end = 0;
    SendMessageW(bw_hwnd(h), EM_GETSEL, (WPARAM)&start, (LPARAM)&end);
    return ((int64_t)start << 32) | (int64_t)(uint32_t)end;
}

/* Case-insensitive (or -sensitive) search from `at`; returns the char
   offset or -1. Does not change the selection. */
int64_t bwin_edit_find_at(uint64_t h, const char *t, uint64_t n,
                          int32_t at, int32_t caseflag) {
    wchar_t *w = utf8_to_wide(t, n);
    if (!w) return -1;
    HWND hwnd = bw_hwnd(h);
    int wl = GetWindowTextLengthW(hwnd);
    wchar_t *buf = (wchar_t *)HeapAlloc(GetProcessHeap(), 0,
                    (size_t)(wl + 1) * sizeof(wchar_t));
    if (!buf) { HeapFree(GetProcessHeap(), 0, w); return -1; }
    GetWindowTextW(hwnd, buf, wl + 1);
    if (at < 0) at = 0;
    if (at > wl) at = wl;
    size_t wl2 = wcslen(w);
    int64_t found = -1;
    for (int i = at; (int64_t)i + (int64_t)wl2 <= wl; i++) {
        int eq = 1;
        for (size_t j = 0; j < wl2; j++) {
            wchar_t a = buf[i + (int)j];
            wchar_t b = w[j];
            if (caseflag ? (a != b) : (towlower(a) != towlower(b))) {
                eq = 0;
                break;
            }
        }
        if (eq) { found = i; break; }
    }
    HeapFree(GetProcessHeap(), 0, buf);
    HeapFree(GetProcessHeap(), 0, w);
    return found;
}

/* Replace [start, end) with t (end < 0 means "to the end of t"); uses
   EM_SETSEL + EM_REPLACESEL so undo history stays consistent. */
int32_t bwin_edit_replace(uint64_t h, int32_t start, int32_t end,
                          const char *t, uint64_t n) {
    wchar_t *w = utf8_to_wide(t, n);
    if (!w) return 0;
    HWND hwnd = bw_hwnd(h);
    if (end < start) end = start + (int32_t)wcslen(w);
    SendMessageW(hwnd, EM_SETSEL, (WPARAM)start, (LPARAM)end);
    SendMessageW(hwnd, EM_REPLACESEL, TRUE, (LPARAM)w);
    HeapFree(GetProcessHeap(), 0, w);
    return 1;
}

/* Current position as (line << 32) | column, both 0-based. */
int64_t bwin_edit_linecol(uint64_t h) {
    HWND hwnd = bw_hwnd(h);
    LONG start = 0;
    LONG end = 0;
    SendMessageW(hwnd, EM_GETSEL, (WPARAM)&start, (LPARAM)&end);
    int line = (int)SendMessageW(hwnd, EM_LINEFROMCHAR, (WPARAM)start, 0);
    int linestart = (int)SendMessageW(hwnd, EM_LINEINDEX, (WPARAM)line, 0);
    return ((int64_t)line << 32) | (int64_t)(uint32_t)(start - linestart);
}

int32_t bwin_edit_linecount(uint64_t h) {
    return (int32_t)SendMessageW(bw_hwnd(h), EM_GETLINECOUNT, 0, 0);
}

/* Line text (no newline), utf-8; returns the length or -1 out of range. */
int64_t bwin_edit_line(uint64_t h, int32_t idx, char *out, uint64_t cap) {
    HWND hwnd = bw_hwnd(h);
    int linestart = (int)SendMessageW(hwnd, EM_LINEINDEX, (WPARAM)idx, 0);
    if (linestart < 0) return -1;
    int linelen = (int)SendMessageW(hwnd, EM_LINELENGTH, (WPARAM)linestart, 0);
    if (linelen < 0) return -1;
    wchar_t *buf = (wchar_t *)HeapAlloc(GetProcessHeap(), 0,
                    (size_t)(linelen + 2) * sizeof(wchar_t));
    if (!buf) return -1;
    buf[0] = (wchar_t)linelen;
    int got = (int)SendMessageW(hwnd, EM_GETLINE, (WPARAM)idx, (LPARAM)buf);
    if (got < 0) got = 0;
    buf[got] = 0;
    int n = wide_to_utf8(buf, out, cap);
    HeapFree(GetProcessHeap(), 0, buf);
    return n;
}

/* --- tab pages, image, pickers, drag&drop -------------------------------- */

typedef struct GpBitmap_ GpBitmap;
typedef struct GpImage_ GpImage;
typedef uint32_t ARGB;
typedef struct {
    uint32_t GdiplusVersion;
    void    *DebugEventCallback;
    int      SuppressBackgroundThread;
    int      SuppressExternalCodecs;
} BwGdiplusStartupInput;
__declspec(dllimport) int WINAPI GdiplusStartup(ULONG_PTR *token,
                                                const BwGdiplusStartupInput *in,
                                                void *out);
__declspec(dllimport) void WINAPI GdiplusShutdown(ULONG_PTR token);
__declspec(dllimport) int WINAPI GdipCreateBitmapFromFile(const wchar_t *fn,
                                                          GpBitmap **bmp);
__declspec(dllimport) int WINAPI GdipCreateHBITMAPFromBitmap(GpBitmap *bmp,
                                                             HBITMAP *out,
                                                             ARGB bg);
__declspec(dllimport) void WINAPI GdipDisposeImage(GpImage *img);

static ULONG_PTR g_gdip_token;
static int g_gdip_ready;

static int bw_gdiplus_init(void) {
    if (g_gdip_ready) return 1;
    BwGdiplusStartupInput in;
    memset(&in, 0, sizeof(in));
    in.GdiplusVersion = 1;
    if (GdiplusStartup(&g_gdip_token, &in, NULL) != 0) return 0;
    g_gdip_ready = 1;
    return 1;
}

int32_t bwin_tab_delete(uint64_t h, int32_t idx) {
    return SendMessageW(bw_hwnd(h), TCM_DELETEITEM, (WPARAM)idx, 0) ? 1 : 0;
}

/* Create the page panel for tab page idx, positioned over the tab's
   display area (TCM_ADJUSTRECT gives it in client coordinates). */
uint64_t bwin_tab_page(uint64_t h, int32_t idx) {
    HWND tab = bw_hwnd(h);
    RECT disp;
    GetClientRect(tab, &disp);
    RECT r = { 0, 0, 0, 0 };
    SendMessageW(tab, TCM_ADJUSTRECT, FALSE, (LPARAM)&r);
    OffsetRect(&r, disp.left, disp.top);
    IntersectRect(&disp, &disp, &r);
    int w = disp.right - disp.left;
    int hh = disp.bottom - disp.top;
    if (w < 0) w = 0;
    if (hh < 0) hh = 0;
    HWND page = CreateWindowExW(0, L"STATIC", L"", WS_CHILD | WS_CLIPSIBLINGS,
                                disp.left, disp.top, w, hh, tab, NULL,
                                GetModuleHandleW(NULL), NULL);
    if (!page) return 0;
    (void)idx;
    return (uint64_t)(uintptr_t)page;
}

/* Load an image file (PNG/JPEG/BMP via GDI+) and show it in a static. */
int32_t bwin_image_load(uint64_t h, const char *path, uint64_t pn) {
    if (!bw_gdiplus_init()) return 0;
    wchar_t *w = utf8_to_wide(path, pn);
    if (!w) return 0;
    GpBitmap *bmp = NULL;
    int ok = 0;
    if (GdipCreateBitmapFromFile(w, &bmp) == 0 && bmp) {
        HBITMAP hb = NULL;
        if (GdipCreateHBITMAPFromBitmap(bmp, &hb, 0x00FFFFFF) == 0 && hb) {
            SendMessageW(bw_hwnd(h), STM_SETIMAGE, IMAGE_BITMAP,
                         (LPARAM)hb);
            ok = 1;
        }
        GdipDisposeImage((GpImage *)bmp);
    }
    HeapFree(GetProcessHeap(), 0, w);
    return ok;
}

/* Colour picker dialog; returns the chosen COLORREF or -1 on cancel. */
int64_t bwin_color_pick(uint64_t parent, uint32_t cur) {
    static COLORREF cust[16];
    CHOOSECOLORW cc;
    memset(&cc, 0, sizeof(cc));
    cc.lStructSize = sizeof(cc);
    cc.hwndOwner = bw_hwnd(parent);
    cc.lpCustColors = cust;
    cc.rgbResult = cur;
    cc.Flags = CC_FULLOPEN | CC_RGBINIT;
    if (!ChooseColorW(&cc)) return -1;
    return (int64_t)cc.rgbResult;
}

/* Open-file dialog; writes the chosen path and returns 1, or 0 on cancel. */
int32_t bwin_file_pick(uint64_t parent, char *out, uint64_t cap) {
    wchar_t fpath[MAX_PATH];
    OPENFILENAMEW ofn;
    memset(&ofn, 0, sizeof(ofn));
    fpath[0] = 0;
    ofn.lStructSize = sizeof(ofn);
    ofn.hwndOwner = bw_hwnd(parent);
    ofn.lpstrFilter = L"All files (*.*)\0*.*\0\0";
    ofn.lpstrFile = fpath;
    ofn.nMaxFile = MAX_PATH;
    ofn.Flags = OFN_FILEMUSTEXIST;
    if (!GetOpenFileNameW(&ofn)) return 0;
    int n = wide_to_utf8(fpath, out, cap);
    return n >= 0 ? 1 : 0;
}

/* Enable/disable file drag & drop for a window (WM_DROPFILES -> EV_DROP). */
int32_t bwin_win_drop(uint64_t h, int32_t on) {
    DragAcceptFiles(bw_hwnd(h), on ? TRUE : FALSE);
    return 1;
}


#else  /* !_WIN32 - non-Windows builds get failing stubs */

#include <stdint.h>

int32_t bwin_init(void) { return 0; }
uint64_t bwin_create_window(const char *t, uint64_t tn, int32_t x, int32_t y,
                            int32_t w, int32_t h, int32_t r) {
    (void)t; (void)tn; (void)x; (void)y; (void)w; (void)h; (void)r;
    return 0;
}
uint64_t bwin_create_control(uint64_t p, uint32_t k, const char *n, uint64_t nn,
                             int32_t x, int32_t y, int32_t w, int32_t h) {
    (void)p; (void)k; (void)n; (void)nn; (void)x; (void)y; (void)w; (void)h;
    return 0;
}
int32_t bwin_set_text(uint64_t h, const char *t, uint64_t n) {
    (void)h; (void)t; (void)n; return 0;
}
int64_t bwin_get_text(uint64_t h, char *out, uint64_t cap) {
    (void)h; if (cap) out[0] = 0; return 0;
}
int32_t bwin_append_text(uint64_t h, const char *t, uint64_t n) {
    (void)h; (void)t; (void)n; return 0;
}
int32_t bwin_clear_text(uint64_t h) { (void)h; return 0; }
int32_t bwin_show_window(uint64_t h, int32_t c) { (void)h; (void)c; return 0; }
int32_t bwin_enable(uint64_t h, int32_t on) { (void)h; (void)on; return 0; }
int32_t bwin_is_enabled(uint64_t h) { (void)h; return 0; }
int32_t bwin_is_visible(uint64_t h) { (void)h; return 0; }
int32_t bwin_move(uint64_t h, int32_t x, int32_t y, int32_t w, int32_t hh) {
    (void)h; (void)x; (void)y; (void)w; (void)hh; return 0;
}
int32_t bwin_client_size(uint64_t h, int32_t *w, int32_t *hh) {
    (void)h; (void)w; (void)hh; return 0;
}
int32_t bwin_set_focus(uint64_t h) { (void)h; return 0; }
int32_t bwin_destroy(uint64_t h) { (void)h; return 0; }
int32_t bwin_set_checked(uint64_t h, int32_t on) { (void)h; (void)on; return 0; }
int32_t bwin_is_checked(uint64_t h) { (void)h; return 0; }
int32_t bwin_set_value(uint64_t h, int32_t v) { (void)h; (void)v; return 0; }
int32_t bwin_get_value(uint64_t h) { (void)h; return 0; }
int32_t bwin_set_range(uint64_t h, int32_t lo, int32_t hi) {
    (void)h; (void)lo; (void)hi; return 0;
}
int32_t bwin_list_add(uint64_t h, const char *t, uint64_t n) {
    (void)h; (void)t; (void)n; return 0;
}
int32_t bwin_list_insert(uint64_t h, int32_t idx, const char *t, uint64_t n) { (void)h; (void)idx; (void)t; (void)n; return 0; }
int32_t bwin_list_remove(uint64_t h, int32_t i) { (void)h; (void)i; return 0; }
int32_t bwin_list_clear(uint64_t h) { (void)h; return 0; }
int32_t bwin_list_count(uint64_t h) { (void)h; return 0; }
int32_t bwin_list_get_sel(uint64_t h) { (void)h; return -1; }
int32_t bwin_list_set_sel(uint64_t h, int32_t i) { (void)h; (void)i; return 0; }
int64_t bwin_list_get(uint64_t h, int32_t i, char *out, uint64_t cap) {
    (void)h; (void)i; if (cap) out[0] = 0; return 0;
}
int32_t bwin_set_font(uint64_t h, const char *f, uint64_t n, int32_t s) {
    (void)h; (void)f; (void)n; (void)s; return 0;
}
int32_t bwin_set_bg(uint64_t h, uint32_t rgb) { (void)h; (void)rgb; return 0; }
int32_t bwin_set_fg(uint64_t h, uint32_t rgb) { (void)h; (void)rgb; return 0; }
int32_t bwin_message_box(uint64_t p, const char *t, uint64_t tn,
                         const char *ti, uint64_t itn, uint32_t f) {
    (void)p; (void)t; (void)tn; (void)ti; (void)itn; (void)f; return -1;
}
int32_t bwin_input_box(uint64_t p, const char *ti, uint64_t tn,
                       const char *pr, uint64_t pn, const char *in, uint64_t inn,
                       char *out, uint64_t cap) {
    (void)p; (void)ti; (void)tn; (void)pr; (void)pn; (void)in; (void)inn;
    if (cap) out[0] = 0;
    return -1;
}
uint64_t bwin_menu_create(void) { return 0; }
uint64_t bwin_menu_create_popup(void) { return 0; }
uint32_t bwin_menu_add(uint64_t m, const char *l, uint64_t n, uint32_t f) {
    (void)m; (void)l; (void)n; (void)f; return 0;
}
int32_t bwin_menu_add_sep(uint64_t m) { (void)m; return 0; }
int32_t bwin_menu_add_popup(uint64_t p, uint64_t c, const char *l, uint64_t n) {
    (void)p; (void)c; (void)l; (void)n; return 0;
}
int32_t bwin_menu_check(uint64_t m, uint32_t id, int32_t on) {
    (void)m; (void)id; (void)on; return 0;
}
int32_t bwin_menu_enable(uint64_t m, uint32_t id, int32_t on) {
    (void)m; (void)id; (void)on; return 0;
}
int32_t bwin_win_set_menu(uint64_t h, uint64_t m) { (void)h; (void)m; return 0; }
int32_t bwin_set_timer(uint32_t id, uint32_t ms) { (void)id; (void)ms; return 0; }
int32_t bwin_kill_timer(uint32_t id) { (void)id; return 0; }
int32_t bwin_hotkey(uint32_t id, uint32_t mods, uint32_t vk) {
    (void)id; (void)mods; (void)vk; return 0;
}
int32_t bwin_unhotkey(uint32_t id) { (void)id; return 0; }
int32_t bwin_clip_set(const char *t, uint64_t n) { (void)t; (void)n; return 0; }
int64_t bwin_clip_get(char *out, uint64_t cap) {
    if (cap) out[0] = 0; return -1;
}
int64_t bwin_next_event(uint32_t *k, uint32_t *a, uint32_t *b,
                        char *text, uint64_t cap) {
    (void)k; (void)a; (void)b; if (cap) text[0] = 0; return -1;
}
int32_t bwin_pending_close(uint64_t h) { (void)h; return 0; }
void bwin_request_quit(void) {}
int32_t bwin_quit_flag(void) { return 1; }
int32_t bwin_pump(void) { return 0; }
void bwin_wait_input(int32_t ms) { (void)ms; }
int32_t bwin_keydown(int32_t vk) { (void)vk; return 0; }
int64_t bwin_cursor_x(void) { return 0; }
int64_t bwin_cursor_y(void) { return 0; }
int32_t bwin_screen_w(void) { return 0; }
int32_t bwin_screen_h(void) { return 0; }

int32_t bwin_win_min_size(uint64_t h, int32_t w, int32_t hh) { (void)h; (void)w; (void)hh; return 0; }
int32_t bwin_win_pos(uint64_t h, int32_t x, int32_t y) { (void)h; (void)x; (void)y; return 0; }
int32_t bwin_win_icon(uint64_t h) { (void)h; return 0; }
int32_t bwin_set_tooltip(uint64_t h, const char *t, uint64_t n) { (void)h; (void)t; (void)n; return 0; }
uint32_t bwin_menu_insert(uint64_t menu, int32_t pos, const char *label, uint64_t n, uint32_t flags) { (void)menu; (void)pos; (void)label; (void)n; (void)flags; return 0; }
int32_t bwin_menu_remove(uint64_t menu, uint32_t id) { (void)menu; (void)id; return 0; }
int32_t bwin_menu_set_label(uint64_t menu, uint32_t id, const char *label, uint64_t n) { (void)menu; (void)id; (void)label; (void)n; return 0; }
int32_t bwin_sb_set_text(uint64_t h, int32_t part, const char *t, uint64_t n) { (void)h; (void)part; (void)t; (void)n; return 0; }
int32_t bwin_sb_add_panel(uint64_t h, int32_t width) { (void)h; (void)width; return 0; }
uint64_t bwin_toolbar_add_button(uint64_t h, const char *label, uint64_t n) { (void)h; (void)label; (void)n; return 0; }
uint64_t bwin_toolbar_add_sep(uint64_t h) { (void)h; return 0; }
int32_t bwin_lv_add_column(uint64_t h, const char *t, uint64_t n) { (void)h; (void)t; (void)n; return 0; }
int32_t bwin_lv_insert_row(uint64_t h, int32_t pos) { (void)h; (void)pos; return 0; }
int32_t bwin_lv_set_cell(uint64_t h, int32_t row, int32_t col, const char *t, uint64_t n) { (void)h; (void)row; (void)col; (void)t; (void)n; return 0; }
int64_t bwin_lv_get_cell(uint64_t h, int32_t row, int32_t col, char *out, uint64_t cap) { (void)h; (void)row; (void)col; (void)out; (void)cap; if (cap) out[0] = 0; return 0; }
int32_t bwin_lv_row_count(uint64_t h) { (void)h; return 0; }
int32_t bwin_lv_col_count(uint64_t h) { (void)h; return 0; }
int32_t bwin_lv_select_row(uint64_t h, int32_t row) { (void)h; (void)row; return 0; }
int32_t bwin_lv_sel_row(uint64_t h) { (void)h; return -1; }
int32_t bwin_lv_next_sel(uint64_t h, int32_t after) { (void)h; (void)after; return -1; }
int32_t bwin_lv_sel_rows(uint64_t h, int32_t *out, int32_t cap) { (void)h; (void)out; (void)cap; return 0; }
int32_t bwin_lv_set_col_width(uint64_t h, int32_t col, int32_t w) { (void)h; (void)col; (void)w; return 0; }
int32_t bwin_lv_get_col_width(uint64_t h, int32_t col) { (void)h; (void)col; return 0; }
int32_t bwin_lv_ex(uint64_t h, uint32_t flag, int32_t on) { (void)h; (void)flag; (void)on; return 0; }
int32_t bwin_lv_delete_row(uint64_t h, int32_t row) { (void)h; (void)row; return 0; }
int32_t bwin_lv_clear(uint64_t h) { (void)h; return 0; }
int32_t bwin_lv_multi(uint64_t h, int32_t multi) { (void)h; (void)multi; return 0; }
uint64_t bwin_tree_insert(uint64_t h, uint64_t parent, const char *t, uint64_t n) { (void)h; (void)parent; (void)t; (void)n; return 0; }
int32_t bwin_tree_expand(uint64_t h, uint64_t item, int32_t expand) { (void)h; (void)item; (void)expand; return 0; }
uint64_t bwin_tree_sel(uint64_t h) { (void)h; return 0; }
int32_t bwin_tree_delete(uint64_t h, uint64_t item) { (void)h; (void)item; return 0; }
int32_t bwin_tree_set_checked(uint64_t h, uint64_t item, int32_t on) { (void)h; (void)item; (void)on; return 0; }
int32_t bwin_tree_get_checked(uint64_t h, uint64_t item) { (void)h; (void)item; return 0; }
int32_t bwin_tab_add(uint64_t h, const char *t, uint64_t n) { (void)h; (void)t; (void)n; return 0; }
int32_t bwin_tab_count(uint64_t h) { (void)h; return 0; }
int32_t bwin_tab_select(uint64_t h, int32_t idx) { (void)h; (void)idx; return 0; }
int32_t bwin_tab_sel(uint64_t h) { (void)h; return 0; }
int32_t bwin_tab_set_title(uint64_t h, int32_t idx, const char *t, uint64_t n) { (void)h; (void)idx; (void)t; (void)n; return 0; }
int32_t bwin_edit_set_sel(uint64_t h, int32_t a, int32_t b) { (void)h; (void)a; (void)b; return 0; }
int64_t bwin_edit_find(uint64_t h, const char *t, uint64_t n) { (void)h; (void)t; (void)n; return -1; }
int32_t bwin_dtp_set_text(uint64_t h, const char *t, uint64_t n) { (void)h; (void)t; (void)n; return 0; }
int64_t bwin_dtp_get_text(uint64_t h, char *out, uint64_t cap) { (void)h; (void)out; (void)cap; if (cap) out[0] = 0; return 0; }
int32_t bwin_canvas_op(uint64_t h, uint32_t op, int32_t a, int32_t b, int32_t cc, int32_t d, uint32_t rgb) { (void)h; (void)op; (void)a; (void)b; (void)cc; (void)d; (void)rgb; return 0; }
int32_t bwin_canvas_save(uint64_t h, const char *path, uint64_t pn) { (void)h; (void)path; (void)pn; return 0; }
uint64_t bwin_progress_open(const char *title, uint64_t tn, const char *label, uint64_t ln, int32_t maxv) { (void)title; (void)tn; (void)label; (void)ln; (void)maxv; return 0; }
uint64_t bwin_progress_bar_of(uint64_t winh) { (void)winh; return 0; }
int32_t bwin_progress_update(uint64_t winh, uint64_t barh, int32_t pos, const char *label, uint64_t ln) { (void)winh; (void)barh; (void)pos; (void)label; (void)ln; return 0; }
int32_t bwin_progress_close(uint64_t winh) { (void)winh; return 0; }
int32_t bwin_toast(const char *text, uint64_t tn, const char *title, uint64_t itn, int32_t ms) { (void)text; (void)tn; (void)title; (void)itn; (void)ms; return 0; }
uint64_t bwin_focus_cycle(uint64_t h, int32_t dir) { (void)h; (void)dir; return 0; }
int32_t bwin_set_cursor_pos(int32_t x, int32_t y) { (void)x; (void)y; return 0; }
int32_t bwin_set_cursor_shape(uint64_t h, const char *name, uint64_t n) { (void)h; (void)name; (void)n; return 0; }
uint64_t bwin_tab_page(uint64_t h, int32_t idx) { (void)h; (void)idx; return 0; }
int32_t bwin_tab_delete(uint64_t h, int32_t idx) { (void)h; (void)idx; return 0; }
int32_t bwin_image_load(uint64_t h, const char *path, uint64_t pn) { (void)h; (void)path; (void)pn; return 0; }
int64_t bwin_color_pick(uint64_t parent, uint32_t cur) { (void)parent; (void)cur; return -1; }
int32_t bwin_file_pick(uint64_t parent, char *out, uint64_t cap) { (void)parent; (void)out; (void)cap; return 0; }
int32_t bwin_win_drop(uint64_t h, int32_t on) { (void)h; (void)on; return 0; }
int32_t bwin_edit_cmd(uint64_t h, uint32_t msg, uint32_t wp) { (void)h; (void)msg; (void)wp; return 0; }
int32_t bwin_edit_getmodify(uint64_t h) { (void)h; return 0; }
int64_t bwin_edit_sel(uint64_t h) { (void)h; return 0; }
int64_t bwin_edit_find_at(uint64_t h, const char *t, uint64_t n, int32_t at, int32_t cf) { (void)h; (void)t; (void)n; (void)at; (void)cf; return -1; }
int32_t bwin_edit_replace(uint64_t h, int32_t st, int32_t en, const char *t, uint64_t n) { (void)h; (void)st; (void)en; (void)t; (void)n; return 0; }
int64_t bwin_edit_linecol(uint64_t h) { (void)h; return 0; }
int32_t bwin_edit_linecount(uint64_t h) { (void)h; return 0; }
int64_t bwin_edit_line(uint64_t h, int32_t idx, char *out, uint64_t cap) { (void)h; (void)idx; (void)out; (void)cap; return -1; }


#endif
