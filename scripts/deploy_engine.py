#!/usr/bin/env python3
"""Deploy vps-server updates to VPS via paramiko SSH

用法:
  VPS_PASS='xxx' python3 scripts/deploy_engine.py                 # 部署默认服务器(更新代码+重启)
  VPS_PASS='xxx' python3 scripts/deploy_engine.py --init         # 新服务器首次部署(装依赖+写systemd+开机自启)
  VPS_HOST=1.2.3.4 VPS_PASS='xxx' python3 scripts/deploy_engine.py --init   # 指定目标服务器
  VPS_USER=root VPS_ADMIN_PWD='admin' ...                                  # 可选覆盖

环境变量:
  VPS_HOST      目标服务器 IP (默认 64.188.27.28)
  VPS_USER      登录用户 (默认 root)
  VPS_PASS      root 密码 (必填)
  VPS_ADMIN_PWD 加班表等管理员密码 (默认 admin)
"""
import os, sys, time, argparse

try:
    import paramiko
except ImportError:
    print("[错误] 需要 paramiko 库: pip install paramiko")
    sys.exit(1)

# 项目根目录（scripts/ 的上一级），加进 sys.path 才能 import tools 包
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from tools import TOOLS, TOOLS_ROOT
except ImportError as e:
    print("[错误] 无法导入工具清单 tools/__init__.py: %s" % e)
    sys.exit(1)

# ===== 配置（可通过环境变量覆盖） =====
HOST = os.environ.get('VPS_HOST', '64.188.27.28')
USER = os.environ.get('VPS_USER', 'root')
PWD  = os.environ.get('VPS_PASS', '')
ADMIN_PWD = os.environ.get('VPS_ADMIN_PWD', 'admin')  # 管理员密码，与 VPS 密码独立
REMOTE_BASE = '/root/vps-server'
# deploy_engine.py 在 scripts/ 目录下，项目根目录是上一级
LOCAL_BASE  = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 工具清单不再在这里手写：统一读 tools/__init__.py，避免和服务端路由不一致
# （历史上就是两处重复维护，才出现过「部署后验证假 404」）
TOOL_DIRS = [t['dir'] for t in TOOLS]           # tools/ 下的子目录名
TOOL_URL = {t['dir']: t['url'] for t in TOOLS}  # 子目录 -> 线上访问路径
# 根目录文件（每次发布都会上传）
# 写成 (本地相对路径, 远端子目录) 二元组：带子目录的文件必须显式给出目标目录，
# 否则 basename 会把 "tools/" 前缀抹掉，传成 /root/vps-server/__init__.py
# （踩过：导致 `import tools` 失败、服务反复重启）。
ROOT_FILES = [
    ('app.py', ''),
    ('index.html', ''),
    ('requirements.txt', ''),
    ('tools/__init__.py', TOOLS_ROOT),
]

# 工具目录下需要额外上传的文件（除 index.html 外），键 = 工具目录名，值 = 文件名列表
# 例如英语笔记的 dict.js（单词词条数据），否则复习时点词条会 404
TOOL_EXTRA_FILES = {
    'english-notes': ['dict.js', 'words.js'],
}

def run(ssh, cmd, timeout=180):
    """在远程执行命令，返回 (stdout, stderr, rc)"""
    stdin, stdout, stderr = ssh.exec_command(cmd, timeout=timeout)
    out = stdout.read().decode(errors='replace')
    err = stderr.read().decode(errors='replace')
    rc = stdout.channel.recv_exit_status()
    return out, err, rc

def deploy_file(sftp, local_rel, remote_dir):
    """上传单个文件"""
    local_path = os.path.join(LOCAL_BASE, local_rel)
    remote_path = os.path.join(remote_dir, os.path.basename(local_rel))

    if not os.path.exists(local_path):
        print(f"  ⚠️  跳过: {local_rel} (不存在)")
        return False

    # 确保远程目录存在
    try:
        sftp.stat(remote_dir)
    except FileNotFoundError:
        parts = remote_dir.strip('/').split('/')
        current = ''
        for p in parts:
            current += '/' + p
            try:
                sftp.stat(current)
            except FileNotFoundError:
                sftp.mkdir(current)

    sftp.put(local_path, remote_path)
    print(f"  ✓ {local_rel}")
    return True

