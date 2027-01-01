# ABasic — FreeBASIC port (`fb/`)

Native Windows implementation of the ABasic language and GUI API in
FreeBASIC 1.10.1, with the GUI on **AfxNova** (José Roca's Windows
Framework for FreeBASIC). Planning analysis and phase gates live in the
PR #1 discussion; this file records the decisions and how to build.

## Decisions (confirmed)

| Decision | Choice |
|---|---|
| Strings (D1) | **UTF-16 internally** (WSTRING on Windows). fbc WSTRING is code-unit indexed; no astral-plane chars in any conformance suite (verified), so code-unit vs code-point indexing is not observable in the suites. |
| Error model (D2) | fbc has no exceptions: TRY/CATCH, error kinds and EXIT/CONTINUE loop signals are **fail-codes in an interpreter error slot**; every fallible evaluator call site carries the one-line guard `If it->fail Then Return v`. Proven in `src/spike.bas`. |
| Platform (v1) | **Windows only** (Win32 + AfxNova). Cross-platform (IUP) is a possible later backend, not in scope. |
| Memory (D3) | Refcounting + run-arena backstop; reference cycles are reclaimed at program exit in v1. |
| Naming/CLI | Same as Python: `abasic.exe`, same flags; `--jit` accepted as a no-op (native speed is the JIT's replacement). |
| `IMPORT` | Not supported (Python bridge) — documented incompatibility. |

## AfxNova pin

- Repo: https://github.com/JoseRoca/AfxNova
- Pinned commit: `7dd854cf43273e758aa103d71431aced85d69033` (MIT licensed).
- Fetch with `fetch-afxnova.bat` into `vendor\afxnova` (not committed here:
  the full clone is ~85 MB; the framework sources alone are ~12 MB).
- Classes the port relies on: `CWindow` (main windows + child controls),
  `CLayout` (anchors), `CRichEdit` (wRichedit), `AfxWebView2` (wBrowser),
  `CListView`/tree (wListview/wTreeview), `AfxGdiPlus` (images/drawing).
  Scintilla (wCodeEditor) is bound directly via its C API.

## Build

- **Windows**: install FreeBASIC 1.10.1 (winlibs gcc package), run `build.bat`.
  Phase 0 builds and runs the spike (`bin\spike.exe`); the GUI build line for
  `src\main.bas` is pre-wired (commented) with the AfxNova include path.
- **Linux (logic tests only, no GUI)**: install fbc 1.10.1, run `./build.sh`.

## Phase gates

1. Spike (this commit): fail-slot pattern compiles and behaves on fbc —
   arithmetic, division-by-zero caught by TRY/CATCH, EXIT FOR as signal.
2. Core language: `benchmark.bas` 17/17, ≥5× Python non-JIT ops/s.
3. Semantic checks + stdlib core: non-GUI `test.bas` subset green.
4. GUI backend: `guiapi.bas` 174/174.
5. Hard parts (Scintilla, RichEdit, WebView2, DB/REGEX/HTTP/socket, threads):
   `test.bas` **412/412**.
6. Conformance + single-exe release in `releases/`.

## Status

Phase 0 complete. Next: Phase 1 (lexer/parser/interpreter core, no GUI).
