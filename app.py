#!/usr/bin/env python3
"""vps-server - 工作工具集（加班统计/薪资计算/二维码/JSON转CSV）
多人共享编辑，数据存储在 data.json
管理员登录后可以编辑，他人只读
"""
import json
import os
import re
import csv
import fnmatch
import hashlib
import secrets
import urllib.request
import urllib.parse
from pathlib import Path
from flask import Flask, request, jsonify, send_from_directory
from datetime import date, datetime

from tools import TOOLS, TOOLS_ROOT, tools_for_page

app = Flask(__name__, static_folder='.')

DATA_FILE = os.path.join(os.path.dirname(__file__), 'data.json')

# 管理员密码（必须通过环境变量设置）
ADMIN_PWD = os.environ.get('VPS_ADMIN_PWD')
if not ADMIN_PWD:
    print("⚠️  [警告] VPS_ADMIN_PWD 环境变量未设置，使用默认密码 'admin'")
    print(f"   请设置: export VPS_ADMIN_PWD='your_secure_password'")
    ADMIN_PWD = 'admin'

# 服务端口
SERVER_PORT = int(os.environ.get('PORT', '6789'))

# Debug 模式（生产环境必须关闭）
DEBUG = os.environ.get('FLASK_DEBUG', '').lower() in ('1', 'true', 'yes')

# --- 启动时间（用于 uptime 计算）---
start_time = datetime.now()


def verify_admin(pwd):
    return pwd == ADMIN_PWD


def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    today = date.today()
    return {'year': today.year, 'month': today.month, 'people': [], 'data': {}}


def save_data(s):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(s, f, ensure_ascii=False, indent=2)


# ============================================================
# 页面路由
# ============================================================

def nocache(resp):
    """添加反缓存头"""
    resp.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate, max-age=0'
    resp.headers['Pragma'] = 'no-cache'
    resp.headers['Expires'] = '0'
    return resp

@app.route('/')
def index():
    return nocache(app.make_response(send_from_directory('.', 'index.html')))


# --- 工具页路由 ---
# 以前每加一个工具都要复制粘贴一个几乎相同的函数，还容易和部署脚本里的映射不一致
# （历史上出现过「部署后验证假 404」）。现在统一由 tools/__init__.py 的清单自动生成，
# 加工具只需要改那一处。
for _tool in TOOLS:
    def _tool_view(_dir=_tool['dir']):
        def view():
            return nocache(app.make_response(
                send_from_directory(tools_for_page(_dir), 'index.html')))
        return view

    app.add_url_rule(_tool['url'], endpoint='tool_' + _tool['key'], view_func=_tool_view())

    # 工具目录下的静态文件（如英语笔记的 dict.js），让页面里相对路径引用的资源能加载
    def _tool_asset(_dir=_tool['dir']):
        def asset(filename):
            return nocache(app.make_response(
                send_from_directory(tools_for_page(_dir), filename)))
        return asset

    _asset_url = _tool['url'] + '<path:filename>'
    app.add_url_rule(_asset_url, endpoint='tool_asset_' + _tool['key'], view_func=_tool_asset())


# ============================================================
# 批量重命名工具 - 核心逻辑 & API
# ============================================================

RENAME_WORK_DIR = os.path.join(os.path.dirname(__file__), TOOLS_ROOT, 'batch-rename', 'workspace')
os.makedirs(RENAME_WORK_DIR, exist_ok=True)


def _list_items(target_dir, pattern='*', dirs_only=False, files_only=False):
    items = []
    for entry in sorted(os.listdir(target_dir)):
        if entry.startswith('.') or entry.startswith('__'):
            continue
        path = os.path.join(target_dir, entry)
        if dirs_only and not os.path.isdir(path):
            continue
        if files_only and not os.path.isfile(path):
            continue
        if not fnmatch.fnmatch(entry, pattern):
            continue
        items.append(entry)
    return items


