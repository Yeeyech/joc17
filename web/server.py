# -*- coding: utf-8 -*-
"""弈枢 PIVOT 网页版服务（部署用）。

与桌面版差异（有意为之，桌面版权限边界不受影响）：
  - 监听 0.0.0.0 + PORT 环境变量，供平台反向代理；
  - 不依赖 pywebview，纯标准库；
  - 新增 /api/add_comp 默认关闭（公开链接上任何人都能写数据不安全），
    仅当环境变量 JOC17_ALLOW_EDIT=1 时才开放；
  - 其余路由白名单、请求体大小上限、缺口 > 4 拒绝等规则与桌面版一致。
"""

import json
import os
import sys
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from engine import TFTSearchEngine  # noqa: E402

try:
    from validate import validate_all
except Exception:
    validate_all = None

PORT = int(os.environ.get('PORT', 8002))
HOST = '0.0.0.0'
MAX_BODY_BYTES = 1024 * 1024
STATIC_ALLOWLIST = {'/index.html', '/play.html', '/recommend.html', '/transition.html', '/builder.html', '/lab.html'}
POST_ALLOWLIST = {'/api/add_comp', '/api/transition', '/api/recommend'}
ALLOW_EDIT = os.environ.get('JOC17_ALLOW_EDIT', '0') == '1'

engine = TFTSearchEngine(BASE_DIR, BASE_DIR)

HEALTH = {'errors': 0, 'warnings': 0, 'top': [], 'checked': False}


def run_self_check():
    global HEALTH
    if validate_all is None:
        return
    try:
        report = validate_all(BASE_DIR, BASE_DIR)
        top = [f"[{i['scope']}] {i['message']}" for i in (report['errors'] + report['warnings'])[:8]]
        HEALTH = {'errors': len(report['errors']), 'warnings': len(report['warnings']),
                  'top': top, 'checked': True}
        print(f"数据自检: 错误 {len(report['errors'])} / 告警 {len(report['warnings'])}", flush=True)
    except Exception as e:
        print(f"自检异常: {type(e).__name__}: {e}", flush=True)


