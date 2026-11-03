# 备份与恢复

**核心事实**：所有工具的业务数据（加班、薪资等）集中存在 VPS 的
`/root/vps-server/data.json` **这一个文件**里。它没了，所有数据就没了。

采用**两层、各一份（覆盖写）**的策略 —— 不堆历史版本，所以几乎不占空间，但每一层都能单独救命。

| 层 | 位置 | 防什么 | 时机 |
|----|------|-------|------|
| ① VPS 本机快照 | `/root/vps-server/data.json.bak` | 误删、改乱、手滑保存错数据 | 每天 03:17（UTC）自动 |
| ② 本地异地副本 | 本项目的 `backups/data.json.gz` | VPS 整机故障 / 重装 / 服务商跑路 | 手动 `./vps.sh backup`（`deploy` 时也会自动先拉一次） |

> ⚠️ ① 和原数据在同一台机器上，**挡不住 VPS 整机挂掉**；只有 ② 能。
> 所以别偷懒，隔一阵子手动拉一次。

---

## 一、日常备份（把数据拉到本地）

在项目根目录，**手动备份就是一条命令**：

```bash
./vps.sh backup        # 拉最新数据，写进 backups/data.json.gz
./vps.sh list          # 看本地副本大小和更新时间（纯本地，不需要密码）
./vps.sh status        # 对比 VPS 与本地副本谁更新
```

macOS 上也可以双击 `vps.command`，在菜单里按 `2` 备份。

底层脚本同样可用：`bash scripts/backup.sh pull|list|status|restore|help`。

输出示例（数字随实际数据变化）：

```
本地最新副本（单文件，覆盖写）：
  /Users/brad/WorkBuddy/Claw/vps-server/backups/data.json.gz
    大小: 535      更新于: 2026-11-03 07:53:58
一次性留档（不会被覆盖）：
  /Users/brad/WorkBuddy/Claw/vps-server/backups/snapshots/data-2026-09-19-prereinstall.json.gz
  /Users/brad/WorkBuddy/Claw/vps-server/backups/snapshots/data-2026-09-26-before-pull.json.gz
```

每次 `pull` **覆盖写同一个文件**，不会越存越多。`snapshots/` 里的文件是手动放的一次性留档，
永远不会被自动覆盖 —— 比如重装 VPS 前，可以把当前这份复制一份进去：

```bash
cp backups/data.json.gz backups/snapshots/data-before-$(date +%F).json.gz
```

## 二、VPS 密码放哪

读取优先级：环境变量 `VPS_PASS` > **项目内 `backups/.vps_pass`** > 旧的全局路径 `~/.config/vps-backup/pass`。

`backups/` 整个目录已在 `.gitignore` 里，**不会进版本库**，不会随 git 把密码和数据推上去。
`backups/.vps_pass` 权限是 600（只有本人可读）。

> 历史遗留：`~/.config/vps-backup/pass` 仍作为兜底保留。确认不用后可以自己删掉：
> `rm -rf ~/.config/vps-backup`

## 三、恢复数据

### 情况 A：数据被误删 / 改乱（VPS 还活着）

直接用 VPS 上的本机快照回滚：

```bash
ssh root@145.79.143.97 "cp /root/vps-server/data.json.bak /root/vps-server/data.json && systemctl restart vps-server"
```

### 情况 B：VPS 重装了 / 整机没了（用本地副本）

```bash
./vps.sh restore
```

会**先让你输入 `yes` 确认**（因为会覆盖线上数据），然后把 `backups/data.json.gz` 推回 VPS、
解压写成 `data.json`、重启服务，并**校验落盘大小**，大小异常会直接报错退出
（以前这里有个隐患：命令没跑完就关连接，会假装成功）。

> 无人值守 / 脚本里调用可以加 `--yes` 跳过确认：`./vps.sh restore --yes`。

> 🚨 **顺序铁律**：重装后要恢复时，先确认 VPS 上有没有比本地副本**更新**的数据。
> 如果 VPS 上还有新数据，`restore` 会把它覆盖掉。判断方法：`./vps.sh status`，
> 或 SSH 上去看一眼 `/root/vps-server/data.json` 的修改时间与内容。

## 四、怎么确认数据是对的

恢复后别急着收工，用数量和金额对一下：

```bash
./vps.sh list    # 看大小是否符合预期

# 直接看内容摘要（天数、区间、各人工时）
gunzip -c backups/data.json.gz | python3 -c "
import sys,json
d=json.load(sys.stdin); data=d.get('data',{}); dates=sorted(data.keys()); tot={}
for day,v in data.items():
    for p,h in v.items(): tot[p]=tot.get(p,0)+h
print('天数:',len(dates),'区间:',dates[0],'~',dates[-1])
print('累计工时:',tot)
"
```

正常会显示类似：`天数: 99 区间: 2026-06-01 ~ 2026-11-28 累计工时: {...}`（具体数字随录入情况变化，重点看天数不是 0、区间合理）。

---

## 五、VPS 端的每日快照是怎么跑的

新镜像（Ubuntu 26.04）**没有 cron**，所以用的是 systemd timer：

| 文件 | 作用 |
|------|------|
| `/root/vps-server/backup_data.sh` | 复制 `data.json` → `data.json.bak`（覆盖写单份） |
| `/etc/systemd/system/vps-backup.service` | oneshot 服务，执行上面的脚本 |
| `/etc/systemd/system/vps-backup.timer` | 每天 03:17(UTC) 触发，即北京时间 11:17 |

手动立刻备份一次：

```bash
ssh root@145.79.143.97 "/root/vps-server/backup_data.sh"
```

看执行记录：

```bash
ssh root@145.79.143.97 "cat /root/vps-server/backup.log"
```

> ⚠️ 这两个文件**不在项目目录同步范围内**（避免部署时被覆盖），重装 VPS 后需要重新配置一次。