def _preview_sn(target_dir):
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
    all_sns = sorted(set(list(renamed.keys()) + [s for _, _, s in pending]))
    by_sn = {}
    for ts, old, sn in pending:
        by_sn.setdefault(sn, []).append((ts, old))
    plan = []
    for sn in all_sns:
        max_seq = max(renamed[sn]) if renamed.get(sn) else 0
        for i, (ts, old) in enumerate(sorted(by_sn.get(sn, [])), 1):
            plan.append((old, f"66120DLFS{sn}_{max_seq + i}"))
    return plan


def _preview_replace(target_dir, find, replace, glob='*'):
    renames = []
    for name in _list_items(target_dir, pattern=glob):
        if find in name:
            renames.append((name, name.replace(find, replace)))
    return renames


def _preview_seq(target_dir, prefix, start=1, pad=2, glob='*'):
    items = _list_items(target_dir, pattern=glob)
    renames = []
    for i, name in enumerate(items, int(start)):
        num = str(i).zfill(int(pad))
        ext = Path(name).suffix
        renames.append((name, f"{prefix}_{num}{ext}"))
    return renames


def _preview_regex(target_dir, pattern, replacement, glob='*'):
    renames = []
    for name in _list_items(target_dir, pattern=glob):
        new_name = re.sub(pattern, replacement, name)
        if new_name != name:
            renames.append((name, new_name))
    return renames


def _execute_renames(renames, target_dir):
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
    log_path = os.path.join(os.path.dirname(__file__), TOOLS_ROOT, 'batch-rename', 'rename_log.csv')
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
    return count


def _build_plan(data):
    """Build rename plan from request data, returns (plan, error)"""
    mode = data.get('mode')
    target_dir = data.get('path', RENAME_WORK_DIR)
    if not os.path.isdir(target_dir):
        return None, 'Invalid path'
    try:
        if mode == 'sn':
            plan = _preview_sn(target_dir)
        elif mode == 'replace':
            plan = _preview_replace(target_dir, data['find'], data['replace'], data.get('glob', '*'))
        elif mode == 'seq':
            plan = _preview_seq(target_dir, data['prefix'], data.get('start', 1), data.get('pad', 2), data.get('glob', '*'))
        elif mode == 'regex':
            plan = _preview_regex(target_dir, data['pattern'], data['replacement'], data.get('glob', '*'))
        else:
            return None, 'Unknown mode'
    except re.error as e:
        return None, f'Regex error: {e}'
    except Exception as e:
        return None, str(e)
    return plan, None


@app.route('/rename/api/list', methods=['POST'])
def rename_api_list():
    data = request.json
    target_dir = data.get('path', RENAME_WORK_DIR)
    if not os.path.isdir(target_dir):
        return jsonify({'error': 'Invalid path'}), 400
    dirs = _list_items(target_dir, dirs_only=True)
    files = _list_items(target_dir, files_only=True)
    return jsonify({'path': target_dir, 'dirs': dirs, 'files': files})


@app.route('/rename/api/preview', methods=['POST'])
def rename_api_preview():
    data = request.json
    plan, error = _build_plan(data)
    if error:
        return jsonify({'error': error}), 400
    return jsonify({'plan': [{'old': o, 'new': n} for o, n in plan]})


@app.route('/rename/api/execute', methods=['POST'])
def rename_api_execute():
    data = request.json
    plan, error = _build_plan(data)
    if error:
        return jsonify({'error': error}), 400
    count = _execute_renames(plan, data.get('path', RENAME_WORK_DIR))
    return jsonify({'count': count, 'plan': [{'old': o, 'new': n} for o, n in plan]})


@app.route('/rename/api/upload', methods=['POST'])
def rename_api_upload():
    if 'files' not in request.files:
        return jsonify({'error': 'No files'}), 400
    session_id = request.form.get('session_id', 'default')
    session_dir = os.path.join(RENAME_WORK_DIR, session_id)
    os.makedirs(session_dir, exist_ok=True)
    uploaded = []
    for f in request.files.getlist('files'):
        if f.filename:
            filename = os.path.basename(f.filename)
            f.save(os.path.join(session_dir, filename))
            uploaded.append(filename)
    return jsonify({'path': session_dir, 'files': uploaded})


