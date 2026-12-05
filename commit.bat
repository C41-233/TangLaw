@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

rem 将所有有变更的文件提交（新增/修改/重命名，不含被删除的文件），
rem 提交消息为变更文件名，以空格分隔。

set "MSGFILE=%TEMP%\tanglvshuyi_commit_msg.txt"
set "MSG="
set "PATHS="

for /f "usebackq delims=" %%L in (`git -c core.quotepath=false status --porcelain -uall`) do (
    set "LINE=%%L"
    set "ST=!LINE:~0,2!"
    set "FP=!LINE:~3!"
    rem 跳过被删除的文件（状态列含 D）
    if not "!ST:~0,1!"=="D" if not "!ST:~1,1!"=="D" (
        rem 重命名/复制条目取箭头后的新路径
        if not "!FP: -> =!"=="!FP!" set "FP=!FP:* -> =!"
        if "!MSG!"=="" (set "MSG=!FP!") else set "MSG=!MSG! !FP!"
        set "PATHS=!PATHS! "!FP!""
    )
)

if not defined MSG (
    echo 没有需要提交的变更。
    exit /b 0
)

git add !PATHS!
>"!MSGFILE!" echo !MSG!
git commit -F "!MSGFILE!" -- !PATHS!
del "%MSGFILE%"
