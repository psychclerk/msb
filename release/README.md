# v0.1.0 release binaries

Standalone ABasic interpreter compiled from the Blood port (`blood/`),
built with `blood build --release` from commit f35e11e.

- `abasic-1.0-x86_64-linux` — Linux x86_64 binary (links only libc/libm)
- `abasic-1.0-x86_64-linux.sha256` — SHA-256 checksum
- `abasic-1.0-x86_64-windows.exe` — Windows x64 console executable
  (LLVM cross-compilation, mingw-w64 CRT; needs only stock Windows 10/11
  system DLLs: KERNEL32, msvcrt, WS2_32, bcrypt, api-ms-win-*)
- `abasic-1.0-x86_64-windows.exe.sha256` — SHA-256 checksum

## Usage

```sh
chmod +x abasic-1.0-x86_64-linux
./abasic-1.0-x86_64-linux program.bas [args...]
```

Runs the full ABasic spec headless (classes, modules, heredocs, dates,
files, JSON/CSV/regex/URL, LOG/ENV/ARGS/TIMER, tasks, DB, ZIP, PDF).
GUI statements report `E3000: GuiException`, matching headless Python.

Verified: the `blood/abasic/examples/test.bas` suite reproduces the
Python implementation byte-for-byte (318 PASS lines, same stderr report
and exit code 1) — for the Windows exe, validated under wine.

Rebuild the Windows exe yourself on Windows:

```sh
cd blood
blood build --release -o abasic.exe
```

(requires LLVM/Clang 16+ and MSVC Build Tools with the Windows SDK).
