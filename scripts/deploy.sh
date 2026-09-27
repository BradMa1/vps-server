#!/bin/bash
# 一键部署 Brad工具箱 到 VPS
#
# 用法:
#   VPS_PASS='密码' bash deploy.sh                 # 更新代码 + 重启（默认服务器）
#   VPS_PASS='密码' bash deploy.sh --init          # 新服务器首次部署(装依赖+systemd+开机自启)
#   VPS_HOST=1.2.3.4 VPS_PASS='密码' bash deploy.sh --init
#
# 不带 VPS_PASS 时交互式输入(不回显)。VPS_HOST / VPS_USER / VPS_ADMIN_PWD 若未设置，
# 由 scripts/deploy_engine.py 自动取默认值（145.79.143.97 / root / admin），此处不再重复声明。
#
# 安全: 密码只从环境变量或交互读取，绝不写死在脚本里。
set -e

# 本脚本位于 scripts/ 下，项目根目录是它的上一级
cd "$(dirname "$0")/.."

# 仅解析 --init（新服务器首次部署标志）
INIT_FLAG=""
for arg in "$@"; do
  [ "$arg" = "--init" ] && INIT_FLAG="--init"
done

# 仅在未设置 VPS_PASS 且处于终端时，交互式输入（不回显）
if [ -z "${VPS_PASS:-}" ] && [ -t 0 ]; then
  read -r -s -p "请输入 VPS root 密码: " VPS_PASS
  echo
fi

# 还是没有的话，读项目内 backups/.vps_pass（已 gitignore，权限 600），
# 跟备份工具保持一致，不用每次手输。
if [ -z "${VPS_PASS:-}" ] && [ -r backups/.vps_pass ]; then
  VPS_PASS="$(cat backups/.vps_pass)"
fi

# 只透传“已显式设置”的变量；空值不传，以免覆盖 deploy_engine.py 的默认值
ENV_ARGS=()
[ -n "${VPS_PASS:-}" ]      && ENV_ARGS+=(VPS_PASS="$VPS_PASS")
[ -n "${VPS_HOST:-}" ]      && ENV_ARGS+=(VPS_HOST="$VPS_HOST")
[ -n "${VPS_USER:-}" ]      && ENV_ARGS+=(VPS_USER="$VPS_USER")
[ -n "${VPS_ADMIN_PWD:-}" ] && ENV_ARGS+=(VPS_ADMIN_PWD="$VPS_ADMIN_PWD")

# 找一个带 paramiko 的 python3（优先 macOS 系统框架 Python，其次 PATH 中的 python3）
PY=""
for cand in /Library/Frameworks/Python.framework/Versions/3.14/bin/python3 python3 \
           "$HOME/.workbuddy/binaries/python/envs/default/bin/python3"; do
  if command -v "$cand" >/dev/null 2>&1 && "$cand" -c "import paramiko" >/dev/null 2>&1; then
    PY="$cand"; break
  fi
done
[ -z "$PY" ] && { echo "错误: 找不到带 paramiko 的 python3，请先 pip install paramiko"; exit 1; }

exec env "${ENV_ARGS[@]}" \
  "$PY" \
  scripts/deploy_engine.py --all $INIT_FLAG