def install_deps(ssh):
    """在新服务器上装依赖（尽力而为：先普通 pip，失败再 --break-system-packages）"""
    print("  [init] 安装依赖...")
    candidates = [
        f"cd {REMOTE_BASE} && python3 -m pip install -q -r requirements.txt",
        f"cd {REMOTE_BASE} && python3 -m pip install -q --break-system-packages -r requirements.txt",
    ]
    for c in candidates:
        out, err, rc = run(ssh, c, timeout=300)
        if rc == 0:
            print("    依赖安装完成 ✅")
            return True
        print(f"    尝试失败: {err.strip()[:160]}")
    print("    ⚠️  依赖安装可能未成功，请手动检查")
    return False

def write_systemd(ssh):
    """写入并启用 systemd 单元（Restart=always，开机自启）"""
    print("  [init] 配置 systemd 开机自启...")
    out, _, _ = run(ssh, "command -v python3")
    py = out.strip() or 'python3'
    unit = (
        "[Unit]\n"
        "Description=Brad工具箱 - VPS Server\n"
        "After=network.target\n\n"
        "[Service]\n"
        "Type=simple\n"
        f"WorkingDirectory={REMOTE_BASE}\n"
        f"Environment=VPS_ADMIN_PWD={ADMIN_PWD}\n"
        f"ExecStart={py} {REMOTE_BASE}/app.py\n"
        "Restart=always\n"
        "RestartSec=5s\n\n"
        "[Install]\n"
        "WantedBy=multi-user.target\n"
    )
    # 用 heredoc 写文件（避免引号/变量展开问题）
    cmd = "cat > /etc/systemd/system/vps-server.service <<'EOF'\n" + unit + "EOF\n"
    run(ssh, cmd)
    run(ssh, "systemctl daemon-reload")
    run(ssh, "systemctl enable vps-server")
    run(ssh, "systemctl restart vps-server")
    print("    systemd 已配置 ✅")

def clean_legacy(ssh):
    """删除 VPS 上旧布局遗留的顶层工具目录。

    工具页面已从 /root/vps-server/<工具名>/ 迁到 /root/vps-server/tools/<工具名>/，
    旧目录会变成没人引用的重复文件。这里只删已知的 7 个工具目录，
    data.json、backup_data.sh、data.json.bak 等数据/运维文件一律不动。
    """
    paths = ' '.join(os.path.join(REMOTE_BASE, d) for d in TOOL_DIRS)
    print("  [clean] 清理旧的工具目录（数据文件 data.json 及其备份保留不动）...")
    out, err, rc = run(ssh, "rm -rf %s" % paths, timeout=120)
    print("    rc=%d %s" % (rc, err.strip()[:200]))


def restart_server(ssh):
    """重启服务：优先 systemd，否则回退 nohup（兼容未配置 systemd 的旧服务器）"""
    print("  Restarting Flask...", end=' ')
    cmd = (
        "if systemctl list-unit-files 2>/dev/null | grep -q '^vps-server.service'; then "
        "  systemctl restart vps-server && echo SYSTEMD; "
        "else "
        f"  fuser -k 6789/tcp 2>/dev/null; sleep 1; cd {REMOTE_BASE} && "
        f"VPS_ADMIN_PWD='{ADMIN_PWD}' nohup python3 app.py > server.log 2>&1 & echo NOHUP; "
        "fi"
    )
    try:
        out, err, rc = run(ssh, cmd, timeout=60)
        print(out.strip() or "(done)")
    except Exception as e:
        # systemctl restart 偶发读超时；命令本身通常已执行，交给后面的 verify 判断
        print("(restart 响应超时，继续用后面的路由验证确认: %s)" % str(e)[:80])

