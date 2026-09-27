# vps-server — Brad工具箱

部署在自己 VPS 上的在线小工具集：Flask 做后端路由与数据存储，工具页面本身是纯前端 HTML。

🔗 **线上地址**: https://bradtool.55513405.xyz/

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

> ⚠️ 这张表只是给人看的。**真正的清单只有 `tools/__init__.py` 一处**，
> 服务端路由、部署上传、/status 返回值全部由它生成。加工具改那一个文件就够，不用到处同步。

---

## 常用命令

以下都在**项目根目录**下执行。密码优先写在项目内 `backups/.vps_pass`（见备份文档），也可以用 `VPS_PASS='密码'` 前缀临时传。

| 想做什么 | 命令 |
|---------|------|
| 更新线上代码 | `bash scripts/deploy.sh` |
| 新服务器首次部署 | `bash scripts/deploy.sh --init` |
| 部署并清理线上旧目录 | `bash scripts/deploy.sh --clean-legacy` |
| 拉一次数据备份到本地 | `bash scripts/backup.sh` |
| 查看本地备份信息 | `bash scripts/backup.sh list` |
| 对比 VPS 与本地备份时间 | `bash scripts/backup.sh status` |
| 把本地备份恢复回 VPS | `bash scripts/backup.sh restore` |

命令细节见 [部署文档](docs/deploy.md) 和 [备份文档](docs/backup.md)。

---

## 目录结构

```
vps-server/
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
│   ├── deploy.sh         # 部署入口（自动挑带 paramiko 的解释器）
│   ├── deploy_engine.py  # 部署实现：上传 + systemd + 验证
│   ├── backup.sh         # 备份入口
│   └── backup_engine.py  # 备份实现：拉取/查看/恢复
├── backups/              # 本地备份（gitignore，不进版本库）
│   ├── .vps_pass         # VPS 密码（权限 600）
│   ├── data.json.gz      # 最新副本，每次覆盖写
│   └── snapshots/        # 一次性留档，不会被覆盖
├── docs/                 # 文档
│   ├── deploy.md         # 部署流程 + 环境踩坑
│   ├── backup.md         # 备份与恢复
│   └── dev.md            # 新增工具 / 本地调试
├── requirements.txt
└── data.json             # 运行期业务数据（gitignore，不进版本库）
```

> 线上目录是这份的镜像：`/root/vps-server/` 下同样有 `app.py`、`tools/`、`data.json`。

---

## 文档

- 📦 [部署指南](docs/deploy.md) — 首次上线、日常更新、systemd、以及 Ubuntu 26.04 新镜像的坑
- 💾 [备份与恢复](docs/backup.md) — 两层备份策略、一键拉取/恢复、数据校验
- 🛠️ [开发指南](docs/dev.md) — 怎么加一个新工具、本地怎么跑起来

---

## 一句话提醒

所有工具的业务数据都只存在 VPS 的 `/root/vps-server/data.json` **这一个文件**里。
它没了，加班记录和薪资数据就都没了 —— 备份方案见 [docs/backup.md](docs/backup.md)。
