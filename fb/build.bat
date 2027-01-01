@echo off
rem ABasic FreeBASIC port - Windows build (fbc64, FreeBASIC 1.10.1 winlibs).
rem Phase 0: builds and runs the spike, which needs no AfxNova.
rem Phase 3+: run fetch-afxnova.bat first, then the GUI build uses
rem           -i vendor\afxnova\src (wired into the GUI build step below).

setlocal
cd /d "%~dp0"
if not exist bin mkdir bin

fbc64 -w all src\spike.bas -x bin\spike.exe
if errorlevel 1 exit /b 1
bin\spike.exe
if errorlevel 1 exit /b 1

rem --- GUI build (Phase 3+, placeholder until src/main.bas exists) -----------
rem fbc64 -w all -i vendor\afxnova\src src\main.bas -x bin\abasic.exe
