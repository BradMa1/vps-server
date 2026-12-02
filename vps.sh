#!/bin/bash
# Brad工具箱（vps-server）—— 一键运维入口
#
# 在项目根目录运行：
#   ./vps.sh deploy      一键部署到 VPS（先自动备份数据，再传代码+重启+验证）
#   ./vps.sh backup      手动备份：把 VPS 的 data.json 拉到本机 backups/
#   ./vps.sh restore     把本地副本推回 VPS（覆盖线上数据，需确认）
#   ./vps.sh status      对比 VPS 与本地副本的时间
#   ./vps.sh list        查看本地备份文件
#   ./vps.sh help        显示帮助
#   ./vps.sh             不带参数 → 交互式菜单
#
# macOS 上也可以直接双击 vps.command，会打开终端显示同一个菜单。
set -e

cd "$(dirname "$0")"

usage() {
  cat <<'EOF'
Brad工具箱 · 一键运维

用法: ./vps.sh <命令> [选项]

  deploy              一键部署到 VPS（默认先自动备份线上数据）
    --no-backup         跳过部署前的自动备份
    --init              新服务器首次部署（装依赖 + systemd + 开机自启）
    --clean-legacy      清理 VPS 上旧布局遗留的工具目录
  backup              手动备份：把 VPS 全部数据拉到本机 backups/vps-data.tar.gz
  restore             把本地副本恢复（覆盖）到 VPS，会先让你确认
  status              对比 VPS 与本地副本的修改时间
  list                查看本地备份文件（纯本地，不需要密码）
  help                显示本帮助
  menu                交互式菜单

不带任何参数运行时，如果在终端里就显示菜单，否则显示本帮助。

密码：放在项目内 backups/.vps_pass（一行，chmod 600），脚本会自动读，
不会写进代码、也不会提交到 git。
EOF
}

do_backup() {
  bash scripts/backup.sh pull
}

do_deploy() {
  local skip=0
  local args=()
  local a
  for a in "$@"; do
    if [ "$a" = "--no-backup" ]; then
      skip=1
    else
      args+=("$a")
    fi
  done

  if [ "$skip" -eq 0 ]; then
    echo
    echo "→ 第 1 步 / 共 2 步：先把 VPS 数据备份到本机（防止部署出问题）"
    if ! bash scripts/backup.sh pull; then
      echo "❌ 备份失败，已中止部署（连不上 VPS 的话也部署不了）。"
      echo "   确认无需备份可加 --no-backup 跳过。"
      exit 1
    fi
    echo "→ 第 2 步 / 共 2 步：上传代码 + 重启 + 验证"
  else
    echo "→ 已跳过部署前备份（--no-backup）"
  fi
  echo
  bash scripts/deploy.sh "${args[@]}"
}

do_restore() {
  local confirmed=0
  local ans
  if [ "${1:-}" = "--yes" ] || [ "${FORCE_RESTORE:-}" = "1" ]; then
    confirmed=1
  elif [ -t 0 ]; then
    echo "⚠️  这一步会用本地副本【覆盖】VPS 上的全部业务数据（加班统计 + 英语笔记进度），线上较新的数据会丢失。"
    read -r -p "   确认继续请输入 yes： " ans
    [ "$ans" = "yes" ] && confirmed=1
  fi
  if [ "$confirmed" -ne 1 ]; then
    echo "已取消，VPS 数据未改动。"
    return 0
  fi
  bash scripts/backup.sh restore
}

menu() {
  local c
  while true; do
    echo
    echo "=========================================="
    echo "   Brad工具箱 · 一键运维"
    echo "=========================================="
    echo "  1) 部署到 VPS        （先备份数据，再传代码+重启）"
    echo "  2) 备份 VPS 数据     （拉到本机 backups/）"
    echo "  3) 恢复数据到 VPS    （覆盖线上，慎用）"
    echo "  4) 查看状态          （VPS / 本地副本时间）"
    echo "  5) 查看本地备份文件"
    echo "  0) 退出"
    echo
    read -r -p "请选择 [0-5]: " c
    case "$c" in
      1) do_deploy ;;
      2) do_backup ;;
      3) do_restore ;;
      4) bash scripts/backup.sh status ;;
      5) bash scripts/backup.sh list ;;
      0|q|Q|exit)
        echo "已退出。"
        read -r -p "按回车关闭窗口..." _
        exit 0
        ;;
      *) echo "没这个选项，请输 0-5" ;;
    esac
  done
}

CMD="${1:-}"
shift 2>/dev/null || true

case "$CMD" in
  deploy|d)   do_deploy "$@" ;;
  backup|b)   do_backup ;;
  restore|r)  do_restore "$@" ;;
  status|s)   bash scripts/backup.sh status ;;
  list|l)     bash scripts/backup.sh list ;;
  help|h|--help|-h) usage ;;
  menu)       menu ;;
  "")
    if [ -t 0 ]; then menu; else usage; fi
    ;;
  *)
    echo "错误: 未知命令 '$CMD'"
    echo
    usage
    exit 1
    ;;
esac
