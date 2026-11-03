#!/bin/bash
# 一键部署 Brad工具箱 到 VPS（一般由根目录的 ./vps.sh deploy 调用）
#
# 用法:
#   bash scripts/deploy.sh                      # 更新全部代码 + 重启 + 验证（最常用）
#   bash scripts/deploy.sh --init               # 新服务器首次部署(装依赖+systemd+开机自启)
#   bash scripts/deploy.sh --clean-legacy      # 清理 VPS 上旧布局遗留目录
#   VPS_HOST=1.2.3.4 bash scripts/deploy.sh --init   # 指定目标服务器
#
# 参数全部透传给 deploy_engine.py；这里固定补 --all（部署全部工具），
# 免得只传 --init 时引擎退化成「只部署 json2csv 一个工具」。
# 密码由 common.sh 统一准备，绝不写死在脚本里。
set -e

source "$(dirname "$0")/common.sh"
cd "$PROJECT_ROOT"

ensure_pass

PY="$(find_python)" || {
  echo "错误: 找不到带 paramiko 的 python3，请先安装："
  echo "  pip3 install paramiko"
  exit 1
}

exec "$PY" scripts/deploy_engine.py --all "$@"
