# vps-server — Brad工具箱

**Brad工具箱** — 部署在 VPS 上的在线工具集（纯前端 + Flask 后端）。

🔗 **线上示例**: https://bradtool.55513405.xyz/

---

## 工具列表

| 工具 | 路径 | 说明 |
|------|------|------|
| 🏠 导航首页 | `/` | 所有工具入口 |
| 📄 文本对比 | `/diff/` | 代码/配置/文件夹对比，支持粘贴/上传/URL/文件夹 |
| 📊 加班统计 | `/overtime/` | 月历视图，多人编辑，需管理员密码 |
| 💰 薪资计算 | `/salary/` | 底薪+绩效+加班费+汇率换算 |
| 📱 二维码 | `/qrcode/` | 文本/链接生成二维码，下载 PNG |
| 🔄 JSON 转 CSV | `/json2csv/` | 多 JSON 合并、嵌套展开、预览下载 |
| 📝 Markdown 编辑器 | `/markdown/` | 实时渲染预览、同步滚动、导出 HTML/MD |
| 🗂️ 批量重命名 | `/rename/` | 上传/路径输入 + 时间戳/查找替换/序列/正则重命名 |

---

## 部署指南

### 前提条件

- 一台 Linux VPS（Debian 11+ / Ubuntu 20+ / CentOS 7+）
- Python 3.8+
- root 权限
- （可选）一个域名 + Cloudflare，用于 HTTPS

---

### 上传代码到服务器

在**本机**执行：

```bash
scp -r /Users/brad/WorkBuddy/Claw/vps-server root@你的服务器IP:/root/
```

> 💡 如果你把项目放到了 GitHub/Gitee 等代码托管平台，也可以用 `git clone` 代替上面的 scp。

---

### 第二步：安装依赖

```bash
cd /root/vps-server
pip install -r requirements.txt
```

> 💡 如果提示 `pip: command not found`，先装 Python pip：
> ```bash
> # Debian/Ubuntu
> apt install python3-pip -y
>
> # CentOS
> yum install python3-pip -y
> ```

---

### 第三步：设置管理员密码并启动

```bash
cd /root/vps-server

# 设置管理员密码（重要！用于加班统计等需要登录的功能）
export VPS_ADMIN_PWD='你的密码'

# 前台启动（测试用，Ctrl+C 可停止）
python3 app.py

# 后台启动（正式运行）
nohup python3 app.py > server.log 2>&1 &
```

启动后访问: `http://你的服务器IP:6789/`

---

### 第四步：配置防火墙

如果访问不了，检查服务器防火墙是否放行了 6789 端口：

```bash
# 查看防火墙状态
ufw status                       # Debian/Ubuntu
firewall-cmd --list-all          # CentOS

# 放行 6789 端口
ufw allow 6789                   # Debian/Ubuntu
firewall-cmd --add-port=6789/tcp --permanent && firewall-cmd --reload  # CentOS
```

> 也要检查云服务商（阿里云/腾讯云/AWS）的安全组/防火墙规则，确保 6789 端口已放行。

---

### 第五步：配置域名 + HTTPS（可选）

推荐用 **Cloudflare** 免费代理，自动带 HTTPS：

1. 在 Cloudflare 添加 DNS 记录：

   ```
   类型: A
   名称: 你自己选（如 tools）
   内容: 你的 VPS IP 地址
   代理: 开启（橙色云朵图标）
   ```

2. 在 Cloudflare SSL/TLS 设置中：
   - SSL/TLS 加密模式 → **Full** 或 **Flexible**
   - （可选）开启「Always Use HTTPS」

3. 然后就可以通过 `https://你的域名:6789/` 访问了。

   如果不想带端口，在 Cloudflare → Rules → Origin Rules 加一条：

   ```
   类型: 重写端口
   目标端口: 6789
   匹配: 主机名为你的域名
   ```

   这样访问 `https://你的域名/` 就等于访问 `你的VPS:6789/`。

---

### 第六步：设置开机自启（可选）

用 systemd 让服务随系统启动：

```bash
cat > /etc/systemd/system/vps-server.service << 'EOF'
[Unit]
Description=Brad工具箱 - VPS Server
After=network.target

[Service]
Type=simple
WorkingDirectory=/root/vps-server
Environment=VPS_ADMIN_PWD=你的密码
ExecStart=/usr/bin/python3 /root/vps-server/app.py
Restart=on-failure
RestartSec=5s

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable vps-server
systemctl start vps-server
```

---

## 一键部署脚本（推荐）

项目自带 `deploy.sh`，一条命令完成「上传代码 + 重启服务」，并支持**部署到任意服务器**。

```bash
# 1. 更新到默认服务器（当前线上服务器）
VPS_PASS='你的VPS密码' bash deploy.sh

# 2. 部署到指定服务器（更新代码 + 重启）
VPS_HOST=1.2.3.4 VPS_PASS='你的VPS密码' bash deploy.sh

# 3. 新服务器首次部署（自动装依赖 + 写 systemd 单元 + 开机自启）
VPS_HOST=1.2.3.4 VPS_PASS='你的VPS密码' bash deploy.sh --init

# 4. 不带密码运行 → 交互式输入（不回显）
VPS_HOST=1.2.3.4 bash deploy.sh --init
```

环境变量说明：

| 变量 | 作用 | 默认值 |
|------|------|--------|
| `VPS_HOST` | 目标服务器 IP | `145.79.143.97`（当前线上） |
| `VPS_USER` | 登录用户 | `root` |
| `VPS_PASS` | VPS root 密码（必填，或交互输入） | 无 |
| `VPS_ADMIN_PWD` | 管理员密码（与 VPS 登录密码独立） | `admin` |
| `--init` 参数 | 新服务器首次部署时加，自动装依赖 + 配置 systemd 开机自启 | 不加 |

