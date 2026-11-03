#!/usr/bin/env python3
"""vps-server 数据备份工具（本地 Mac 侧，防 VPS 整机故障）

所有工具的业务数据都集中在 VPS 的 /root/vps-server/data.json。
本工具把这份数据拉到本地 Mac 存一份异地副本（覆盖写单文件）；VPS 挂了也能恢复。

用法（在项目根目录，推荐用封装好的入口，它会自动挑带 paramiko 的解释器）：
  bash scripts/backup.sh            # 从 VPS 拉 data.json 到本地（默认动作，同 pull）
  bash scripts/backup.sh pull       # 同上
  bash scripts/backup.sh list       # 查看本地副本信息
  bash scripts/backup.sh status     # 对比 VPS 与本地副本的修改时间
  bash scripts/backup.sh restore    # 把本地副本推回 VPS（恢复）

本地副本就在项目内：backups/data.json.gz（单文件，覆盖写），另有一次性留档目录
backups/snapshots/（如重装前的历史副本）。整个 backups/ 已被 gitignore，不会误提交。

VPS 密码按优先级读取：环境变量 VPS_PASS > 项目内 backups/.vps_pass（chmod 600）
> 旧全局路径 ~/.config/vps-backup/pass（兼容历史配置）。
"""
import os
import sys
import gzip
import glob
import datetime

import paramiko

HOST = os.environ.get("VPS_HOST", "145.79.143.97")
USER = os.environ.get("VPS_USER", "root")
REMOTE_DATA = "/root/vps-server/data.json"
# 副本就放在项目里，跟代码一起管理，不再散落到家目录下
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL_DIR = os.path.join(PROJECT_ROOT, "backups")
LOCAL_FILE = os.path.join(LOCAL_DIR, "data.json.gz")      # 单文件，每次覆盖写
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


def pull():
    pw = get_pass()
    if not pw:
        sys.exit("ERROR: 找不到 VPS 密码（设 VPS_PASS 环境变量，或写 %s）" % PASS_FILE)
    os.makedirs(LOCAL_DIR, exist_ok=True)
    ssh = connect(pw)
    sftp = ssh.open_sftp()
    tmp = os.path.join(LOCAL_DIR, ".pulling.json")
    try:
        sftp.get(REMOTE_DATA, tmp)
    except Exception as e:
        if os.path.exists(tmp):
            os.remove(tmp)
        sys.exit("ERROR: 拉取 %s 失败: %s" % (REMOTE_DATA, e))
    finally:
        sftp.close()
        ssh.close()
    if not os.path.exists(tmp):
        sys.exit("ERROR: 没有拉到数据文件（远端可能不存在 %s）" % REMOTE_DATA)
    size = os.path.getsize(tmp)
    if size == 0:
        os.remove(tmp)
        sys.exit("ERROR: 拉到的 data.json 为空，已放弃（疑似异常）")
    # 覆盖写单文件（不保留历史，节省空间）
    with open(tmp, "rb") as fin, gzip.open(LOCAL_FILE, "wb") as fout:
        fout.writelines(fin)
    os.remove(tmp)
    log("已拉取 data.json (%d bytes) -> %s（已覆盖旧副本）" % (size, os.path.basename(LOCAL_FILE)))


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
    snaps = sorted(glob.glob(os.path.join(SNAPSHOT_DIR, "*.gz"))) if os.path.isdir(SNAPSHOT_DIR) else []
    if snaps:
        print("一次性留档（不会被覆盖）：")
        for s in snaps:
            _show(s)


def status():
    pw = get_pass()
    if not pw:
        sys.exit("ERROR: 找不到 VPS 密码")
    ssh = connect(pw)
    stdin, out, err = ssh.exec_command("stat -c %%Y %s 2>/dev/null" % REMOTE_DATA)
    v = out.read().decode().strip()
    ssh.close()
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
    print("将把本地副本恢复到 VPS（覆盖线上 data.json 并重启服务）...")
    ssh = connect(pw)
    sftp = ssh.open_sftp()
    remote_tmp = "/tmp/data-restore.json"
    sftp.put(LOCAL_FILE, remote_tmp)
    sftp.close()
    # 注意：exec_command 是异步的，必须等命令真正跑完再关连接，
    # 否则 gzip/systemctl 会被中途掐断，表面却报成功（曾导致静默失败）。
    cmd = (
        "gzip -dc %s > %s && systemctl restart vps-server && rm -f %s"
        % (remote_tmp, REMOTE_DATA, remote_tmp)
    )
    stdin, stdout, stderr = ssh.exec_command(cmd, timeout=120)
    err = stderr.read().decode(errors="replace").strip()
    rc = stdout.channel.recv_exit_status()
    if rc != 0:
        ssh.close()
        sys.exit("ERROR: 恢复命令执行失败(rc=%d): %s" % (rc, err or "(无 stderr)"))
    # 校验远端文件确实落盘且非空
    stdin, stdout, stderr = ssh.exec_command("stat -c %%s %s" % REMOTE_DATA)
    size = stdout.read().decode().strip()
    ssh.close()
    if not size.isdigit() or int(size) == 0:
        sys.exit("ERROR: 远端 %s 为空或不存在，恢复未生效" % REMOTE_DATA)
    log("已恢复并重启 vps-server（远端 data.json %s bytes）" % size)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "pull"
    if cmd in ("pull", "list", "status", "restore"):
        {"pull": pull, "list": list_backups, "status": status, "restore": restore}[cmd]()
    else:
        print(__doc__)
        sys.exit(1)