# ============================================================
# 系统 API
# ============================================================

@app.route('/status')
def status():
    """服务健康检查"""
    uptime = datetime.now() - start_time
    days = uptime.days
    hours = uptime.seconds // 3600
    minutes = (uptime.seconds % 3600) // 60

    data_ok = os.path.exists(DATA_FILE)
    try:
        with open(DATA_FILE, 'r') as f:
            json.load(f)
        data_ok = True
    except:
        data_ok = False

    return jsonify({
        'ok': True,
        'uptime': f'{days}d {hours}h {minutes}m',
        'started_at': start_time.isoformat(),
        'admin_pwd_set': os.environ.get('VPS_ADMIN_PWD') is not None,
        'debug': DEBUG,
        'data_file_ok': data_ok,
        'tools': [t['key'] for t in TOOLS],
        'port': SERVER_PORT
    })


# ============================================================
# 业务 API
# ============================================================

@app.route('/api/login', methods=['POST'])
def api_login():
    try:
        data = request.get_json(force=True)
        pwd = data.get('password', '')
        if verify_admin(pwd):
            return jsonify({'ok': True})
        return jsonify({'ok': False, 'error': '密码错误'}), 401
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 400


@app.route('/api/data', methods=['GET'])
def api_get():
    return jsonify(load_data())


@app.route('/api/data', methods=['POST'])
def api_save():
    auth = request.headers.get('Authorization', '')
    if not auth.startswith('Bearer '):
        return jsonify({'ok': False, 'error': '需要管理员登录'}), 401
    pwd = auth[7:]
    if not verify_admin(pwd):
        return jsonify({'ok': False, 'error': '密码错误'}), 401
    try:
        s = request.get_json(force=True)
        save_data(s)
        return jsonify({'ok': True})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 400


# ============================================================
# 英语笔记进度同步（同步码 = 钥匙，不需要账号）
# ============================================================

EN_PROGRESS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'en_progress')
EN_KEY_RE = re.compile(r'^[A-Za-z0-9_-]{3,64}$')


def _en_path(key):
    return os.path.join(EN_PROGRESS_DIR, key + '.json')


def _en_read(key):
    p = _en_path(key)
    if not os.path.exists(p):
        return None
    try:
        with open(p, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def _en_write(key, payload):
    os.makedirs(EN_PROGRESS_DIR, exist_ok=True)
    p = _en_path(key)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, p)


# ============================================================
# 英语笔记账号体系（多账号，跨设备自动同步）
# 账号名本身就是一个合法的同步码 key，数据存 <账号名>.json
# 账号密码单独存 en_users.json（账号名 -> 密码哈希），登录校验通过后前端用账号名做 key
# ============================================================

EN_USERS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'en_users.json')
EN_ACCOUNT_RE = re.compile(r'^[A-Za-z0-9_-]{3,32}$')   # 账号名 3-32 位


def _hash_pwd(pwd, salt):
    return hashlib.sha256((salt + ':' + pwd).encode('utf-8')).hexdigest()


