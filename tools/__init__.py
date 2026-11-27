#!/usr/bin/env python3
"""工具清单 —— 全项目唯一的「工具有哪些」数据源。

以前同一个映射在三处重复维护（app.py 路由、deploy_engine.py 的 TOOL_DIRS/TOOL_URL、
README 的工具表），改一处漏一处就会出现「部署后验证 404」这类假故障。
现在统一在这里登记，其他地方都读它。

新增一个工具只需要两步：
  1. 在 tools/ 下新建目录，放一个 index.html
  2. 在下面的 TOOLS 列表里加一条记录

字段说明：
  key   工具唯一标识（内部用，同时也是 /status 里返回的名字）
  dir   tools/ 下的子目录名
  url   线上访问路径（保持历史 slug 不变，避免破坏已有书签/外链）
  name  显示名称
  icon  图标 emoji
  desc  一句话说明
"""

# 所有前端工具所在的根目录
TOOLS_ROOT = 'tools'

TOOLS = [
    {
        'key': 'diff',
        'dir': 'text-diff',
        'url': '/diff/',
        'name': '文本对比',
        'icon': '📄',
        'desc': '代码/配置/文件夹对比，支持粘贴/上传/URL/文件夹',
    },
    {
        'key': 'overtime',
        'dir': 'overtime',
        'url': '/overtime/',
        'name': '加班统计',
        'icon': '📊',
        'desc': '月历视图，多人编辑，需管理员密码',
    },
    {
        'key': 'salary',
        'dir': 'salary',
        'url': '/salary/',
        'name': '薪资计算',
        'icon': '💰',
        'desc': '底薪+绩效+加班费+汇率换算',
    },
    {
        'key': 'qrcode',
        'dir': 'qr-code',
        'url': '/qrcode/',
        'name': '二维码生成',
        'icon': '📱',
        'desc': '文本/链接生成二维码，支持下载 PNG',
    },
    {
        'key': 'json2csv',
        'dir': 'json-to-csv',
        'url': '/json2csv/',
        'name': 'JSON 转 CSV',
        'icon': '🔄',
        'desc': '多 JSON 合并、嵌套展开、预览下载',
    },
    {
        'key': 'markdown',
        'dir': 'markdown',
        'url': '/markdown/',
        'name': 'Markdown 编辑器',
        'icon': '📝',
        'desc': '实时渲染预览、同步滚动、导出 HTML/MD',
    },
    {
        'key': 'rename',
        'dir': 'batch-rename',
        'url': '/rename/',
        'name': '批量重命名',
        'icon': '🗂️',
        'desc': '时间戳/查找替换/序列编号/正则 四种模式',
    },
    {
        'key': 'english',
        'dir': 'english-notes',
        'url': '/english/',
        'name': '英语笔记',
        'icon': '📖',
        'desc': '语法 + 词汇 + 错题 + 多邻国单词本，可搜索',
    },
]


def tools_for_page(directory_name):
    """返回某个工具目录在 tools/ 下的实际路径，例如 tools/text-diff"""
    return '%s/%s' % (TOOLS_ROOT, directory_name)


def get_tool(key):
    """按 key 取工具定义，找不到返回 None"""
    for t in TOOLS:
        if t['key'] == key:
            return t
    return None


if __name__ == '__main__':
    for t in TOOLS:
        print('%-10s %-18s %-12s %s' % (t['key'], tools_for_page(t['dir']), t['url'], t['name']))
