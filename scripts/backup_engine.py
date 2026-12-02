#!/usr/bin/env python3
"""vps-server 数据备份工具（本地 Mac 侧，防 VPS 整机故障）

把所有工具的业务数据整体打包拉回本地，存一份异地副本。

备份范围（全部业务数据，缺一不可）：
  - data.json         加班统计等共享数据
  - en_progress/*.json 英语笔记的学习进度（每个账号一个文件）
  - en_users.json      英语笔记的账号密码哈希

用法（在项目根目录，推荐用封装好的入口，它会自动挑带 paramiko 的解释器）：
  bash scripts/backup.sh            # 从 VPS 拉全量数据到本地（默认动作，同 pull）
  bash scripts/backup.sh pull       # 同上
  bash scripts/backup.sh list       # 查看本地副本信息
  bash scripts/backup.sh status     # 对比 VPS 与本地副本时间
  bash scripts/backup.sh restore    # 把本地副本推回 VPS（恢复）
  bash scripts/backup.sh help       # 显示帮助

本地副本：backups/vps-data.tar.gz（单文件，覆盖写）。整个 backups/ 已被 gitignore。

VPS 密码按优先级读取：环境变量 VPS_PASS > 项目内 backups/.vps_pass（chmod 600）
> 旧全局路径 ~/.config/vps-backup/pass（兼容历史配置）。
"""
import os
import sys
import glob
import tarfile
import datetime

import paramiko

HOST = os.environ.get("VPS_HOST", "64.188.27.28")
USER = os.environ.get("VPS_USER", "root")
REMOTE_BASE = "/root/vps-server"

# 要备份的远端路径（相对 REMOTE_BASE）：文件 + 目录
REMOTE_FILES = ["data.json", "en_users.json"]
REMOTE_DIRS = ["en_progress"]

# 副本就放在项目里，跟代码一起管理，不再散落到家目录下
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL_DIR = os.path.join(PROJECT_ROOT, "backups")
LOCAL_FILE = os.path.join(LOCAL_DIR, "vps-data.tar.gz")   # 单文件，每次覆盖写
SNAPSHOT_DIR = os.path.join(LOCAL_DIR, "snapshots")       # 一次性留档，不算历史堆积

# 密码来源按优先级：环境变量 > 项目内 > 旧全局路径（兼容老配置）
PASS_FILE = os.path.join(LOCAL_DIR, ".vps_pass")
PASS_FILE_FALLBACK = os.path.expanduser("~/.config/vps-backup/pass")


def get_pass():
    p = os.environ.get("VPS_PASS")
    if p:
        return p
    for path in (PASS_FILE, PASS_FILE_FALLBACK):
        if os.path.exists(path):
            with open(path) as f:
                return f.read().strip()
    return None


def log(msg):
    print("[%s] %s" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg))


def connect(pw):
    try:
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        ssh.connect(HOST, username=USER, password=pw, timeout=20)
        return ssh
    except Exception as e:
        sys.exit(
            "ERROR: 连不上 VPS (%s@%s): %s\n"
            "  依次检查：① VPS 是否开机/重装中 ② IP 是否变了 ③ backups/.vps_pass 里的密码是否正确"
            % (USER, HOST, e)
        )


def _run(ssh, cmd, timeout=60):
    """执行远程命令，返回 (stdout, stderr, rc)"""
    stdin, stdout, stderr = ssh.exec_command(cmd, timeout=timeout)
    out = stdout.read().decode(errors="replace")
    err = stderr.read().decode(errors="replace")
    rc = stdout.channel.recv_exit_status()
    return out, err, rc


def _collect_remote_tar(ssh):
    """在 VPS 上把全部数据打成一个 tar 包，返回 tar 的字节内容。

    在远端用 tar 打包（而不是逐个 sftp），保证目录结构、文件一起保留，
    恢复时也能一键解回原位。
    """
    sftp = ssh.open_sftp()
    try:
        # 1) 收集要打包的路径列表（只打包真实存在的）
        paths = []
        for f in REMOTE_FILES:
            rp = "%s/%s" % (REMOTE_BASE, f)
            try:
                sftp.stat(rp)
                paths.append(f)
            except FileNotFoundError:
                pass
        for d in REMOTE_DIRS:
            rp = "%s/%s" % (REMOTE_BASE, d)
            try:
                sftp.stat(rp)
                paths.append(d)
            except FileNotFoundError:
                pass

        if not paths:
            raise RuntimeError("远端没有任何数据文件可备份（data.json 也不存在）")

        # 2) 在远端 tar 打包，直接读回字节流
        tar_cmd = "cd %s && tar czf - %s" % (REMOTE_BASE, " ".join(paths))
        stdin, stdout, stderr = ssh.exec_command(tar_cmd, timeout=120)
        data = stdout.read()
        err = stderr.read().decode(errors="replace").strip()
        rc = stdout.channel.recv_exit_status()
        if rc != 0 or not data:
            raise RuntimeError("远端打包失败(rc=%d): %s" % (rc, err or "(无输出)"))
        return data, paths
    finally:
        sftp.close()


