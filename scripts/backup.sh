#!/bin/bash
# Brad工具箱数据备份 —— 一键入口（一般由根目录的 ./vps.sh backup 调用）
#
# 用法:
#   bash scripts/backup.sh            # 从 VPS 拉最新数据到本地（默认动作）
#   bash scripts/backup.sh pull       # 同上
#   bash scripts/backup.sh list       # 查看本地副本信息
#   bash scripts/backup.sh status     # 对比 VPS 与本地副本时间
#   bash scripts/backup.sh restore    # 重装后：把本地副本推回 VPS 恢复
#   bash scripts/backup.sh help       # 显示帮助
#
# 这里只负责找带 paramiko 的 python、准备密码，再交给 scripts/backup_engine.py。
# 本地副本在项目内 backups/vps-data.tar.gz（单文件覆盖写，含全部业务数据），整个目录已 gitignore。
set -e

source "$(dirname "$0")/common.sh"
cd "$PROJECT_ROOT"

ACTION="${1:-pull}"

if [ "$ACTION" = "help" ] || [ "$ACTION" = "--help" ] || [ "$ACTION" = "-h" ]; then
  # 只打印文件头的注释块（第 2 行到注释结束），别把 set -e 也带出来
  sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'
  exit 0
fi

case "$ACTION" in
  pull|list|status|restore) ;;
  *)
    echo "错误: 未知动作 '$ACTION'"
    echo "可用: pull(默认) / list / status / restore / help"
    exit 1
    ;;
esac

# list 是纯本地查看，不需要连 VPS，也就不需要密码
if [ "$ACTION" != "list" ]; then
  ensure_pass
fi

PY="$(find_python)" || {
  echo "错误: 找不到带 paramiko 的 python3，请先安装："
  echo "  pip3 install paramiko"
  exit 1
}

exec "$PY" scripts/backup_engine.py "$ACTION"
