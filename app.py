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
from pathlib import Path
from flask import Flask, request, jsonify, send_from_directory
from datetime import date, datetime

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


@app.route('/overtime/')
def overtime():
    return nocache(app.make_response(send_from_directory('overtime', 'index.html')))


@app.route('/salary/')
def salary():
    return nocache(app.make_response(send_from_directory('salary', 'index.html')))


@app.route('/qrcode/')
def qrcode():
    return nocache(app.make_response(send_from_directory('qr-code', 'index.html')))


@app.route('/json2csv/')
def json2csv():
    return nocache(app.make_response(send_from_directory('json-to-csv', 'index.html')))


@app.route('/diff/')
def diff():
    return nocache(app.make_response(send_from_directory('text-diff', 'index.html')))


@app.route('/markdown/')
def markdown():
    return nocache(app.make_response(send_from_directory('markdown', 'index.html')))


@app.route('/rename/')
def rename():
    return nocache(app.make_response(send_from_directory('batch-rename', 'index.html')))


# ============================================================
# 批量重命名工具 - 核心逻辑 & API
# ============================================================

RENAME_WORK_DIR = os.path.join(os.path.dirname(__file__), 'batch-rename', 'workspace')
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
    log_path = os.path.join(os.path.dirname(__file__), 'batch-rename', 'rename_log.csv')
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
        'tools': ['overtime', 'salary', 'qrcode', 'json2csv', 'diff', 'markdown', 'rename'],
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


if __name__ == '__main__':
    print(f"🚀 vps-server 启动中...")
    print(f"   端口: {SERVER_PORT}")
    print(f"   Debug: {'ON ⚠️' if DEBUG else 'OFF ✅'}")
    print(f"   管理密码: {'已设置 ✅' if os.environ.get('VPS_ADMIN_PWD') else '默认密码 ⚠️'}")
    print(f"   工具: json2csv, overtime, salary, qrcode, diff, markdown, rename")
    print()
    app.run(host='0.0.0.0', port=SERVER_PORT, debug=DEBUG)
