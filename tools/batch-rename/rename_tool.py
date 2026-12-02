#!/usr/bin/env python3
"""
批量重命名工具 — 拖文件夹到终端就能用

用法：
  python3 rename_tool.py              # 处理当前目录
  python3 rename_tool.py /path/to/dir # 处理指定目录（拖进来即可）
"""

import os
import re
import sys
import csv
import fnmatch
from datetime import datetime
from pathlib import Path


def get_target_dir():
    """从命令行参数获取目录，没有就用脚本所在目录"""
    if len(sys.argv) > 1:
        p = sys.argv[1].strip().strip('"').strip("'")
        if os.path.isdir(p):
            return os.path.abspath(p)
        print(f"目录不存在: {p}")
        sys.exit(1)
    return os.path.dirname(os.path.abspath(__file__))


def get_items(target_dir, pattern='*', dirs_only=False, files_only=False):
    items = []
    script_path = os.path.abspath(__file__)
    for entry in sorted(os.listdir(target_dir)):
        if entry.startswith('.') or entry.startswith('__'):
            continue
        path = os.path.join(target_dir, entry)
        if os.path.abspath(path) == script_path:
            continue
        if dirs_only and not os.path.isdir(path):
            continue
        if files_only and not os.path.isfile(path):
            continue
        if not fnmatch.fnmatch(entry, pattern):
            continue
        items.append(entry)
    return items


def auto_detect_subdir(target_dir):
    """如果当前目录只有1个文件夹且里面有子文件夹，自动切进去"""
    dirs = get_items(target_dir, dirs_only=True)
    if len(dirs) == 1:
        sub_path = os.path.join(target_dir, dirs[0])
        sub_dirs = get_items(sub_path, dirs_only=True)
        if len(sub_dirs) >= 1:
            print(f"\n  检测到数据在子目录: {dirs[0]}/")
            print(f"  自动切换到: {sub_path}")
            return sub_path
    return target_dir


def show_preview(renames):
    if not renames:
        print("\n  没有需要重命名的文件")
        return False
    print(f"\n  共 {len(renames)} 个：")
    for old, new in renames:
        arrow = "  (无变化)" if old == new else f"  ->  {new}"
        print(f"  {old}{arrow}")
    return True


