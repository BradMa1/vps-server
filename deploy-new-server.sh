#!/bin/bash
# 一键部署 Brad工具箱 到一台【全新的服务器】
#
# 适合：刚买了一台 VPS / 重装了系统，想一条命令把整个工具箱装上去并开机自启。
# 它会按顺序自动完成：装 Python 依赖 → 上传代码 → 配置 systemd 开机自启 → 启动并验证。
#
# 用法（在项目根目录）：
#   ./deploy-new-server.sh
#
# 也可以不交互，直接用环境变量指定（适合写脚本/批量部署）：
#   VPS_HOST=1.2.3.4 VPS_PASS='密码' VPS_ADMIN_PWD='站点密码' ./deploy-new-server.sh
#
# 说明：
#   - VPS_HOST / VPS_PASS     新服务器的 IP 和 root 密码（必填）
#   - VPS_ADMIN_PWD           工具箱站点的管理员密码（加班表等用，默认 admin）
#   - 脚本会记住你填的服务器信息，之后日常更新直接用 ./vps.sh deploy 即可
set -e

source "$(dirname "$0")/scripts/common.sh"
cd "$PROJECT_ROOT"

echo "=============================================="
echo "   Brad工具箱 · 一键部署到新服务器"
echo "=============================================="
echo

# --- 收集服务器信息 ---
if [ -z "${VPS_HOST:-}" ]; then
  read -r -p "新服务器的 IP： " VPS_HOST
  [ -n "$VPS_HOST" ] || { echo "错误: IP 不能为空"; exit 1; }
fi
if [ -z "${VPS_PASS:-}" ]; then
  read -r -s -p "root 密码（输入时不显示）： " VPS_PASS
  echo
  [ -n "$VPS_PASS" ] || { echo "错误: 密码不能为空"; exit 1; }
fi
if [ -z "${VPS_ADMIN_PWD:-}" ]; then
  read -r -p "站点管理员密码（加班表等用，直接回车用默认 admin）： " VPS_ADMIN_PWD
  VPS_ADMIN_PWD="${VPS_ADMIN_PWD:-admin}"
fi

export VPS_HOST VPS_PASS VPS_ADMIN_PWD

echo
echo "目标服务器: ${VPS_USER:-root}@${VPS_HOST}"
echo "管理员密码: ${VPS_ADMIN_PWD}"
echo

# --- 找带 paramiko 的 python ---
PY="$(find_python)" || {
  echo "错误: 找不到带 paramiko 的 python3，请先安装："
  echo "  pip3 install paramiko"
  exit 1
}

# --- 一键部署（--init 会装依赖 + 写 systemd + 开机自启）---
echo "开始部署（装依赖 + 上传代码 + 配开机自启 + 验证）..."
echo
"$PY" scripts/deploy_engine.py --all --init

echo
echo "=============================================="
echo "  ✅ 部署完成！"
echo "  访问: http://${VPS_HOST}:6789/"
echo
echo "  建议接下来做两件事："
echo "  1) 把服务器信息存起来，方便以后日常更新："
echo "     printf '%s' '${VPS_PASS}' > backups/.vps_pass && chmod 600 backups/.vps_pass"
echo "     export VPS_HOST='${VPS_HOST}'   # 或直接改 scripts 里的默认值"
echo "  2) 日常更新代码用: ./vps.sh deploy"
echo "=============================================="
