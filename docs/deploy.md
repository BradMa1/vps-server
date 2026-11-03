# 部署指南

**日常只需要一条命令**：在项目根目录执行 `./vps.sh deploy`。

链路是 `vps.sh`（统一入口）→ `scripts/deploy.sh`（部署入口）→ `scripts/deploy_engine.py`（实现）。
公共层 `scripts/common.sh` 负责读密码、挑一个带 `paramiko` 的 Python 解释器。

> 密码**不写死**在脚本里。读取顺序：环境变量 `VPS_PASS` > 项目内 `backups/.vps_pass` > 旧全局路径 > 交互输入。

---

## 一、日常更新（最常用）

改完代码后，在项目根目录执行：

```bash
./vps.sh deploy
```

它会按顺序做三件事：

1. **先备份**：把 VPS 的 `data.json` 拉到本机 `backups/data.json.gz`（部署出问题也有退路）
2. **上传**：`app.py`、`index.html`、`requirements.txt`、`tools/__init__.py` 以及所有工具页面
3. **重启 + 验证**：重启 systemd 服务，逐个 `curl` 验证路由是否 200（服务启动慢会自动重试几次）

不想每次都备份就加 `--no-backup`：`./vps.sh deploy --no-backup`。

跳过统一入口、直接调底层脚本也可以（**不会自动备份**）：

```bash
bash scripts/deploy.sh
```

## 二、新服务器首次部署（换机器 / 重装后）

```bash
./vps.sh deploy --init
# 等价于：bash scripts/deploy.sh --init
```

`--init` 在普通部署之外多做两件事：

1. 按 `requirements.txt` 安装依赖（先试普通 `pip install`，遇到 PEP 668 限制自动改用 `--break-system-packages`）
2. 写入 systemd 单元 `/etc/systemd/system/vps-server.service` 并 `enable`（开机自启）

随后同样会验证所有路由。

### 换机器时指定目标

```bash
VPS_HOST=1.2.3.4 ./vps.sh deploy --init
```

| 环境变量 | 含义 | 默认值 |
|---------|------|-------|
| `VPS_HOST` | 目标服务器 IP | `145.79.143.97` |
| `VPS_USER` | 登录用户 | `root` |
| `VPS_PASS` | root 密码（也可交互输入或放 `backups/.vps_pass`） | 无 |
| `VPS_ADMIN_PWD` | 站点管理员密码（**与 VPS 登录密码无关**） | `admin` |

> 🔒 `VPS_ADMIN_PWD` 目前默认就是 `admin`，建议改掉。
> 改法：`VPS_ADMIN_PWD='新密码' ./vps.sh deploy --init` 重新写一次 systemd 单元即可。

## 三、清理线上旧目录（一次性）

工具页面早期直接放在 `/root/vps-server/<工具名>/`，现在统一挪到了 `/root/vps-server/tools/<工具名>/`。
已迁移过的服务器可以用这个开关清掉残留：

```bash
./vps.sh deploy --clean-legacy
```

**只删除那 7 个已知的工具目录**，`data.json`、`data.json.bak`、`backup_data.sh`、`backup.log` 这些数据与运维文件一律不动，可以放心执行。

---

## 四、systemd 服务

首次部署会自动生成，内容如下（供排错时参考）：

```ini
[Unit]
Description=Brad工具箱 - VPS Server
After=network.target

[Service]
Type=simple
WorkingDirectory=/root/vps-server
Environment=VPS_ADMIN_PWD=your_password
ExecStart=/usr/bin/python3 /root/vps-server/app.py
Restart=always
RestartSec=5s

[Install]
WantedBy=multi-user.target
```

常用命令：

```bash
systemctl status vps-server      # 看状态
systemctl restart vps-server     # 重启
journalctl -u vps-server -f      # 看实时日志
curl http://localhost:6789/status   # 健康检查（返回 JSON，含运行时长、数据文件是否正常）
```

端口默认是 **6789**，可用环境变量 `PORT` 改。

---

## 五、关于 HTTPS 域名

`bradtool.55513405.xyz` 由 Cloudflare 侧转发到本机的 6789 端口。**这台机器上并没有 nginx/caddy/cloudflared**，
对外只开放 22 和 6789。

所以：域名一旦打不开，先去查 Cloudflare 的 DNS / 源站配置，而不是在本机找"Web 服务器挂了"。
本机 `curl http://localhost:6789/status` 返回 200 就说明应用本身没问题。

---

## 六、踩过的环境坑（Ubuntu 26.04 重装后）

这台 VPS 重装后是全新 Ubuntu 26.04，过程中有三个坑，记录下来省得下次重踩：

| 现象 | 原因 | 解决办法 |
|------|------|---------|
| `python3 -m pip` 报 No module named pip，且 `apt install python3-pip` 找不到包 | 该镜像 **apt 源是空的**（`/etc/apt/sources.list.d` 无内容），`apt-get update` 照样成功但装不了任何包 | 绕开 apt：下载 `https://bootstrap.pypa.io/get-pip.py` 后加 `--break-system-packages` 执行 |
| pip 安装报 `externally-managed-environment` | Python 3.14 遵循 PEP 668，禁止往系统环境直接装包 | 加 `--break-system-packages`（deploy 脚本已内置自动降级重试） |
| 备份任务配不了 cron（`crontab: command not found`） | 镜像里**没装 cron** | 改用 systemd timer 做定时，见备份文档 |

---

## 七、新增工具后如何上线

编辑 `tools/__init__.py` 加一条记录 → 建好 `tools/<目录>/index.html` → `./vps.sh deploy`。
不需要改 `app.py`，也不需要改部署脚本。详见 [dev.md](dev.md)。

---

## 八、部署脚本曾经踩过的坑

| 现象 | 原因 | 修复 |
|------|------|------|
| 传 `--init` 时只部署了 1 个工具 | 引擎的 `target` 默认是 `json2csv`，不带 `--all` 就只发一个 | `deploy.sh` 固定补 `--all`，且参数全量透传（以前只认 `--init`，其它参数被丢掉） |
| 上传到一半脚本崩掉，报 `PipeTimeout` | `verify()` 的 curl 超时直接抛异常；systemd restart 是异步的，服务没起来就 000 | 验证改为失败重试 4 次（每次隔 2s），实在不通只报警告不中断；restart 命令也加了超时保护 |
| `tools/__init__.py` 传错位置，服务反复重启失败 | 上传用 `basename` 拼远端路径，把 `tools/` 前缀抹掉了 | `ROOT_FILES` 改成 `(本地相对路径, 远端子目录)` 二元组 |

> 还有一个容易忽略的：本机 `python3` **没有 paramiko**，直接 `python3 scripts/deploy_engine.py` 会报缺库。
> 所以一律走 `./vps.sh` 或 `scripts/*.sh`，它们会自动挑对解释器。