class Handler(BaseHTTPRequestHandler):
    server_version = 'PivotWeb/1.0'

    def log_message(self, fmt, *args):  # 降噪：只保留错误
        if args and str(args[0]).startswith(('4', '5')):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # ---------- 基础工具 ----------
    def _json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, name, content_type):
        path = os.path.join(BASE_DIR, name)
        try:
            with open(path, 'rb') as f:
                body = f.read()
        except FileNotFoundError:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self):
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            raise ValueError('invalid Content-Length')
        if length <= 0:
            raise ValueError('empty request body')
        if length > MAX_BODY_BYTES:
            remaining = length
            while remaining > 0:
                chunk = self.rfile.read(min(65536, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
            raise ValueError('request body too large')
        payload = json.loads(self.rfile.read(length).decode('utf-8'))
        if not isinstance(payload, dict):
            raise ValueError('JSON body must be an object')
        return payload

    @staticmethod
    def _units_from(payload):
        units = payload.get('owned_units', [])
        if not isinstance(units, list) or len(units) > 10:
            raise ValueError('owned_units must be a list of at most 10 items')
        if any(not isinstance(u, str) for u in units):
            raise ValueError('owned_units must contain strings only')
        return units

    @staticmethod
    def _target_pop_from(payload, default):
        value = payload.get('target_pop', default)
        try:
            pop = int(value)
        except (ValueError, TypeError):
            raise ValueError('target_pop must be an integer')
        if not 1 <= pop <= 10:
            raise ValueError('target_pop must be between 1 and 10')
        return pop

    # ---------- GET ----------
    def do_GET(self):
        path = self.path.split('?', 1)[0]

        if path in ('/', '/index.html'):
            return self._send_file('index.html', 'text/html; charset=utf-8')
        if path in STATIC_ALLOWLIST and path.endswith('.html'):
            return self._send_file(path.lstrip('/'), 'text/html; charset=utf-8')

        if path == '/api/champions':
            return self._json(200, engine.champions)
        if path == '/api/items':
            try:
                with open(os.path.join(BASE_DIR, 'items_db.json'), 'r', encoding='utf-8') as f:
                    return self._json(200, json.load(f))
            except Exception:
                traceback.print_exc()
                return self._json(500, {'error': 'failed to load items_db.json'})
        if path == '/api/comps':
            # ?items=a,b 时顺带算好「装备运用」，默认列表也能给出调整建议
            query = urllib.parse.parse_qs(self.path.split('?', 1)[1]) if '?' in self.path else {}
            owned_items = [x for x in (query.get('items', [''])[0]).split(',') if x.strip()][:20]
            comps = []
            for name, data in engine.meta_comps.items():
                item = engine.decorate_comp(name, data, owned_items)
                item.update({'fit_score': 0, 'hex_hits': [], 'unit_hits': []})
                comps.append(item)
            return self._json(200, {'status': 'success', 'data': comps})
        if path == '/api/equips':
            # 装备库：成装 + 散件 + 配方 + 属性
            try:
                with open(os.path.join(BASE_DIR, 'equips_db.json'), 'r', encoding='utf-8') as f:
                    return self._json(200, json.load(f))
            except Exception:
                traceback.print_exc()
                return self._json(500, {'error': 'failed to load equips_db.json'})
        if path == '/api/hexes':
            # 海克斯库：按稀有度（白银/黄金/棱彩）分组
            # 附带六类分类；只加一个顶层键，不改原有分组 / 索引 / 筛选，也不放宽只读边界
            try:
                with open(os.path.join(BASE_DIR, 'hexes_db.json'), 'r', encoding='utf-8') as f:
                    data = json.load(f)
                try:
                    with open(os.path.join(BASE_DIR, 'hex_categories.json'), 'r', encoding='utf-8') as f:
                        cat = json.load(f)
                    data['categories'] = {
                        'order': cat.get('order', []),
                        'counts': cat.get('counts', {}),
                        'map': cat.get('map', {}),
                        'version': (cat.get('_meta') or {}).get('version', ''),
                    }
                except Exception:
                    pass  # 分类文件缺失时降级返回原库
                return self._json(200, data)
            except Exception:
                traceback.print_exc()
                return self._json(500, {'error': 'failed to load hexes_db.json'})
        if path == '/api/health':
            try:
                report = validate_all(BASE_DIR, BASE_DIR) if validate_all else {
                    'errors': [], 'warnings': [], 'infos': [], 'stats': {}}
                return self._json(200, {'status': 'success', 'data': report})
            except Exception as e:
                return self._json(500, {'status': 'error', 'message': str(e)})
        if path == '/api/trait_rewards':
            try:
                with open(os.path.join(BASE_DIR, 'trait_rewards.json'), 'r', encoding='utf-8') as f:
                    return self._json(200, {'status': 'success', 'data': json.load(f)})
            except Exception as e:
                return self._json(500, {'status': 'error', 'message': str(e)})
        if path == '/api/season_diff':
            try:
                with open(os.path.join(BASE_DIR, 'season_diff.json'), 'r', encoding='utf-8') as f:
                    return self._json(200, {'status': 'success', 'data': json.load(f)})
            except FileNotFoundError:
                return self._json(404, {'status': 'error', 'message': '尚未生成 season_diff.json'})
            except Exception as e:
                return self._json(500, {'status': 'error', 'message': str(e)})
        if path == '/api/config':
            return self._json(200, {
                'status': 'success',
                'data': {
                    'scoring': engine.scoring.as_public_dict() if engine.scoring else {
                        'version': 'unknown', 'note': 'scoring.json 未加载',
                        'default_weights': {}, 'tier_base_score': {},
                        'fit_weights': {}, 'trait_count': 0, 'warnings': []},
                    'stats': engine.dataset_stats(),
                    'health': HEALTH,
                    'editable': ALLOW_EDIT,
                }
            })

        if path.startswith('/api/'):
            return self._json(404, {'status': 'error', 'message': 'not found'})

        if path not in STATIC_ALLOWLIST:
            self.send_error(404)
            return
        return self._send_file(path.lstrip('/'), 'text/html; charset=utf-8')

    # ---------- POST ----------
    def do_POST(self):
        path = self.path.split('?', 1)[0]
        if path not in POST_ALLOWLIST:
            return self._json(405, {'status': 'error', 'message': 'method not allowed'})

        try:
            if path == '/api/add_comp' and not ALLOW_EDIT:
                return self._json(403, {
                    'status': 'error',
                    'message': '网页版为只读模式：新增阵容请在本机桌面版操作（桌面版写入本机文件，不受影响）。'
                })

            req = self._read_json_body()
            units = self._units_from(req)

            if path == '/api/transition':
                target_pop = self._target_pop_from(req, 6)
                if target_pop - len(units) > 4:
                    raise ValueError(f"系统限制：目标 {target_pop} 人口推演需至少锁定 {target_pop - 4} 张底牌变量")
                return self._json(200, {'status': 'success',
                                        'data': engine.find_best_transitions(units, target_pop)})

            if path == '/api/recommend':
                target_pop = self._target_pop_from(req, 8)
                owned_items = req.get('owned_items') or []
                if isinstance(owned_items, str):
                    owned_items = [x.strip() for x in owned_items.split(',') if x.strip()]
                if not isinstance(owned_items, list) or len(owned_items) > 20:
                    raise ValueError("owned_items 需为最多 20 件的装备名列表")
                templates = engine.recommend_comps(
                    req.get('hextechs', ''), units, top_n=28, owned_items=owned_items)
                flex = engine.generate_flex_comps(units, target_pop)
                return self._json(200, {'status': 'success', 'data': {'templates': templates, 'flex': flex}})

            if path == '/api/add_comp':
                # 仅在显式开启可写时走到这里；沙箱文件系统可能随重启重置
                comps_file = os.path.join(BASE_DIR, 'meta_comps.json')
                try:
                    with open(comps_file, 'r', encoding='utf-8') as f:
                        comps_data = json.load(f)
                except Exception:
                    comps_data = {}
                if not isinstance(comps_data, dict):
                    comps_data = {}
                comps_data.update(req)
                tmp = comps_file + '.tmp'
                with open(tmp, 'w', encoding='utf-8') as f:
                    json.dump(comps_data, f, ensure_ascii=False, indent=2)
                os.replace(tmp, comps_file)
                engine.meta_comps = comps_data
                return self._json(200, {'status': 'success', 'message': '写入成功'})

        except ValueError as e:
            return self._json(400, {'status': 'error', 'message': str(e)})
        except Exception:
            traceback.print_exc()
            return self._json(500, {'status': 'error', 'message': 'internal server error'})


def main():
    run_self_check()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f'弈枢 PIVOT 网页版已启动: http://{HOST}:{PORT} （可写={ALLOW_EDIT}）', flush=True)
    server.serve_forever()


if __name__ == '__main__':
    main()
