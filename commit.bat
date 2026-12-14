@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

rem Add Git for Windows default install dir to PATH: this machine has git
rem only inside the Git Bash environment, not in the system PATH used by
rem double-click launches.
if exist "%ProgramFiles%\Git\cmd\git.exe" set "PATH=%PATH%;%ProgramFiles%\Git\cmd"

rem Commit all changes (added/modified/renamed/deleted). Directory changes
rem count as the directory itself, without listing its files. Deleted files
rem and everything under docs/ are committed too, but stay out of the commit
rem message. Commit message = file basenames (no path) separated by spaces;
rem when the message would otherwise be empty it falls back to "-". Python
rem bytecode caches (*.pyc files and __pycache__ directories) are never
rem committed at all.

rem Pass core.quotepath=false via env vars: inside for /f backquoted commands
rem the "=" in key=value gets split off and git would take "false" as a command.
set "GIT_CONFIG_COUNT=1"
set "GIT_CONFIG_KEY_0=core.quotepath"
set "GIT_CONFIG_VALUE_0=false"

rem Chinese paths must NOT travel through the cmd command line: cmd narrows
rem them to ANSI bytes while git expects UTF-8, producing mojibake pathspecs.
rem So the path list is written to a UTF-8 file and read back by git itself
rem via --pathspec-from-file (git >= 2.26).
set "MSGFILE=%TEMP%\tanglvshuyi_commit_msg.txt"
set "PSFILE=%TEMP%\tanglvshuyi_commit_paths.txt"
set "MSG="
set "ANY="

rem Pin the console code page to UTF-8 so the for /f capture, the file writes
rem and git all use one single encoding, whatever console the bat runs in.
rem (The bat itself is pure ASCII, so the code page change cannot break it.)
chcp 65001 > "%PSFILE%"
break > "%PSFILE%"

for /f "usebackq delims=" %%L in (`git status --porcelain`) do (
    set "LINE=%%L"
    set "ST=!LINE:~0,2!"
    set "FP=!LINE:~3!"
    if not "!FP: -> =!"=="!FP!" set "FP=!FP:* -> =!"
    if "!FP:~-1!"=="/" set "FP=!FP:~0,-1!"
    for %%f in ("!FP!") do set "NAME=%%~nxf"
    if /i not "!NAME:~-4!"==".pyc" if not "!NAME!"=="__pycache__" (
        >>"%PSFILE%" echo !FP!
        set "ANY=1"
        if not "!ST:~0,1!"=="D" if not "!ST:~1,1!"=="D" if not "!FP:~0,5!"=="docs/" (
            if not defined MSG (set "MSG=!NAME!") else set "MSG=!MSG! !NAME!"
        )
    )
)

if not defined ANY (
    echo Nothing to commit.
    del "%PSFILE%"
    pause
    exit /b 0
)

git add --pathspec-from-file="%PSFILE%"
if defined MSG (>"!MSGFILE!" echo !MSG!) else (>"!MSGFILE!" echo -)
git commit -F "!MSGFILE!" --pathspec-from-file="%PSFILE%"
del "%MSGFILE%"
del "%PSFILE%"
pause
