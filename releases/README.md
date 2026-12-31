# Binary releases

GitHub releases are not created from this workspace, so prebuilt binaries
land here instead.

## abasic.exe

Windows x64 build of the ABasic interpreter, compiled from the Blood port
(`blood build --release --target x86_64-pc-windows-msvc -o abasic.exe blood`
at commit 6e23e45). Statically linked — no Python, wxPython or other
runtime needed.

```
sha256 7c02c404c17b541eedd936afbbfe2a9a13f4c1ef3e3c215786c980823f190484
```

Run: `abasic.exe script.bas` (add `--show` for GUI scripts that end with
`WAIT`). The full GUI suite (`examples/test.bas`) passes 412/412 on this
build.
