#!/bin/bash
# 公共函数库：给 deploy.sh / backup.sh 用（不要直接执行，用 source 引入）
#
# 提供三样东西：
#   PROJECT_ROOT   项目根目录绝对路径（不管从哪个目录调用脚本都对）
#   find_python    找一个装了 paramiko 的 python3
#   ensure_pass    把 VPS 密码准备好并 export 成 VPS_PASS
#
# 抽出来是为了避免两个脚本各写一份探测逻辑、以后改一处漏一处。

COMMON_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$COMMON_DIR/.." && pwd)"

# 按优先级找解释器。Brad 的本机 python3 没有 paramiko，
# 只有框架版 Python 3.14 和托管 venv 有，所以不能写死 python3。
find_python() {
  local cand
  for cand in \
    /Library/Frameworks/Python.framework/Versions/3.14/bin/python3 \
    python3 \
    "$HOME/.workbuddy/binaries/python/envs/default/bin/python3" \
    /opt/homebrew/bin/python3 \
    /usr/bin/python3
  do
    if command -v "$cand" >/dev/null 2>&1 && "$cand" -c "import paramiko" >/dev/null 2>&1; then
      printf '%s' "$cand"
      return 0
    fi
  done
  return 1
}

# 密码优先级：环境变量 > 项目内 backups/.vps_pass > 旧全局路径 > 交互输入
# 成功后 VPS_PASS 已 export，子进程（python 引擎）可直接读。
ensure_pass() {
  if [ -n "${VPS_PASS:-}" ]; then
    export VPS_PASS
    return 0
  fi

  local f
  for f in "$PROJECT_ROOT/backups/.vps_pass" "$HOME/.config/vps-backup/pass"; do
    if [ -r "$f" ]; then
      VPS_PASS="$(cat "$f")"
      export VPS_PASS
      return 0
    fi
  done

  if [ -t 0 ]; then
    read -r -s -p "请输入 VPS root 密码: " VPS_PASS
    echo
    [ -n "$VPS_PASS" ] || { echo "错误: 密码为空"; return 1; }
    export VPS_PASS
    return 0
  fi

  echo "错误: 找不到 VPS 密码。" >&2
  echo "  把密码写进这个文件即可（只一行，别提交到 git）：" >&2
  echo "    $PROJECT_ROOT/backups/.vps_pass" >&2
  echo "  然后执行: chmod 600 $PROJECT_ROOT/backups/.vps_pass" >&2
  return 1
}
