#!/bin/bash
# Brad工具箱数据备份 —— 一键入口
#
# 用法:
#   bash scripts/backup.sh            # 从 VPS 拉最新数据到本地（默认动作）
#   bash scripts/backup.sh pull       # 同上
#   bash scripts/backup.sh list       # 查看本地副本信息
#   bash scripts/backup.sh status     # 对比 VPS 与本地副本时间
#   bash scripts/backup.sh restore    # 重装后：把本地副本推回 VPS 恢复
#
# 这里只负责找一个「带 paramiko」的 python 来跑 scripts/backup.py，
# 免得每次还要手动指定解释器路径。
# VPS 密码读 ~/.config/vps-backup/pass（chmod 600），不写死在脚本里。
set -e

cd "$(dirname "$0")/.."

# 依次尝试：macOS 框架 Python、PATH 中的 python3、常见托管 venv
CANDIDATES=(
  /Library/Frameworks/Python.framework/Versions/3.14/bin/python3
  python3
  "$HOME/.workbuddy/binaries/python/envs/default/bin/python3"
)

PY=""
for cand in "${CANDIDATES[@]}"; do
  [ -z "$cand" ] && continue
  if command -v "$cand" >/dev/null 2>&1 && "$cand" -c "import paramiko" >/dev/null 2>&1; then
    PY="$cand"; break
  fi
done

if [ -z "$PY" ]; then
  echo "错误: 找不到带 paramiko 的 python3，请先安装："
  echo "  pip3 install paramiko"
  exit 1
fi

ACTION="${1:-pull}"
exec "$PY" scripts/backup_engine.py "$ACTION"
