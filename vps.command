#!/bin/bash
# macOS 双击运行：打开终端显示 Brad工具箱 一键运维菜单
# 如果双击没反应，先在终端里执行一次：chmod +x vps.command vps.sh
cd "$(dirname "$0")" || exit 1
exec ./vps.sh menu
