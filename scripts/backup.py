#!/usr/bin/env python3
"""vps-server 数据备份工具（本地 Mac 侧，防 VPS 整机故障）

所有工具的业务数据都集中在 VPS 的 /root/vps-server/data.json。
本工具把这份数据拉到本地 Mac 存一份异地副本（覆盖写单文件）；VPS 挂了也能恢复。

用法（在 Mac 上运行，需要 paramiko）：
  python3 scripts/backup.py            # 从 VPS 拉 data.json 到本地（默认动作，同 pull）
  python3 scripts/backup.py pull       # 同上
  python3 scripts/backup.py list       # 查看本地副本信息
  python3 scripts/backup.py status     # 对比 VPS 与本地副本的修改时间
  python3 scripts/backup.py restore    # 把本地副本推回 VPS（恢复）

VPS 密码：优先读环境变量 VPS_PASS，否则读 ~/.config/vps-backup/pass（chmod 600）。
"""
import os
import sys
import gzip
import datetime

import paramiko

HOST = os.environ.get("VPS_HOST", "145.79.143.97")
USER = os.environ.get("VPS_USER", "root")
REMOTE_DATA = "/root/vps-server/data.json"
LOCAL_DIR = os.path.expanduser("~/WorkBuddy/vps-backups/vps-server")
LOCAL_FILE = os.path.join(LOCAL_DIR, "data.json.gz")  # 单文件，每次覆盖写
PASS_FILE = os.path.expanduser("~/.config/vps-backup/pass")


def get_pass():
    p = os.environ.get("VPS_PASS")
    if p:
        return p
    if os.path.exists(PASS_FILE):
        with open(PASS_FILE) as f:
            return f.read().strip()
    return None


def log(msg):
    print("[%s] %s" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg))


def connect(pw):
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, username=USER, password=pw, timeout=20)
    return ssh


def pull():
    pw = get_pass()
    if not pw:
        sys.exit("ERROR: 找不到 VPS 密码（设 VPS_PASS 环境变量，或写 ~/.config/vps-backup/pass）")
    os.makedirs(LOCAL_DIR, exist_ok=True)
    ssh = connect(pw)
    sftp = ssh.open_sftp()
    tmp = os.path.join(LOCAL_DIR, ".pulling.json")
    try:
        sftp.get(REMOTE_DATA, tmp)
    finally:
        sftp.close()
        ssh.close()
    size = os.path.getsize(tmp)
    if size == 0:
        os.remove(tmp)
        sys.exit("ERROR: 拉到的 data.json 为空，已放弃（疑似异常）")
    # 覆盖写单文件（不保留历史，节省空间）
    with open(tmp, "rb") as fin, gzip.open(LOCAL_FILE, "wb") as fout:
        fout.writelines(fin)
    os.remove(tmp)
    log("已拉取 data.json (%d bytes) -> %s（已覆盖旧副本）" % (size, os.path.basename(LOCAL_FILE)))


def list_backups():
    if not os.path.exists(LOCAL_FILE):
        print("（暂无本地副本，先跑一次 pull）")
        return
    mtime = datetime.datetime.fromtimestamp(os.path.getmtime(LOCAL_FILE))
    print("本地副本（单文件，覆盖写）：")
    print("  %s" % LOCAL_FILE)
    print("  大小: %d bytes    更新于: %s"
          % (os.path.getsize(LOCAL_FILE), mtime.strftime("%Y-%m-%d %H:%M:%S")))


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