def pull():
    pw = get_pass()
    if not pw:
        sys.exit("ERROR: 找不到 VPS 密码（设 VPS_PASS 环境变量，或写 %s）" % PASS_FILE)
    os.makedirs(LOCAL_DIR, exist_ok=True)
    ssh = connect(pw)
    try:
        data, paths = _collect_remote_tar(ssh)
    except RuntimeError as e:
        ssh.close()
        sys.exit("ERROR: %s" % e)
    ssh.close()

    # 覆盖写单文件（不保留历史，节省空间）
    with open(LOCAL_FILE, "wb") as f:
        f.write(data)
    size = len(data)
    log("已备份 %d 个数据项（%s）→ vps-data.tar.gz（%d bytes，已覆盖旧副本）"
        % (len(paths), "、".join(paths), size))


def _show(path):
    m = datetime.datetime.fromtimestamp(os.path.getmtime(path))
    print("  %s" % path)
    print("    大小: %-8s 更新于: %s"
          % (os.path.getsize(path), m.strftime("%Y-%m-%d %H:%M:%S")))


def list_backups():
    if not os.path.exists(LOCAL_FILE):
        print("（暂无本地副本，先跑一次 pull）")
    else:
        print("本地最新副本（单文件，覆盖写）：")
        _show(LOCAL_FILE)
        # 顺便列出包里包含哪些数据项
        try:
            with tarfile.open(LOCAL_FILE, "r:gz") as t:
                names = t.getnames()
            print("    包含 %d 个文件，其中：" % len(names))
            for cat in REMOTE_FILES + REMOTE_DIRS:
                n = sum(1 for x in names if x.startswith(cat))
                if n:
                    print("      - %s: %d 个" % (cat, n))
        except Exception:
            pass
    snaps = sorted(glob.glob(os.path.join(SNAPSHOT_DIR, "*.tar.gz"))) if os.path.isdir(SNAPSHOT_DIR) else []
    if snaps:
        print("一次性留档（不会被覆盖）：")
        for s in snaps:
            _show(s)


def status():
    pw = get_pass()
    if not pw:
        sys.exit("ERROR: 找不到 VPS 密码")
    ssh = connect(pw)
    out, _, _ = _run(ssh, "stat -c %%Y %s/data.json 2>/dev/null" % REMOTE_BASE)
    ssh.close()
    v = out.strip()
    rm = int(v) if v.isdigit() else None
    if rm:
        print("VPS 端 data.json 修改时间: %s" % datetime.datetime.fromtimestamp(rm).strftime("%Y-%m-%d %H:%M:%S"))
    else:
        print("VPS 端 data.json 修改时间: 未知（文件可能不存在）")
    if os.path.exists(LOCAL_FILE):
        lm = datetime.datetime.fromtimestamp(os.path.getmtime(LOCAL_FILE))
        print("本地副本更新于: %s" % lm.strftime("%Y-%m-%d %H:%M:%S"))
    else:
        print("本地暂无副本")


def restore():
    pw = get_pass()
    if not pw:
        sys.exit("ERROR: 找不到 VPS 密码")
    if not os.path.exists(LOCAL_FILE):
        sys.exit("ERROR: 本地没有副本可恢复（先 pull）")
    print("将把本地副本恢复到 VPS（覆盖线上全部数据并重启服务）...")
    ssh = connect(pw)
    sftp = ssh.open_sftp()
    remote_tmp = "/tmp/vps-data-restore.tar.gz"
    sftp.put(LOCAL_FILE, remote_tmp)
    sftp.close()
    # 解包回原位（先删旧的 en_progress 目录，避免残留已删除账号的旧文件）
    cmd = (
        "cd %s && rm -rf en_progress && tar xzf %s && "
        "systemctl restart vps-server && rm -f %s"
        % (REMOTE_BASE, remote_tmp, remote_tmp)
    )
    out, err, rc = _run(ssh, cmd, timeout=120)
    if rc != 0:
        ssh.close()
        sys.exit("ERROR: 恢复命令执行失败(rc=%d): %s" % (rc, err or "(无 stderr)"))
    # 校验远端 data.json 确实落盘且非空
    out, _, _ = _run(ssh, "stat -c %%s %s/data.json" % REMOTE_BASE)
    size = out.strip()
    ssh.close()
    if not size.isdigit() or int(size) == 0:
        sys.exit("ERROR: 远端 data.json 为空或不存在，恢复未生效")
    log("已恢复并重启 vps-server（远端 data.json %s bytes）" % size)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "pull"
    if cmd in ("pull", "list", "status", "restore"):
        {"pull": pull, "list": list_backups, "status": status, "restore": restore}[cmd]()
    else:
        print(__doc__)
        sys.exit(1)
