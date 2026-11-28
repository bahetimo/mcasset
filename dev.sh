#!/usr/bin/env sh
# 本地开发入口：给 mcasset 套上 --env-file .env，让配置落在仓库内的 .var/mcasset。
# 用法：./dev.sh cfg "D:/Games/.minecraft"
#
# 不切换工作目录：checkout 把资源检出到「当前目录」，脚本若 cd 到仓库根，
# 就会把资源写进源码仓库本身。这里只用 --project 指明项目位置。
set -e

root=$(cd "$(dirname "$0")" && pwd)

if [ ! -f "$root/.env" ]; then
    echo "错误：缺少 .env。" >&2
    echo "请复制 .env.example 为 .env，并把 MCASSET_HOME 改成仓库内的绝对路径。" >&2
    exit 1
fi

exec uv run --project "$root" --env-file "$root/.env" mcasset "$@"
