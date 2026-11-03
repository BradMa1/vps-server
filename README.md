# vps-server — Brad工具箱

部署在自己 VPS 上的在线小工具集：Flask 做后端路由和数据存储，工具页面本身是纯前端 HTML。

🔗 **线上地址**：https://bradtool.55513405.xyz/
🖥️ **VPS**：`145.79.143.97`，应用监听 `6789` 端口（域名走 Cloudflare 转发，所以访问时不用带端口）

> **这份 README 是操作手册。** 想快速找到某条命令，直接看下面的「命令速查」；
> 第一次用建议按「5 分钟上手」一节顺一遍。

---

## 目录

- [5 分钟上手（第一次用先看这个）](#5-分钟上手第一次用先看这个)
- [命令速查](#命令速查)
- [三个最常用操作，详细讲](#三个最常用操作详细讲)
- [三种真实场景怎么做](#三种真实场景怎么做)
- [数据存在哪、为什么重要](#数据存在哪为什么重要)
- [工具有哪些](#工具有哪些)
- [目录结构](#目录结构)
- [出问题怎么办](#出问题怎么办)
- [底层脚本（高级用法）](#底层脚本高级用法)
- [更多文档](#更多文档)

---

## 5 分钟上手（第一次用先看这个）

### 第 0 步：打开终端，进到项目目录

macOS 上按 `⌘ + 空格`，输入 `终端`（或 `Terminal`）回车，然后粘贴这一行回车：

```bash
cd /Users/brad/WorkBuddy/Claw/vps-server
```

> 以后每次新开终端，都要先 `cd` 到这个目录（或者按下面「装个别名」的办法省掉这步）。

### 第 1 步：确认密码文件在

脚本要登录 VPS，密码放在**项目内** `backups/.vps_pass`（一行，只有你自己能读）：

```bash
ls -l backups/.vps_pass
```

- 有输出（看到 `-rw-------`）→ 很好，继续下一步
- 报 `No such file or directory` → 手动建一个（把 `你的VPS密码` 换成真的密码）：

```bash
printf '%s' '你的VPS密码' > backups/.vps_pass
chmod 600 backups/.vps_pass
```

> 这个文件**不会进 git**（`backups/` 整个目录都被忽略了），密码不会被推到网上。

### 第 2 步：先看看现在什么状态（只读，不改任何东西）

```bash
./vps.sh status
```

会看到类似：

```
VPS 端 data.json 修改时间: 2026-11-02 13:16:23
本地副本更新于: 2026-11-03 07:53:58
```

意思是：VPS 上数据最后被改的时间，和你本地备份的时间。**本地时间比线上旧，就该备份了**。

### 第 3 步：备份一次数据（安全，只往本地拉）

```bash
./vps.sh backup
```

看到 `已拉取 data.json (5069 bytes) -> data.json.gz（已覆盖旧副本）` 就成了。

### 第 4 步：试一次部署（把本地代码推到 VPS）

```bash
./vps.sh deploy
```

它会先把数据备份一遍，再传代码、重启服务、逐个检查网页是否正常。
最后一排全是 `✅ … HTTP 200` 就说明成功了。

**到这一步你已经会用 90% 了。** 剩下的都是细节。

### 可选：装个别名，以后不用 cd

在终端里执行一次（会写进你的 zsh 配置，永久生效）：

```bash
echo "alias vps='/Users/brad/WorkBuddy/Claw/vps-server/vps.sh'" >> ~/.zshrc
source ~/.zshrc
```

之后在任何目录都能直接 `vps deploy` / `vps backup`。

> 脚本内部会自动切到项目根目录，所以从哪儿运行都不影响。

---

## 命令速查

全部在**项目根目录**执行（或装了别名后用 `vps` 代替 `./vps.sh`）：

| 我想做什么 | 命令 | 会连 VPS 吗 | 有风险吗 |
|-----------|------|:----------:|---------|
| 把本地代码更新到线上 | `./vps.sh deploy` | 会 | 低（会先自动备份） |
| 把线上数据备份到本机 | `./vps.sh backup` | 会 | 无（只读线上） |
| 看线上/本地谁更新 | `./vps.sh status` | 会 | 无 |
| 看本地有哪些备份文件 | `./vps.sh list` | 不会 | 无 |
| 把本地备份推回线上 | `./vps.sh restore` | 会 | ⚠️ **覆盖线上数据**，要输 `yes` 确认 |
| 新服务器首次部署 | `./vps.sh deploy --init` | 会 | 低 |
| 部署但不备份 | `./vps.sh deploy --no-backup` | 会 | 低 |
| 清理线上旧目录 | `./vps.sh deploy --clean-legacy` | 会 | 低（不碰数据文件） |
| 看帮助 | `./vps.sh help` | 不会 | 无 |
| 打开菜单 | `./vps.sh` 或双击 `vps.command` | — | — |

**最省事的用法**：macOS 上双击项目里的 `vps.command`，会打开终端弹出菜单：

```
==========================================
   Brad工具箱 · 一键运维
==========================================
  1) 部署到 VPS        （先备份数据，再传代码+重启）
  2) 备份 VPS 数据     （拉到本机 backups/）
  3) 恢复数据到 VPS    （覆盖线上，慎用）
  4) 查看状态          （VPS / 本地副本时间）
  5) 查看本地备份文件
  0) 退出
```

按数字回车就行，不用记命令。选 `0` 退出窗口。

---

## 三个最常用操作，详细讲

### ① `./vps.sh deploy` — 一键部署

**什么时候用**：改了任何一个工具页面、`app.py`、或 `tools/__init__.py` 之后，想把改动放到线上。

**它会按顺序做**：

1. **先把 VPS 数据备份到本机** —— 万一新代码有问题，数据至少有退路
2. 上传 11 个文件：`app.py`、`index.html`、`requirements.txt`、`tools/__init__.py` + 7 个工具页面
3. 重启 systemd 服务
4. 逐个 `curl` 检查 8 个路由是否返回 200（服务启动慢会自动重试 4 次）

**实际输出长这样**：

```
→ 第 1 步 / 共 2 步：先把 VPS 数据备份到本机（防止部署出问题）
[2026-11-03 07:54:25] 已拉取 data.json (5069 bytes) -> data.json.gz（已覆盖旧副本）
→ 第 2 步 / 共 2 步：上传代码 + 重启 + 验证

[1/3] Connecting to root@145.79.143.97...
[2/3] Uploading 11 file(s)...
  ✓ app.py
  ✓ index.html
  ...
[3/3] Restart & verify...
  Restarting Flask... SYSTEMD
  ✅  /diff/ → HTTP 200
  ✅  /overtime/ → HTTP 200
  ...
  ✅ 全部完成！https://bradtool.55513405.xyz/
```

**几个要点**：

- **不会动 `data.json`**（业务数据）——部署只传代码，加班记录安全
- 最后如果出现 `⚠️` 而不是 `✅`，说明某个页面没起来，看 [出问题怎么办](#出问题怎么办)
- 想跳过第 1 步的备份：`./vps.sh deploy --no-backup`
- 第一次在新服务器上部署：`./vps.sh deploy --init`（多装依赖 + 配开机自启）

### ② `./vps.sh backup` — 手动备份数据

**什么时候用**：

- 隔一段时间拉一次（建议**每周一次**，或者每次录完一批加班数据后）
- **重装 VPS 之前一定要拉**（最重要）
- 部署之前想手动确认一下也行（`deploy` 本身也会自动拉一次）

**它做什么**：把 VPS 上的 `/root/vps-server/data.json` 拉下来，压缩存在 `backups/data.json.gz`。

**实际输出**：

```
[2026-11-03 07:53:58] 已拉取 data.json (5069 bytes) -> data.json.gz（已覆盖旧副本）
```

**注意：每次都是「覆盖写同一个文件」**，不会越积越多、不占空间。所以：

- 想留一个「这一刻」的版本不被覆盖，手动复制一份进 `snapshots/`：

```bash
cp backups/data.json.gz "backups/snapshots/data-$(date +%F).json.gz"
```

`snapshots/` 里的文件永远不会被自动覆盖，适合放「重装前」「大改前」这种关键节点。

### ③ `./vps.sh restore` — 把本地备份恢复回 VPS

**什么时候用**：只有一种情况——**线上数据坏了、丢了，或者 VPS 重装了要抢救**。

⚠️ **这一步会覆盖线上数据**，所以脚本会先让你确认：

```bash
./vps.sh restore
```

```
⚠️  这一步会用本地副本【覆盖】VPS 上的 data.json，线上较新的数据会丢失。
   确认继续请输入 yes：
```

**只有输入完整的 `yes` 才会继续**，输别的或者直接回车都是取消（安全）。

> 脚本里自动调用可加 `--yes` 跳过确认：`./vps.sh restore --yes`

恢复完会打印远端文件大小并重启服务，确认没报错就成了。

---

## 三种真实场景怎么做

### 场景 A：我改了某个工具页面，想上线

```bash
cd /Users/brad/WorkBuddy/Claw/vps-server
./vps.sh deploy
```

看最后一排 `✅ … HTTP 200`，然后浏览器打开 https://bradtool.55513405.xyz/ 按 `⌘ + Shift + R` 强制刷新确认。

> 页面有缓存，不强制刷新可能看到旧的。服务端已设置 no-cache，一般正常刷新就行。

### 场景 B：想立刻把线上数据存一份到本机

```bash
cd /Users/brad/WorkBuddy/Claw/vps-server
./vps.sh backup
./vps.sh list          # 确认大小和时间对不对
```

想留个不会丢的时间点快照，再加一句：

```bash
cp backups/data.json.gz "backups/snapshots/data-$(date +%F).json.gz"
```

### 场景 C：VPS 重装了 / 换机器了，要把数据和网站搬过去

**这是最容易出事的一步，按顺序来，别跳步。**

**1）先确认手上有没有数据**（新机器盘是空的，本地这份就是唯一来源）：

```bash
./vps.sh list
```

一个都没有的话，先别急着重装，想办法从旧机器把 `data.json` 弄出来。

**2）部署代码到新机器**（首次部署用 `--init`，会装依赖 + 配开机自启）：

```bash
VPS_HOST=新机器的IP ./vps.sh deploy --init
```

密码不同的话，**先把密码文件改成新的**（换行会带进密码里，用 `printf` 更保险）：

```bash
printf '%s' '新密码' > backups/.vps_pass && chmod 600 backups/.vps_pass
```

**3）再把数据恢复上去**：

```bash
./vps.sh restore
```

输入 `yes` 确认。

**4）验证三件事**：

```bash
./vps.sh status                                          # 时间应该接近当前
curl -s https://bradtool.55513405.xyz/status             # 返回 JSON，ok: true
ssh root@145.79.143.97 "systemctl is-active vps-server"  # 应输出 active
```

再打开加班表看一眼数据对不对（天数、各人工时）。

> ⚠️ **顺序铁律**：如果新机器上**已经有**比本地更新的数据，`restore` 会把它覆盖掉。
> 恢复前先 `./vps.sh status` 看时间，或者先 `./vps.sh backup` 把线上那份也存下来再决定。

---

## 数据存在哪、为什么重要

**所有工具的业务数据（加班记录、薪资等）都在 VPS 的这一个文件里**：

```
/root/vps-server/data.json
```

它没了，记录就都没了。所以有两层备份：

| 层 | 位置 | 防什么 | 时机 |
|----|------|-------|------|
| ① 线上本机快照 | VPS 上 `/root/vps-server/data.json.bak` | 误删、改乱、手滑存错 | 每天 03:17 UTC（北京 11:17）自动 |
| ② 本地异地副本 | 本项目 `backups/data.json.gz` | **VPS 整机故障 / 重装 / 服务商跑路** | 手动 `./vps.sh backup` |

> ① 和原数据在**同一台机器**上，挡不住 VPS 挂掉。只有 ② 能救命 —— 所以别偷懒。

---

## 工具有哪些

| 图标 | 工具 | 访问路径 | 源码目录 | 说明 |
|------|------|---------|---------|------|
| 🏠 | 导航首页 | `/` | `index.html` | 所有工具的入口 |
| 📄 | 文本对比 | `/diff/` | `tools/text-diff` | 代码/配置/文件夹对比，支持粘贴/上传/URL |
| 📊 | 加班统计 | `/overtime/` | `tools/overtime` | 月历视图，多人填写，改数据需管理员密码 |
| 💰 | 薪资计算 | `/salary/` | `tools/salary` | 底薪+绩效+加班费+汇率换算 |
| 📱 | 二维码 | `/qrcode/` | `tools/qr-code` | 文本/链接生成二维码，可下载 PNG |
| 🔄 | JSON 转 CSV | `/json2csv/` | `tools/json-to-csv` | 多 JSON 合并、嵌套展开、预览下载 |
| 📝 | Markdown 编辑器 | `/markdown/` | `tools/markdown` | 实时预览、同步滚动、导出 HTML/MD |
| 🗂️ | 批量重命名 | `/rename/` | `tools/batch-rename` | 时间戳/查找替换/序列/正则 四种模式 |

**加班统计表要密码**：改数据前要输管理员密码（当前是默认的 `admin`，建议改掉 —— 见 [出问题怎么办](#出问题怎么办) 最后一条）。
只查看不用密码。

> ⚠️ 上面这张表只是给人看的。**真正的清单只有 `tools/__init__.py` 一处**，
> 服务端路由、部署上传、`/status` 返回值全部由它生成。加工具改那一个文件就够，不用到处同步。

---

## 目录结构

```
vps-server/
├── vps.sh                # ★ 一键运维入口（deploy/backup/restore/status/list/menu）
├── vps.command           # ★ macOS 双击运行，打开交互菜单
├── app.py                # Flask 服务端：首页/工具路由 + 业务 API
├── index.html            # 导航首页
├── tools/                # 前端工具（一个子目录 = 一个工具）
│   ├── __init__.py       # ★ 工具清单唯一数据源（路由 + 部署都读它）
│   ├── text-diff/
│   ├── overtime/
│   ├── salary/
│   ├── qr-code/
│   ├── json-to-csv/
│   ├── markdown/
│   └── batch-rename/
├── scripts/              # 运维脚本：.sh 是入口，_engine.py 是实现
│   ├── common.sh         # 公共层：找带 paramiko 的 python + 读密码（两个入口复用）
│   ├── deploy.sh         # 部署入口（参数全透传，自动补 --all）
│   ├── deploy_engine.py  # 部署实现：上传 + systemd + 带重试的验证
│   ├── backup.sh         # 备份入口
│   └── backup_engine.py  # 备份实现：拉取/查看/恢复
├── backups/              # 本地备份（gitignore，不进版本库）
│   ├── .vps_pass         # VPS 密码（权限 600）
│   ├── data.json.gz      # 最新副本，每次覆盖写
│   └── snapshots/        # 一次性留档，不会被覆盖
├── docs/                 # 详细文档
│   ├── deploy.md         # 部署流程 + 环境踩坑
│   ├── backup.md         # 备份与恢复
│   └── dev.md            # 新增工具 / 本地调试
├── requirements.txt
└── data.json             # 运行期业务数据（gitignore，不进版本库）
```

> 线上目录是这份的镜像：`/root/vps-server/` 下同样有 `app.py`、`tools/`、`data.json`。
> 只有 `backups/` 和 `docs/` 不传上去。

**哪些文件不会进 git**（`backups/`、`data.json`、`__pycache__`、`.DS_Store`）：密码和真实业务数据永远不会被推到 GitHub。

---

## 出问题怎么办

先按这张表自己对一下，大部分情况能自助解决：

| 现象 | 原因 | 怎么办 |
|------|------|--------|
| `zsh: permission denied: ./vps.sh` | 文件丢了可执行权限 | `chmod +x vps.sh vps.command scripts/*.sh` |
| `错误: 找不到 VPS 密码` | 密码文件没建/位置不对 | 写 `backups/.vps_pass`，然后 `chmod 600` 它 |
| `ERROR: 连不上 VPS (root@...)` | VPS 关机 / 重装中 / IP 变了 / 密码错了 | 依次查：VPS 是否开机、IP 是否还是 `145.79.143.97`、密码对不对 |
| `错误: 找不到带 paramiko 的 python3` | 用错了解释器 | **别直接 `python3 xxx.py`**，一律走 `./vps.sh` 或 `scripts/*.sh` |
| 部署最后出现 `⚠️  /xxx/ → HTTP 500` | 新代码有语法/运行错误 | 上 VPS 看日志：`ssh root@IP "journalctl -u vps-server -n 50"` |
| 部署后某个工具 404 | `tools/__init__.py` 里没登记，或目录名不匹配 | 检查那个文件里的清单条目 |
| 域名打不开，但 `curl localhost:6789/status` 正常 | **不是应用的问题** | 去查 Cloudflare 的 DNS / 源站配置（本机没有 nginx，回源靠 CF 侧） |
| 服务反复重启、页面 502 | 服务启动就崩，通常是 `import` 失败 | `ssh root@IP "journalctl -u vps-server -n 50"`，看是哪个 import 报错 |
| 恢复数据后还是不生效 | 恢复是最新的，但浏览器缓存 | `⌘ + Shift + R` 强制刷新；或 `./vps.sh status` 确认线上时间已变 |
| 恢复错了，把新数据盖掉了 | `restore` 覆盖了线上 | 看 `backups/snapshots/` 里有没有旧的留档；线上 `data.json.bak` 是昨天的快照 |

**自己查日志的完整命令**（在终端粘贴，把 IP 和密码换掉）：

```bash
ssh root@145.79.143.97 "systemctl status vps-server --no-pager | head -20"
ssh root@145.79.143.97 "journalctl -u vps-server -n 50 --no-pager"
ssh root@145.79.143.97 "curl -s localhost:6789/status"
```

**改管理员密码**（加班表的那个，跟 VPS 登录密码无关）：

```bash
VPS_ADMIN_PWD='你的新密码' ./vps.sh deploy --init
```

---

## 底层脚本（高级用法）

平时不用管，`./vps.sh` 已经把它们包好了。想单独调用或排错时：

| 想做什么 | 命令 |
|---------|------|
| 只部署（不自动备份） | `bash scripts/deploy.sh` |
| 部署 + 首次初始化 | `bash scripts/deploy.sh --init` |
| 单独拉备份 | `bash scripts/backup.sh pull` |
| 查看 / 对比 / 恢复 | `bash scripts/backup.sh list` / `status` / `restore` |
| 备份帮助 | `bash scripts/backup.sh help` |

可配置的环境变量：

| 变量 | 含义 | 默认值 |
|------|------|-------|
| `VPS_HOST` | 目标服务器 IP | `145.79.143.97` |
| `VPS_USER` | 登录用户 | `root` |
| `VPS_PASS` | root 密码（也可放在 `backups/.vps_pass`） | 无 |
| `VPS_ADMIN_PWD` | 站点管理员密码（**与 VPS 登录密码无关**） | `admin` |

> `scripts/common.sh` 是公共层，统一负责「找带 paramiko 的 python」和「读密码」，两个入口共用。
> 你本机的 `python3` **没有 paramiko**，有它的是 macOS 框架版 Python 3.14 —— 所以别绕过 `.sh` 直接跑 `.py`。

---

## 更多文档

- 📦 [部署指南](docs/deploy.md) — 首次上线、日常更新、systemd 配置、Ubuntu 26.04 新镜像的坑
- 💾 [备份与恢复](docs/backup.md) — 两层备份策略、一键拉取/恢复、数据校验方法
- 🛠️ [开发指南](docs/dev.md) — 怎么加一个新工具、本地怎么跑起来

---

## 一句话记住

**平时只用一个命令：`./vps.sh`。**
改完东西想上线 → `./vps.sh deploy`；想存数据 → `./vps.sh backup`；VPS 挂了要抢救 → `./vps.sh restore`。
