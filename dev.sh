#!/usr/bin/env sh
# 本地开发入口：给 mcasset 套上 --env-file .env，让配置落在仓库内的 .var/mcasset。
# 用法：./dev.sh cfg "D:/Games/.minecraft"
set -e
cd "$(dirname "$0")"

if [ ! -f .env ]; then
    echo "错误：缺少 .env。" >&2
    echo "请复制 .env.example 为 .env，并把 MCASSET_HOME 改成仓库内的绝对路径。" >&2
    exit 1
fi

exec uv run --env-file .env mcasset "$@"
