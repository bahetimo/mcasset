#!/usr/bin/env sh
# 本地开发入口：配置与冒烟工作区都落在仓库内的 .var 下，不碰 %APPDATA%。
#
# 用法：
#   ./dev.sh cfg "D:/Games/.minecraft"     # 配置仓库（写入 .var/mcasset）
#   ./dev.sh list                          # 在默认工作区 .var/workspace/default 里执行
#   ./dev.sh -at smoke2 checkout 1.20.1    # 在 .var/workspace/smoke2 里执行
#
# 所有工作区都是 .var/workspace/ 下的同级目录：默认工作区不能直接用这个父目录，
# 否则 -at 建出的子目录会让它变成「非空且有陌生内容」，checkout 会拒绝执行。
# -at 指定的目录必须已存在：冒烟工作区通常保留着上次检出的内容，自动新建会掩盖
# 路径写错的问题，因此这里直接报错，而不是替用户创建。
set -e

root=$(cd "$(dirname "$0")" && pwd)
workspaces="$root/.var/workspace"
name="default"

if [ "$1" = "-at" ]; then
    name=$2
    if [ -z "$name" ]; then
        echo "错误：-at 缺少目录名。" >&2
        echo "用法：dev.sh -at <目录名> <命令>；目录位于 .var/workspace/ 下。" >&2
        exit 1
    fi
    shift 2
fi

if [ ! -f "$root/.env" ]; then
    echo "错误：缺少 .env。" >&2
    echo "请复制 .env.example 为 .env，并把 MCASSET_HOME 改成仓库内的绝对路径。" >&2
    exit 1
fi

work="$workspaces/$name"
if [ ! -d "$work" ]; then
    if [ "$name" != "default" ]; then
        echo "错误：工作区目录不存在：$work" >&2
        echo "请先创建该目录（mkdir -p .var/workspace/$name），再重试。" >&2
        exit 1
    fi
    mkdir -p "$work"
fi

cd "$work"
exec uv run --project "$root" --env-file "$root/.env" mcasset "$@"
