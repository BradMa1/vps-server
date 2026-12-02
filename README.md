# vps-server — Brad 工具箱

部署在自己 VPS 上的在线小工具集。Flask 做后端路由和数据存储，工具页面本身是纯前端 HTML。

🔗 **线上地址**：https://bradtool.55513405.xyz/
🖥️ **VPS**：`64.188.27.28`，应用监听 `6789` 端口（域名走 Cloudflare 转发，访问不用带端口）

---

## 目录

- [5 分钟上手](#5-分钟上手)
- [命令速查](#命令速查)
- [三大核心操作](#三大核心操作)
- [数据存在哪、怎么备份](#数据存在哪怎么备份)
- [工具有哪些](#工具有哪些)
- [目录结构](#目录结构)
- [怎么加一个新工具](#怎么加一个新工具)
- [本地调试](#本地调试)
- [出问题怎么办](#出问题怎么办)
- [环境变量](#环境变量)

---

## 5 分钟上手

### 第 0 步：进项目目录

```bash
cd /Users/brad/WorkBuddy/Claw/vps-server
```

### 第 1 步：确认密码文件在

脚本要登录 VPS，密码放在 `backups/.vps_pass`（一行，只有你自己能读）：

```bash
ls -l backups/.vps_pass
```

- 有输出（`-rw-------`）→ 继续下一步
- 报 `No such file` → 建一个：

```bash
printf '%s' '你的VPS密码' > backups/.vps_pass
chmod 600 backups/.vps_pass
```

> 这个文件不会进 git（`backups/` 整个目录被忽略）。

### 第 2 步：看状态（只读）

```bash
./vps.sh status
```

### 第 3 步：备份一次数据（安全，只往本地拉）

```bash
./vps.sh backup
```

看到「已备份 3 个数据项（data.json、en_users.json、en_progress）→ vps-data.tar.gz」就成了。

### 第 4 步：部署（把本地代码推到 VPS）

```bash
./vps.sh deploy
```

最后一排全是 `✅ … HTTP 200` 就成功了。到这一步你已经会用 90%。

### 可选：装别名，以后不用 cd

```bash
echo "alias vps='/Users/brad/WorkBuddy/Claw/vps-server/vps.sh'" >> ~/.zshrc
source ~/.zshrc
```

之后任何目录都能 `vps deploy` / `vps backup`。

---

## 命令速查

全部在**项目根目录**执行（装了别名后用 `vps` 代替 `./vps.sh`）：

| 我想做什么 | 命令 | 连 VPS | 风险 |
|-----------|------|:------:|------|
| 把本地代码更新到线上 | `./vps.sh deploy` | 会 | 低（先自动备份） |
| **部署到一台全新服务器** | `./deploy-new-server.sh` | 会 | 低 |
| 把线上数据备份到本机 | `./vps.sh backup` | 会 | 无（只读） |
| 看线上/本地谁更新 | `./vps.sh status` | 会 | 无 |
| 看本地备份文件 | `./vps.sh list` | 不会 | 无 |
| 把本地备份推回线上 | `./vps.sh restore` | 会 | ⚠️ 覆盖线上，需输 `yes` |
| 部署但不备份 | `./vps.sh deploy --no-backup` | 会 | 低 |
| 看帮助 | `./vps.sh help` | 不会 | 无 |
| 打开菜单 | `./vps.sh` 或双击 `vps.command` | — | — |

macOS 双击 `vps.command` 会弹出交互菜单，按数字即可，不用记命令。

---

## 三大核心操作

### ① 一键部署到新服务器

刚买/重装了一台 VPS，一条命令装好整个工具箱：

```bash
./deploy-new-server.sh
```

它会**交互式**问你三样：服务器 IP、root 密码、站点管理员密码（回车用默认 `admin`），
然后自动完成：装依赖 → 上传代码 → 写 systemd 开机自启 → 启动并验证。

不想交互，也可以直接给环境变量：

```bash
VPS_HOST=1.2.3.4 VPS_PASS='密码' VPS_ADMIN_PWD='站点密码' ./deploy-new-server.sh
```

> 日常更新代码（服务器已经部署过）用 `./vps.sh deploy`，不用再跑这个。

### ② 日常部署（更新代码）

```bash
./vps.sh deploy
```

按顺序做：先备份数据 → 上传代码 → 重启服务 → 逐个验证路由返回 200。

### ③ 备份 / 恢复数据

```bash
./vps.sh backup      # 把线上全部数据拉到本地
./vps.sh restore     # 把本地备份推回线上（要输 yes 确认）
```

详见下一节。

---

## 数据存在哪、怎么备份

**业务数据分散在 VPS 的三个位置，备份时会一起打包：**

| 数据 | VPS 路径 | 内容 |
|------|---------|------|
| 加班统计等 | `/root/vps-server/data.json` | 加班、薪资等共享数据 |
| 英语笔记进度 | `/root/vps-server/en_progress/*.json` | 每个账号一个学习进度文件 |
| 英语账号 | `/root/vps-server/en_users.json` | 账号名 → 密码哈希 |

`./vps.sh backup` 会把这三样**打包成一个** `backups/vps-data.tar.gz` 拉到本地（覆盖写，不堆历史）。

**两层备份策略：**

| 层 | 位置 | 防什么 | 时机 |
|----|------|-------|------|
| ① VPS 本机快照 | `/root/vps-server/data.json.bak` | 误删、改乱 | 每天 03:17 UTC 自动（systemd timer） |
| ② 本地异地副本 | `backups/vps-data.tar.gz` | **VPS 整机故障 / 重装** | 手动 `./vps.sh backup` |

> ① 和原数据同机，挡不住整机挂掉；只有 ② 能救命。建议**每周一次**，重装 VPS 前务必拉一次。

**想留一个「这一刻」的版本不被覆盖**，手动复制进 `snapshots/`：

```bash
cp backups/vps-data.tar.gz "backups/snapshots/data-before-$(date +%F).tar.gz"
```

`snapshots/` 里的文件永远不会被自动覆盖，适合放「重装前」「大改前」这种关键节点。

**恢复（VPS 重装/数据丢了）：**

```bash
./vps.sh restore     # 输入 yes 确认，脚本会把 tar 包解回原位并重启服务
```

---

## 工具有哪些

| 图标 | 工具 | 访问路径 | 源码目录 | 说明 |
|------|------|---------|---------|------|
| 📄 | 文本对比 | `/diff/` | `tools/text-diff` | 代码/配置/文件夹对比 |
| 📊 | 加班统计 | `/overtime/` | `tools/overtime` | 月历视图，多人填写，需管理员密码 |
| 💰 | 薪资计算 | `/salary/` | `tools/salary` | 底薪+绩效+加班费+汇率 |
| 📱 | 二维码 | `/qrcode/` | `tools/qr-code` | 文本/链接生成二维码 |
| 🔄 | JSON 转 CSV | `/json2csv/` | `tools/json-to-csv` | 多 JSON 合并、嵌套展开 |
| 📝 | Markdown 编辑器 | `/markdown/` | `tools/markdown` | 实时预览、导出 HTML/MD |
| 🗂️ | 批量重命名 | `/rename/` | `tools/batch-rename` | 时间戳/查找替换/序列/正则 |
| 📖 | 英语笔记 | `/english/` | `tools/english-notes` | 语法+词汇+错题+单词本 |

> 这张表只是给人看的。**真正的清单只有 `tools/__init__.py` 一处**，路由、部署、`/status` 都由它生成。

---

## 目录结构

```
vps-server/
├── vps.sh                  # ★ 日常运维入口（deploy/backup/restore/status/list/menu）
├── deploy-new-server.sh    # ★ 一键部署到全新服务器
├── vps.command             # macOS 双击打开交互菜单
├── app.py                  # Flask 服务端：首页/工具路由 + 业务 API
├── index.html              # 导航首页
├── tools/                  # 前端工具（一个子目录 = 一个工具）
│   ├── __init__.py         # ★ 工具清单唯一数据源（路由 + 部署都读它）
│   └── <各工具目录>/
├── scripts/                # 运维脚本：.sh 是入口，_engine.py 是实现
│   ├── common.sh           # 公共层：找带 paramiko 的 python + 读密码
│   ├── deploy.sh           # 部署入口（透传参数，补 --all）
│   ├── deploy_engine.py    # 部署实现：上传 + systemd + 验证
│   ├── backup.sh           # 备份入口
│   └── backup_engine.py    # 备份实现：打包拉取/查看/恢复
├── backups/                # 本地备份（gitignore，不进版本库）
│   ├── .vps_pass           # VPS 密码（600）
│   ├── vps-data.tar.gz     # 完整数据副本，每次覆盖写
│   └── snapshots/          # 一次性留档，不被覆盖
├── requirements.txt
└── data.json               # 本地运行期业务数据（gitignore）
```

---

## 怎么加一个新工具

工具清单是**单一数据源** `tools/__init__.py`，加工具只需两步：

1. 在 `tools/` 下建目录，放 `index.html`：`tools/your-tool/index.html`
2. 在 `tools/__init__.py` 的 `TOOLS` 列表加一条记录：

```python
{
    'key': 'yourtool',      # 唯一标识，也是 /status 返回的名字
    'dir': 'your-tool',     # tools/ 下的子目录名
    'url': '/yourtool/',    # 线上路径（结尾斜杠）
    'name': '某某工具',
    'icon': '🔧',
    'desc': '一句话说明',
},
```

然后 `./vps.sh deploy` 上线即可。不用改 `app.py`，不用改部署脚本。

> `url` 一旦定下来别改（是用户书签里的地址）；想换目录名改 `dir`，`url` 保持不变。

---

## 本地调试

Flask 只在特定环境有（系统 `python3` 没有）。项目内建虚拟环境：

```bash
cd vps-server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

访问 http://localhost:6789/ 。必须在**项目根目录**启动（`app.py` 会 `import tools`）。

---

## 出问题怎么办

| 现象 | 原因 | 怎么办 |
|------|------|--------|
| `zsh: permission denied: ./vps.sh` | 丢了可执行权限 | `chmod +x vps.sh vps.command deploy-new-server.sh scripts/*.sh` |
| `错误: 找不到 VPS 密码` | 密码文件没建/位置不对 | 写 `backups/.vps_pass`，`chmod 600` |
| `ERROR: 连不上 VPS` | 关机/重装/IP变了/密码错 | 依次查这几项 |
| `错误: 找不到带 paramiko 的 python3` | 用错解释器 | **别直接 `python3 xxx.py`**，走 `./vps.sh` |
| 部署后 `⚠️ /xxx/ → HTTP 500` | 新代码有错 | `ssh root@IP "journalctl -u vps-server -n 50"` |
| 部署后某工具 404 | 没在 `__init__.py` 登记 | 检查清单条目 |
| 域名打不开但 `curl localhost:6789/status` 正常 | 不是应用问题 | 查 Cloudflare DNS/源站（本机无 nginx） |
| 恢复后不生效 | 浏览器缓存 | `⌘⇧R` 强刷 |

**查日志完整命令：**

```bash
ssh root@64.188.27.28 "systemctl status vps-server --no-pager | head -20"
ssh root@64.188.27.28 "journalctl -u vps-server -n 50 --no-pager"
ssh root@64.188.27.28 "curl -s localhost:6789/status"
```

**改站点管理员密码**（加班表那个，跟 VPS 登录密码无关）：

```bash
VPS_ADMIN_PWD='新密码' ./vps.sh deploy --init
```

---

## 环境变量

| 变量 | 含义 | 默认值 |
|------|------|-------|
| `VPS_HOST` | 目标服务器 IP | `64.188.27.28` |
| `VPS_USER` | 登录用户 | `root` |
| `VPS_PASS` | root 密码（也可放 `backups/.vps_pass`） | 无 |
| `VPS_ADMIN_PWD` | 站点管理员密码（与 VPS 登录密码无关） | `admin` |
| `PORT` | 应用端口 | `6789` |

---

## 一句话记住

**平时只用一个命令 `./vps.sh`。**
改完想上线 → `deploy`；存数据 → `backup`；VPS 挂了要抢救 → `restore`；新服务器 → `./deploy-new-server.sh`。