def confirm_and_run(renames, target_dir):
    if not show_preview(renames):
        return
    ans = input("\n  确认执行？(y/n): ").strip().lower()
    if ans != 'y':
        print("  已取消")
        return

    # 临时名中转防冲突
    temp_map = {}
    for old, new in renames:
        if old == new:
            continue
        old_path = os.path.join(target_dir, old)
        tmp = f"__tmp__{abs(hash(old))}"
        tmp_path = os.path.join(target_dir, tmp)
        os.rename(old_path, tmp_path)
        temp_map[new] = tmp

    count = 0
    for new, tmp in temp_map.items():
        os.rename(os.path.join(target_dir, tmp), os.path.join(target_dir, new))
        count += 1

    # 写日志（放在脚本同级目录）
    script_dir = os.path.dirname(os.path.abspath(__file__))
    log_path = os.path.join(script_dir, 'rename_log.csv')
    rows = []
    if os.path.exists(log_path):
        with open(log_path, 'r', encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    for old, new in renames:
        if old != new:
            rows.append({'time': now, 'old': old, 'new': new})
    with open(log_path, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['time', 'old', 'new'])
        w.writeheader()
        w.writerows(rows)

    print(f"\n  完成！重命名 {count} 个，日志已写入 rename_log.csv")


# ============================================================
# 模式1：数据时间戳编号
# ============================================================
def mode_sn(target_dir):
    renamed = {}
    pending = []

    for name in sorted(os.listdir(target_dir)):
        path = os.path.join(target_dir, name)
        if not os.path.isdir(path):
            continue
        m1 = re.match(r'66120DLFS(\w+)_(\d{1,3})$', name)
        if m1:
            renamed.setdefault(m1.group(1), []).append(int(m1.group(2)))
            continue
        m2 = re.match(r'66120DLFS(\w+)_(\d{14})$', name)
        if m2:
            pending.append((m2.group(2), name, m2.group(1)))

    print("\n  === 当前状态 ===")
    all_sns = sorted(set(list(renamed.keys()) + [s for _, _, s in pending]))
    for sn in all_sns:
        done = sorted(renamed.get(sn, []))
        todo = sum(1 for _, _, s in pending if s == sn)
        done_str = f"_{done[0]}~_{done[-1]}" if done else "无"
        print(f"  SN {sn}：已有 {len(done)} 个 ({done_str})，待处理 {todo} 个")

    by_sn = {}
    for ts, old, sn in pending:
        by_sn.setdefault(sn, []).append((ts, old))

    plan = []
    for sn in all_sns:
        max_seq = max(renamed[sn]) if renamed.get(sn) else 0
        for i, (ts, old) in enumerate(sorted(by_sn.get(sn, [])), 1):
            plan.append((old, f"66120DLFS{sn}_{max_seq + i}"))

    confirm_and_run(plan, target_dir)


# ============================================================
# 模式2：查找替换
# ============================================================
def mode_replace(target_dir):
    find = input("  查找什么: ").strip()
    if not find:
        return
    replace = input("  替换成: ").strip()
    glob = input("  筛选 (回车=全部, 如 *.csv): ").strip() or '*'

    renames = []
    for name in get_items(target_dir, pattern=glob):
        if find in name:
            renames.append((name, name.replace(find, replace)))
    confirm_and_run(renames, target_dir)


# ============================================================
# 模式3：序列编号
# ============================================================
def mode_seq(target_dir):
    prefix = input("  前缀 (如 photo, test): ").strip()
    if not prefix:
        return
    start = input("  起始编号 (回车=1): ").strip() or '1'
    pad = input("  补零位数 (回车=2, 如01): ").strip() or '2'
    glob = input("  筛选 (回车=全部, 如 *.png): ").strip() or '*'

    items = get_items(target_dir, pattern=glob)
    renames = []
    for i, name in enumerate(items, int(start)):
        num = str(i).zfill(int(pad))
        ext = Path(name).suffix
        renames.append((name, f"{prefix}_{num}{ext}"))
    confirm_and_run(renames, target_dir)


# ============================================================
# 模式4：正则替换
# ============================================================
def show_regex_help():
    """显示正则表达式使用说明"""
    print("""
  ╔══════════════════════════════════════════════════════════╗
  ║              正则表达式速查手册                          ║
  ╚══════════════════════════════════════════════════════════╝

  ── 基础符号 ──────────────────────────────────────────
    .        匹配任意一个字符
    \\d       匹配数字 (0-9)
    \\D       匹配非数字
    \\w       匹配字母、数字、下划线
    \\W       匹配非字母数字下划线
    \\s       匹配空格、Tab等空白
    \\S       匹配非空白

  ── 量词 ─────────────────────────────────────────────
    *        前面的出现 0 次或多次
    +        前面的出现 1 次或多次
    ?        前面的出现 0 次或 1 次
    {n}      前面的出现恰好 n 次
    {n,}     前面的出现至少 n 次
    {n,m}    前面的出现 n 到 m 次

  ── 位置 ─────────────────────────────────────────────
    ^        匹配开头
    $        匹配结尾

  ── 分组与捕获 ───────────────────────────────────────
    ()       分组并捕获，替换时用 \\1 \\2 引用
    (?:...)  分组但不捕获
    [...]    匹配括号内任意一个字符
    [^...]   匹配不在括号内的任意字符
    |        或 (A|B 匹配A或B)

  ── 替换中的引用 ─────────────────────────────────────
    \\1       引用第1个括号捕获的内容
    \\2       引用第2个括号捕获的内容
    \\g<1>    同 \\1，另一种写法

  ── 常用示例 ─────────────────────────────────────────
    目标                          正则              替换
    ──────────────────────────── ──────────────── ──────────
    日期 20260625 -> 2026-06-25   (\\d{4})(\\d{2})(\\d{2})   \\1-\\2-\\3
    删除所有数字                   \\d+               (留空)
    删除前缀 IMG_                  IMG_              (留空)
    小写转大写前缀                 img               IMG
    只保留数字                     \\D                (留空)
    把空格换成下划线               \\s                _
    去掉文件名末尾的 _old          _old$             (留空)

  提示: 替换为留空 = 删除匹配内容

  ────────────────────────────────────────────────────────
""")


def mode_regex(target_dir):
    print("\n  正则替换模式")
    print("  1. 查看正则使用说明")
    print("  2. 直接输入正则")
    sub = input("  选择 (回车=直接输入): ").strip()

    if sub == '1':
        show_regex_help()
        input("  按回车继续输入正则...")

    pattern = input("\n  正则表达式: ").strip()
    if not pattern:
        return
    replacement = input("  替换为 (可用 \\1 \\2, 留空=删除): ").strip()
    glob = input("  筛选 (回车=全部, 如 *.csv): ").strip() or '*'

    try:
        renames = []
        for name in get_items(target_dir, pattern=glob):
            new_name = re.sub(pattern, replacement, name)
            if new_name != name:
                renames.append((name, new_name))
        confirm_and_run(renames, target_dir)
    except re.error as e:
        print(f"\n  正则错误: {e}")


# ============================================================
# 主入口
# ============================================================
def show_menu(target_dir):
    """显示菜单并返回用户选择"""
    # 重新统计（重命名后内容会变）
    items = get_items(target_dir)
    dirs = [i for i in items if os.path.isdir(os.path.join(target_dir, i))]
    files = [i for i in items if os.path.isfile(os.path.join(target_dir, i))]

    print(f"""
  +------------------------------------------+
  |          批量重命名工具 v3.4             |
  +------------------------------------------+
  当前目录: {target_dir}
  扫描结果: {len(dirs)} 个文件夹, {len(files)} 个文件

  1. 数据时间戳编号   (时间戳 -> _1, _2, _3...)
  2. 查找替换          (old -> new)
  3. 序列编号          (prefix_01, prefix_02...)
  4. 正则替换          (regex -> replacement)
  0. 退出

  ┌─ 视频 / 文件怎么选 ─────────────────────┐
  │ 去掉/改掉名字里的固定文字  ->  2 查找替换 │
  │ 按顺序统一编号 001、002…   ->  3 序列编号 │
  │ 名字乱、规则复杂          ->  4 正则替换 │
  │ 给 SN 文件夹编号(RTR专用)  ->  1 时间戳   │
  └──────────────────────────────────────────┘
""")
    return input("  选择 (0-4): ").strip()


def main():
    target_dir = get_target_dir()
    target_dir = auto_detect_subdir(target_dir)

    while True:
        choice = show_menu(target_dir)

        if choice == '1':
            mode_sn(target_dir)
        elif choice == '2':
            mode_replace(target_dir)
        elif choice == '3':
            mode_seq(target_dir)
        elif choice == '4':
            mode_regex(target_dir)
        elif choice == '0':
            print("  再见")
            break
        else:
            print("  无效选择")

        if choice != '0':
            print()
            input("  按回车继续...")


if __name__ == '__main__':
    main()
