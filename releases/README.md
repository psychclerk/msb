# Binary releases

GitHub releases are not created from this workspace, so prebuilt binaries
land here instead.

## abasic.exe

Windows x64 build of the ABasic interpreter, compiled from the Blood port
(`blood build --release --target x86_64-pc-windows-msvc -o abasic.exe blood`).
Statically linked — no Python, wxPython or other runtime needed.

```
sha256 3297f465512691008fb45ab85461fcf35a657d0672938aed0058e038e8f5c679
```

Run: `abasic.exe script.bas` (add `--show` for GUI scripts that end with
`WAIT`). Native Win32 GUI, DPI-aware (`BLOOD_DPI` overrides, per-monitor-v2
at runtime). The full GUI suite (`examples/test.bas`) passes 412/412 and the
GUI API conformance suite (`examples/guiapi.bas`) passes 174/174 on this
build, at both 96 and 144 DPI.
