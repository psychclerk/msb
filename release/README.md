# v0.1.0 release binaries

Standalone ABasic interpreter compiled from the Blood port (`blood/`),
built with `blood build --release` from commit f35e11e.

- `abasic-1.0-x86_64-linux` — Linux x86_64 binary (links only libc/libm)
- `abasic-1.0-x86_64-linux.sha256` — SHA-256 checksum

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
and exit code 1).
