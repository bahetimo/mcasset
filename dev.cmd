@echo off
rem Local dev entry: runs mcasset with --env-file .env so config lands in .var\mcasset
rem Usage: dev.cmd cfg "D:\Games\.minecraft"
cd /d "%~dp0"

if not exist ".env" (
    echo Error: .env not found. Copy .env.example to .env and set MCASSET_HOME. 1>&2
    exit /b 1
)

uv run --env-file .env mcasset %*
