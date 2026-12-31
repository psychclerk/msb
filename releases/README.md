# Binary releases

GitHub releases are not created from this workspace, so prebuilt binaries
land here instead.

## abasic.exe

Windows x64 build of the ABasic interpreter, compiled from the Blood port
(`blood build --release --target x86_64-pc-windows-msvc -o abasic.exe blood`
at commit 6e23e45). Statically linked — no Python, wxPython or other
runtime needed.

```
sha256 8dbb1fbab76e8fe302bb7aa924804a2d02168e988846fac72d4c248a8deee5cd
```

Run: `abasic.exe script.bas` (add `--show` for GUI scripts that end with
`WAIT`). The full GUI suite (`examples/test.bas`) passes 412/412 on this build.
