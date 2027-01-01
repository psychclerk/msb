@echo off
rem One-time: clone AfxNova (Jose Roca's Windows Framework for FreeBASIC)
rem into vendor\afxnova. Pinned commit recorded in README.md.
if exist vendor\afxnova\.git (
  echo AfxNova already present in vendor\afxnova
  exit /b 0
)
git clone --depth 1 https://github.com/JoseRoca/AfxNova vendor\afxnova
