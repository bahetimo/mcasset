@echo off
rem Local dev entry: config and smoke workspaces live under .var
rem Usage:
rem   dev.cmd cfg "D:\Games\.minecraft"     (config -> .var\mcasset)
rem   dev.cmd list                          (runs in .var\workspace\default)
rem   dev.cmd -at smoke2 checkout 1.20.1    (runs in .var\workspace\smoke2)
rem Workspaces are siblings: the parent folder is not a workspace itself, otherwise
rem a -at subfolder would make the default one look like a foreign directory.
rem -at requires an existing directory; it is not created for you.
setlocal EnableDelayedExpansion
set "ROOT=%~dp0"
rem uv 不接受 --env-file 里的反斜杠（会得到 E:CSPmcasset.env），这里换成正斜杠
set "UVROOT=%ROOT:\=/%"
set "WORKSPACES=%ROOT%.var\workspace"
set "NAME=default"
set "HAS_AT="
set "ARGS="

:parse
if "%~1"=="" goto parsed
if /i "%~1"=="-at" (
    set "HAS_AT=1"
    set "NAME=%~2"
    shift
    shift
    goto parse
)
set "ARGS=!ARGS! "%~1""
shift
goto parse

:parsed
if not exist "%ROOT%.env" (
    echo Error: .env not found. Copy .env.example to .env and set MCASSET_HOME. 1>&2
    exit /b 1
)

if not defined HAS_AT goto locate
if not defined NAME (
    echo Error: -at needs a directory name. 1>&2
    echo Usage: dev.cmd -at ^<name^> ^<command^> 1>&2
    exit /b 1
)

:locate
set "WORK=%WORKSPACES%\%NAME%"
if exist "%WORK%" goto run
if defined HAS_AT (
    echo Error: workspace not found: %WORK% 1>&2
    echo Create it first: mkdir "%WORK%" 1>&2
    exit /b 1
)
mkdir "%WORK%"

:run
cd /d "%WORK%"
uv run --project "%UVROOT%." --env-file "%UVROOT%.env" mcasset %ARGS%
