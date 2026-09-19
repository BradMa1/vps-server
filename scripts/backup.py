#!/usr/bin/env python3
"""vps-server 数据备份工具（本地 Mac 侧，防 VPS 整机故障）

所有工具的业务数据都集中在 VPS 的 /root/vps-server/data.json。
本工具把这份数据定期拉到本地 Mac 存一份异地副本；VPS 挂了也能恢复。

用法（在 Mac 上运行，需要 paramiko）：
  python3 scripts/backup.py            # 从 VPS 拉 data.json 到本地（默认动作，同 pull）
  python3 scripts/backup.py pull       # 同上
  python3 scripts/backup.py list       # 列出本地已有副本
  python3 scripts/backup.py status     # 对比 VPS 与本地最新副本的修改时间
  python3 scripts/backup.py restore              # 把最新本地副本推回 VPS（恢复）
  python3 scripts/backup.py restore 20260919-083857  # 恢复指定时间戳的副本

VPS 密码：优先读环境变量 VPS_PASS，否则读 ~/.config/vps-backup/pass（chmod 600）。
"""
import os
import sys
import gzip
import datetime
import glob

HOST = os.environ.get("VPS_HOST", "145.79.143.97")
USER = os.environ.get("VPS_USER", "root")
REMOTE_DATA = "/root/vps-server/data.json"
LOCAL_DIR = os.path.expanduser("~/WorkBuddy/vps-backups/vps-server")
KEEP = 30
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


def latest_local():
    fs = sorted(glob.glob(os.path.join(LOCAL_DIR, "data-*.json.gz")))
    return fs[-1] if fs else None


def connect(pw):
    import paramiko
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
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = os.path.join(LOCAL_DIR, "data-%s.json.gz" % ts)
    with open(tmp, "rb") as fin, gzip.open(dest, "wb") as fout:
        fout.writelines(fin)
    os.remove(tmp)
    log("已拉取 data.json (%d bytes) -> %s" % (size, os.path.basename(dest)))
    # 保留最近 KEEP 份，超出删最旧
    fs = sorted(glob.glob(os.path.join(LOCAL_DIR, "data-*.json.gz")))
    while len(fs) > KEEP:
        old = fs.pop(0)
        os.remove(old)
        log("清理旧副本: %s" % os.path.basename(old))
    log("本地保留 %d 份" % len(fs))


def list_backups():
    fs = sorted(glob.glob(os.path.join(LOCAL_DIR, "data-*.json.gz")))
    if not fs:
        print("（暂无本地副本，先跑一次 pull）")
        return
    print("本地副本（共 %d 份，保留最近 %d 份）：" % (len(fs), KEEP))
    for f in fs:
        ts = os.path.basename(f)[5:-8]
        sz = os.path.getsize(f)
        print("  %s   %d bytes" % (ts, sz))


def status():
    pw = get_pass()
    if not pw:
        sys.exit("ERROR: 找不到 VPS 密码")
    ssh = connect(pw)
    stdin, out, err = ssh.exec_command("stat -c %%Y %s 2>/dev/null" % REMOTE_DATA)
    v = out.read().decode().strip()
    ssh.close()
    rm = int(v) if v.isdigit() else None
    loc = latest_local()
    if rm:
        print("VPS 端 data.json 修改时间: %s" % datetime.datetime.fromtimestamp(rm).strftime("%Y-%m-%d %H:%M:%S"))
    else:
        print("VPS 端 data.json 修改时间: 未知（文件可能不存在）")
    if loc:
        print("本地最新副本: %s" % os.path.basename(loc)[5:-8])
    else:
        print("本地暂无副本")


def restore(arg=None):
    pw = get_pass()
    if not pw:
        sys.exit("ERROR: 找不到 VPS 密码")
    fs = sorted(glob.glob(os.path.join(LOCAL_DIR, "data-*.json.gz")))
    if not fs:
        sys.exit("ERROR: 本地没有副本可恢复")
    if arg:
        cand = [f for f in fs if os.path.basename(f)[5:-8] == arg]
        if not cand:
            sys.exit("ERROR: 找不到时间戳 %s 的副本" % arg)
        src = cand[0]
    else:
        src = fs[-1]
    ts = os.path.basename(src)[5:-8]
    print("将把本地副本 %s 恢复到 VPS（覆盖线上 data.json 并重启服务）..." % ts)
    ssh = connect(pw)
    sftp = ssh.open_sftp()
    remote_tmp = "/tmp/data-restore.json"
    sftp.put(src, remote_tmp)
    sftp.close()
    ssh.exec_command(
        "gzip -dc %s > %s && systemctl restart vps-server && rm -f %s"
        % (remote_tmp, REMOTE_DATA, remote_tmp)
    )
    ssh.close()
    log("已恢复 %s 并重启 vps-server" % ts)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "pull"
    if cmd in ("pull", "list", "status", "restore"):
        {"pull": pull, "list": list_backups, "status": status, "restore": lambda: restore(sys.argv[2] if len(sys.argv) > 2 else None)}[cmd]()
    else:
        print(__doc__)
        sys.exit(1)