> 🔒 安全：脚本**绝不**把密码写死。优先用 `VPS_PASS` 环境变量，没有就交互输入（屏幕不回显），非交互环境又没给密码直接报错退出。
> 脚本重启逻辑是 **systemd 感知**的：目标服务器已有 systemd 单元就 `systemctl restart`，否则回退到 `nohup` 启动，两种部署方式都能兼容。

---

## 日常维护

### 查看运行状态

```bash
# 检查进程是否在运行
ps aux | grep app.py

# 查看日志
tail -f /root/vps-server/server.log

# 健康检查
curl http://localhost:6789/status
```

### 更新代码

推荐用一键部署脚本（见上方「一键部署脚本」）：

```bash
cd /Users/brad/WorkBuddy/Claw/vps-server
VPS_PASS='你的VPS密码' bash deploy.sh          # 更新默认服务器
VPS_HOST=1.2.3.4 VPS_PASS='...' bash deploy.sh --init   # 新服务器首次部署
```

脚本会自动上传改动的文件并重启服务（systemd 感知），无需手动 scp + ssh。

### 重启服务

```bash
# 如果用了 systemd
systemctl restart vps-server

# 如果用了 nohup
ps aux | grep app.py | grep -v grep | awk '{print $2}' | xargs kill
nohup python3 app.py > server.log 2>&1 &
```

### 修改管理员密码

```bash
export VPS_ADMIN_PWD='新密码'
# 重启服务使生效
```

---

## 数据备份与恢复

所有工具的业务数据（加班统计、薪资等）都集中在 VPS 的单个文件 `/root/vps-server/data.json`。**这个文件没了，所有用户数据就都没了**，务必备份。采用**双层备份**：

### ① VPS 本地自动备份（防误删 / 改乱）

部署时已安装 `/root/vps-server/backup_data.sh`，由 **root cron 每天 03:17** 自动把 `data.json` 压缩存到 `/root/vps-server/backups/data-<时间戳>.json.gz`（保留 30 份，日志 `backups/backup.log`）。与原数据同机，**防不了 VPS 整机故障**。

```bash
# 手动立即在 VPS 上备份一次
ssh root@145.79.143.97 "/root/vps-server/backup_data.sh"
```

### ② Mac 异地副本（防 VPS 整机故障 · 手动）

VPS 挂了本地备份也跟着没，所以定期把数据拉一份到 Mac。项目自带 `scripts/backup.py`（需 paramiko）：

```bash
# 拉取最新 data.json 到本地（默认动作，可省略 pull）
python3 scripts/backup.py            # = python3 scripts/backup.py pull
python3 scripts/backup.py list       # 列出本地已有副本
python3 scripts/backup.py status     # 对比 VPS 与本地最新副本的修改时间
```

VPS 密码从 `~/.config/vps-backup/pass`（chmod 600）或环境变量 `VPS_PASS` 读取，不用每次输入。本地副本存于 `~/WorkBuddy/vps-backups/vps-server/`（gzip，自动保留 30 份）。

> 嫌命令长可加个别名到 `~/.zshrc`：`alias vpsbk='python3 /Users/brad/WorkBuddy/Claw/vps-server/scripts/backup.py'`，之后敲 `vpsbk` 即备份。

### 恢复

- **误删 / 改乱（VPS 还在）**：

  ```bash
  gzip -dc /root/vps-server/backups/data-<时间戳>.json.gz > /root/vps-server/data.json
  systemctl restart vps-server
  ```

- **VPS 重装 / 整机故障（用 Mac 副本恢复）**：

  ```bash
  python3 scripts/backup.py restore            # 恢复最新一份
  # 或恢复指定时间戳：python3 scripts/backup.py restore 20260919-083857
  ```

---

## 添加新工具

每个工具就是一个 HTML 文件 + 一个子目录：

```bash
# 1. 创建子目录
mkdir -p /root/vps-server/新工具名

# 2. 创建 index.html
vim /root/vps-server/新工具名/index.html

# 3. 在 app.py 添加路由（照着下面的格式加）
```

在 `app.py` 末尾加一行：

```python
@app.route('/新工具名/')
def 新工具名():
    return send_from_directory('新工具名', 'index.html')
```

然后重启服务即可。

---

## 项目结构

```
vps-server/
├── app.py                 # Flask 服务端（路由 + API）
├── index.html             # 导航首页（所有工具的入口）
├── requirements.txt       # Python 依赖
├── README.md              # 本文件
├── .gitignore
├── data.json              # 运行期业务数据（加班/薪资，已被 gitignore）
├── deploy.sh              # 一键部署入口（读密码后调用 engine）
│
├── scripts/
│   ├── deploy_engine.py   # VPS 部署引擎（SSH 上传 + systemd 重启）
│   └── backup.py          # Mac 侧一键备份工具（拉取/列出/恢复 data.json 异地副本）
│
├── text-diff/             # 文本/文件夹对比
├── json-to-csv/           # JSON 转 CSV
├── markdown/              # Markdown 编辑器
├── overtime/              # 加班统计
├── salary/                # 薪资计算
├── qr-code/               # 二维码生成
└── batch-rename/          # 批量重命名（含 workspace/ 运行目录）
```

---

## 常见问题

**Q: 访问显示 502/连接超时？**
A: 检查防火墙是否放行了 6789 端口，检查 Flask 是否正常启动。

**Q: 加班统计密码是什么？**
A: 启动时设置的 `VPS_ADMIN_PWD` 环境变量的值。

**Q: 加了新工具但访问 404？**
A: 记得在 `app.py` 里加对应的路由，然后重启服务。

**Q: 端口 6789 能不能改？**
A: 可以，启动前设置环境变量 `PORT=8888 python3 app.py` 即可。
