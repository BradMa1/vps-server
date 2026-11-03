# 开发指南

## 一、加一个新工具（两处改动）

工具清单是**单一数据源**：`tools/__init__.py`。服务端路由、部署上传、健康检查都是从它生成的，
所以加工具不需要碰 `app.py`，也不需要碰部署脚本。

**第 1 步**：在 `tools/` 下建目录，放 `index.html`

```
tools/your-tool/index.html
```

**第 2 步**：在 `tools/__init__.py` 的 `TOOLS` 列表里加一条

```python
{
    'key': 'yourtool',          # 唯一标识，也是 /status 返回的名字
    'dir': 'your-tool',         # tools/ 下的子目录名
    'url': '/yourtool/',        # 线上路径（注意结尾斜杠）
    'name': '某某工具',
    'icon': '🔧',
    'desc': '一句话说明',
},
```

**第 3 步**（可选但建议）：在首页 `index.html` 加一张工具卡片

**第 4 步**：`./vps.sh deploy` 上线（会先自动备份数据），脚本会自动验证新路由是否 200

> 💡 `url` 一旦定下来就别改 —— 它就是用户书签里的地址。以后想换目录名，改 `dir` 就行，`url` 保持不变。

## 二、本地跑起来调试

Flask 只在特定环境里装了（系统自带的 `python3` 没有）。推荐在项目内建独立虚拟环境：

```bash
cd vps-server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

然后访问 http://localhost:6789/

> ⚠️ 必须在**项目根目录**启动，因为 `app.py` 会 `import tools`（工具清单在 `tools/__init__.py`）。
> `.venv` 已在 `.gitignore` 里，不会被提交。

改完想在本地先确认没炸：

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:6789/status   # 期望 200
curl -s http://localhost:6789/status | python3 -m json.tool             # 看工具清单和运行时长
```

## 三、约定

| 项 | 约定 |
|----|------|
| 工具目录命名 | 全小写短横线（kebab-case），如 `json-to-csv` |
| 工具入口文件 | 固定叫 `index.html` |
| URL slug | 简短、稳定，可与目录名不同（历史 slug 一律不改，避免书签失效） |
| 脚本命名 | `xxx.sh` 是入口（挑解释器、读密码），`xxx_engine.py` 是实现 |
| Python 依赖 | 只写在 `requirements.txt`，不要到处装 |

## 四、为什么工具清单只有一个地方

早期版本同一个映射在三处重复维护：`app.py` 的路由函数、部署脚本里的 `TOOL_DIRS`/`TOOL_URL`、
README 的工具表。改一处漏一处就出过"部署后验证 404"的假故障 —— 其实是部署脚本去验证了一个
压根不存在的路径，而不是真的挂了。

现在统一由 `tools/__init__.py` 生成，这类不一致从结构上就不可能再发生。

## 五、调试小贴士

- 页面改了但线上没变化：工具页是纯静态 HTML，可能被浏览器缓存。部署本身会给工具路由加
  `no-cache` 响应头，若还不行就强制刷新（⌘⇧R）。
- 部署脚本报找不到 paramiko：入口脚本会自动找解释器，如果全都找不到，
  给对应环境装一下 `pip install paramiko` 即可。
- 改了 `app.py` 后线上 500：先 `journalctl -u vps-server -n 50` 看报错，十有八九是 import 或路径问题。