def _en_users_read():
    if not os.path.exists(EN_USERS_FILE):
        return {}
    try:
        with open(EN_USERS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _en_users_write(users):
    os.makedirs(os.path.dirname(EN_USERS_FILE), exist_ok=True)
    tmp = EN_USERS_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(users, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, EN_USERS_FILE)


@app.route('/api/english/register', methods=['POST'])
def en_register():
    try:
        body = request.get_json(force=True)
    except Exception:
        return jsonify({'ok': False, 'error': '请求体不是合法 JSON'}), 400
    account = str(body.get('account') or '').strip()
    pwd = str(body.get('password') or '')
    if not EN_ACCOUNT_RE.match(account):
        return jsonify({'ok': False, 'error': '账号需 3-32 位字母/数字/_/-'}), 400
    if len(pwd) < 4 or len(pwd) > 64:
        return jsonify({'ok': False, 'error': '密码需 4-64 位'}), 400
    users = _en_users_read()
    if account in users:
        return jsonify({'ok': False, 'error': '账号已存在'}), 409
    salt = secrets.token_hex(16)
    users[account] = {'salt': salt, 'hash': _hash_pwd(pwd, salt)}
    _en_users_write(users)
    return jsonify({'ok': True, 'account': account})


@app.route('/api/english/login', methods=['POST'])
def en_login():
    try:
        body = request.get_json(force=True)
    except Exception:
        return jsonify({'ok': False, 'error': '请求体不是合法 JSON'}), 400
    account = str(body.get('account') or '').strip()
    pwd = str(body.get('password') or '')
    if not EN_ACCOUNT_RE.match(account):
        return jsonify({'ok': False, 'error': '账号格式不正确'}), 400
    users = _en_users_read()
    rec = users.get(account)
    if not rec:
        return jsonify({'ok': False, 'error': '账号不存在'}), 401
    if _hash_pwd(pwd, rec.get('salt', '')) != rec.get('hash', ''):
        return jsonify({'ok': False, 'error': '密码错误'}), 401
    return jsonify({'ok': True, 'account': account})


@app.route('/api/english/progress', methods=['GET'])
def en_progress_get():
    key = (request.args.get('key') or '').strip()
    if not EN_KEY_RE.match(key):
        return jsonify({'ok': False, 'error': '同步码需为 3-64 位字母/数字/_/-'}), 400
    data = _en_read(key)
    if data is None:
        return jsonify({'ok': True, 'found': False, 'progress': {}, 'user_words': [], 'deleted_words': [], 'updated_at': None})
    return jsonify({
        'ok': True,
        'found': True,
        'progress': data.get('progress', {}),
        'user_words': data.get('user_words', []),
        'deleted_words': data.get('deleted_words', []),
        'updated_at': data.get('updated_at')
    })


@app.route('/api/english/progress', methods=['POST'])
def en_progress_post():
    try:
        body = request.get_json(force=True)
    except Exception:
        return jsonify({'ok': False, 'error': '请求体不是合法 JSON'}), 400
    if not isinstance(body, dict):
        return jsonify({'ok': False, 'error': '请求体格式错误'}), 400

    key = str(body.get('key') or '').strip()
    if not EN_KEY_RE.match(key):
        return jsonify({'ok': False, 'error': '同步码需为 3-64 位字母/数字/_/-'}), 400

    progress = body.get('progress')
    if not isinstance(progress, dict):
        return jsonify({'ok': False, 'error': 'progress 必须是对象'}), 400
    if len(progress) > 5000:
        return jsonify({'ok': False, 'error': '词条数量超出限制'}), 400

    # 白名单清洗，只留预期字段，防止塞垃圾数据
    clean = {}
    for word, v in progress.items():
        if not isinstance(word, str) or not word or len(word) > 64:
            continue
        if not isinstance(v, dict):
            continue
        try:
            lv = int(v.get('lv', 0) or 0)
            r = int(v.get('r', 0) or 0)
            w = int(v.get('w', 0) or 0)
            t = int(v.get('t', 0) or 0)
            due = int(v.get('due', 0) or 0)
        except (TypeError, ValueError):
            continue
        clean[word] = {
            'lv': 0 if lv < 0 else (7 if lv > 7 else lv),
            'r': 0 if r < 0 else r,
            'w': 0 if w < 0 else w,
            't': 0 if t < 0 else t,
            'due': 0 if due < 0 else due
        }

    # 用户自增词（可选）：白名单清洗，word/ipa/cn 都是字符串、限长
    clean_words = []
    raw_words = body.get('user_words')
    if raw_words is not None:
        if not isinstance(raw_words, list):
            return jsonify({'ok': False, 'error': 'user_words 必须是数组'}), 400
        seen = set()
        for it in raw_words:
            if not isinstance(it, dict):
                continue
            w = str(it.get('word') or '').strip()
            if not w or len(w) > 64 or w in seen:
                continue
            ipa = str(it.get('ipa') or '').strip()
            cn = str(it.get('cn') or '').strip()
            if len(ipa) > 128 or len(cn) > 256:
                continue
            if not cn:
                continue
            seen.add(w)
            clean_words.append({'word': w, 'ipa': ipa, 'cn': cn})

    # 删除清单（管理员删掉的单词，含内置词）：字符串数组、去重、限长
    clean_deleted = []
    raw_deleted = body.get('deleted_words')
    if raw_deleted is not None:
        if not isinstance(raw_deleted, list):
            return jsonify({'ok': False, 'error': 'deleted_words 必须是数组'}), 400
        seen = set()
        for it in raw_deleted:
            w = str(it or '').strip()
            if not w or len(w) > 64 or w in seen:
                continue
            seen.add(w)
            clean_deleted.append(w)
        if len(clean_deleted) > 5000:
            return jsonify({'ok': False, 'error': '删除清单超出限制'}), 400

    payload = {
        'progress': clean,
        'user_words': clean_words,
        'deleted_words': clean_deleted,
        'updated_at': datetime.now().isoformat(timespec='seconds')
    }
    try:
        _en_write(key, payload)
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500
    return jsonify({'ok': True, 'count': len(clean), 'updated_at': payload['updated_at']})


# ============================================================
# 英语笔记词典代理（拼写校验 + 音标补全）
# 浏览器直接调有道接口会被 CORS 拦截，改由服务器转发
# ============================================================

@app.route('/api/english/dict', methods=['GET'])
def en_dict_lookup():
    word = (request.args.get('q') or '').strip()
    if not word:
        return jsonify({'ok': False, 'error': '缺少参数 q'}), 400
    if len(word) > 64 or not re.match(r'^[A-Za-z][A-Za-z\'\- ]*$', word):
        return jsonify({'ok': False, 'error': '参数非法'}), 400
    url = 'https://dict.youdao.com/jsonapi?q=' + urllib.parse.quote(word)
    try:
        req = urllib.request.Request(url, headers={
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
            'Referer': 'https://dict.youdao.com/'
        })
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode('utf-8'))
    except Exception:
        # 网络/解析异常：不拦，仅不补音标
        return jsonify({'ok': True, 'skipped': True, 'ipa': '', 'cn': ''})

    ec = data.get('ec')
    if ec and ec.get('word'):
        w = ec['word'][0]
        ipa = w.get('usphone') or w.get('ukphone') or ''
        # 提取中文释义：trs[0].tr[0].l.i[0]，格式「词性. 释义1；释义2」
        cn = ''
        trs = w.get('trs') or []
        if trs:
            tr = trs[0].get('tr') or []
            if tr:
                i_list = (tr[0].get('l') or {}).get('i') or []
                if i_list:
                    raw = i_list[0] or ''
                    # 去词性前缀「adv. / n. / v. 」
                    raw = re.sub(r'^[a-zA-Z]+\s*\.\s*', '', raw)
                    # 截到第一个分号/冒号为止，得到核心释义（短语常有「坐下：指示…」）
                    raw = raw.split('；')[0].split(';')[0].split('：')[0].split(':')[0].strip()
                    cn = raw
        return jsonify({'ok': True, 'skipped': False,
                        'ipa': ('/' + ipa + '/') if ipa else '', 'cn': cn})
    # 查不到 → 拼写错误，返回建议
    suggest = ''
    typos = data.get('typos') or {}
    typo_list = typos.get('typo') or []
    if typo_list:
        suggest = '、'.join(t.get('word', '') for t in typo_list[:3])
    return jsonify({'ok': False, 'skipped': False, 'suggest': suggest})


if __name__ == '__main__':
    print(f"🚀 vps-server 启动中...")
    print(f"   端口: {SERVER_PORT}")
    print(f"   Debug: {'ON ⚠️' if DEBUG else 'OFF ✅'}")
    print(f"   管理密码: {'已设置 ✅' if os.environ.get('VPS_ADMIN_PWD') else '默认密码 ⚠️'}")
    print("   工具: " + ", ".join(t['key'] for t in TOOLS))
    print()
    app.run(host='0.0.0.0', port=SERVER_PORT, debug=DEBUG)