def verify(ssh, path, retries=4):
    """验证某个路由是否正常响应（path 形如 /diff/）。

    systemd restart 是异步的，服务可能还没起来就收到 000/超时。
    以前这里直接抛异常把整个部署脚本打断（上传其实已经成功了），
    现在失败会重试几次，实在不通也只返回错误码、不影响后续验证。
    """
    last = "no-response"
    for i in range(retries):
        if i:
            time.sleep(2)
        try:
            stdin, stdout, stderr = ssh.exec_command(
                'curl -s -m 5 -o /dev/null -w "%{http_code}" http://localhost:6789' + path,
                timeout=10
            )
            last = stdout.read().decode().strip() or "no-response"
            if last == "200":
                return last
        except Exception:
            last = "timeout"
    return last

def main():
    parser = argparse.ArgumentParser(description='部署 vps-server 到 VPS')
    parser.add_argument('target', nargs='?', default='json2csv',
                        help='部署目标: 工具名')
    parser.add_argument('--all', action='store_true', help='部署所有工具')
    parser.add_argument('--init', action='store_true',
                        help='新服务器首次部署：装依赖 + 写 systemd 单元 + 开机自启')
    parser.add_argument('--clean-legacy', action='store_true',
                        help='删除 VPS 上旧布局遗留的顶层工具目录（数据文件不受影响）')
    args = parser.parse_args()

    # 确定要部署的工具
    if args.all:
        targets = TOOL_DIRS[:]
    elif args.target in TOOL_DIRS:
        targets = [args.target]
    else:
        print(f"[错误] 无效目标: {args.target}")
        print(f"  可选: {', '.join(TOOL_DIRS)} 或 --all")
        sys.exit(1)

    if not PWD:
        print(f"[错误] 未设置 VPS 密码")
        print(f"  请通过环境变量传入: VPS_PASS='yourpass' {sys.argv[0]}")
        sys.exit(1)

    # 1. SSH 连接
    print(f"[1/3] Connecting to {USER}@{HOST}...")
    try:
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        ssh.connect(HOST, username=USER, password=PWD,
                    timeout=20, banner_timeout=20, auth_timeout=20)
    except Exception as e:
        print(f"  ❌ 连接失败: {e}")
        sys.exit(1)

    sftp = ssh.open_sftp()

    # 2. 上传文件
    total = len(targets) + len(ROOT_FILES)
    print(f"[2/3] Uploading {total} file(s)...")

    # 上传工具页面
    for t in targets:
        local_rel = os.path.join(TOOLS_ROOT, t, 'index.html')
        remote_dir = os.path.join(REMOTE_BASE, TOOLS_ROOT, t)
        deploy_file(sftp, local_rel, remote_dir)
        # 上传该工具的额外文件（如 dict.js）
        for extra in TOOL_EXTRA_FILES.get(t, []):
            extra_rel = os.path.join(TOOLS_ROOT, t, extra)
            deploy_file(sftp, extra_rel, remote_dir)

    # 上传根目录文件
    for f, sub in ROOT_FILES:
        remote_dir = os.path.join(REMOTE_BASE, sub) if sub else REMOTE_BASE
        deploy_file(sftp, f, remote_dir)

    sftp.close()

    # 3. 初始化（仅 --init）或 重启 + 验证
    print(f"[3/3] {'Init & ' if args.init else ''}Restart & verify...")
    if args.clean_legacy:
        clean_legacy(ssh)
    if args.init:
        install_deps(ssh)
        write_systemd(ssh)
    else:
        restart_server(ssh)

    verified_all = True
    for t in targets:
        path = TOOL_URL.get(t, '/' + t + '/')
        status = verify(ssh, path)
        ok = status == '200'
        print(f"  {'✅' if ok else '⚠️'}  {path} → HTTP {status}")
        if not ok:
            verified_all = False

    # 额外验证健康检查端点（同样走带重试的 verify）
    status = verify(ssh, '/status')
    print(f"  {'✅' if status=='200' else '⚠️'}  /status → HTTP {status}")
    if status != '200':
        verified_all = False

    ssh.close()
    print()
    if verified_all:
        print(f"  ✅ 全部完成！https://bradtool.55513405.xyz/")
    else:
        print(f"  ⚠️  部分验证失败，请手动检查")

if __name__ == '__main__':
    main()
