@echo off
rem Local dev entry: runs mcasset with --env-file .env so config lands in .var\mcasset
rem Usage: dev.cmd cfg "D:\Games\.minecraft"
rem Does not change the working directory: checkout writes into the current one.
setlocal
set "ROOT=%~dp0"

if not exist "%ROOT%.env" (
    echo Error: .env not found. Copy .env.example to .env and set MCASSET_HOME. 1>&2
    exit /b 1
)

uv run --project "%ROOT%." --env-file "%ROOT%.env" mcasset %*
