import json
import itertools
import os
import sys
import threading
import time
import traceback
import urllib.parse
import webview
from http.server import HTTPServer, SimpleHTTPRequestHandler

try:
    from scoring import ScoringConfig
except Exception:  # 缺少评分模块时仍可启动，权重回退到 traits_db 内联值
    ScoringConfig = None

try:
    from validate import validate_all
except Exception:
    validate_all = None

from engine import TFTSearchEngine

# ================= 权限边界（优化整改后完整保留）=================
# 1. 仅绑定 127.0.0.1：服务不对外网卡暴露。
# 2. 静态资源只读：STATIC_DIR 只放行 6 个业务页面，不提供源码/数据库文件直下。
# 3. 用户数据可写：新增阵容只写 USER_DIR 下的 meta_comps.json。
# 4. 路由白名单：GET 只读；POST 仅 /api/add_comp、/api/transition、/api/recommend。
# 5. 缺口 > 4 拒绝：过渡推演的算力保护规则保持不变。
# 以上语义在本次整改中未削弱、未删除，仅做显式化与加固。

# ================= 核心路径与物理寻址机制 =================
if hasattr(sys, '_MEIPASS'):
    # exe 运行时的解压临时目录 (存放 html, css, js, 默认 json)
    STATIC_DIR = sys._MEIPASS
    # exe 文件实际所在的真实物理目录 (存放用户新增阵容数据，防止重启丢失)
    USER_DIR = os.path.dirname(sys.executable)
else:
    # 纯 Python 脚本运行时的目录
    STATIC_DIR = os.path.dirname(os.path.abspath(__file__))
    USER_DIR = STATIC_DIR

# 静态根目录由 TFTRequestHandler 的 directory 参数显式指定，不再全局 chdir
MAX_BODY_BYTES = 1024 * 1024
STATIC_ALLOWLIST = {'/index.html', '/play.html', '/recommend.html', '/transition.html', '/builder.html', '/lab.html'}
POST_ALLOWLIST = {'/api/add_comp', '/api/transition', '/api/recommend'}


def resource_path(filename):
    """访问只读基础数据的绝对路径"""
    return os.path.join(STATIC_DIR, filename)


def user_data_path(filename):
    """访问/写入用户自定义数据的绝对路径"""
    return os.path.join(USER_DIR, filename)


# ================= 核心推演算法引擎（实现见 engine.py）=================
search_engine = TFTSearchEngine(STATIC_DIR, USER_DIR)

# 启动自检结果（软自检：只告警，不阻断服务）
HEALTH = {"errors": 0, "warnings": 0, "top": [], "checked": False}


def run_self_check():
    """调用 validate.py 做一次数据完整性自检，结果缓存供 /api/config 使用。"""
    global HEALTH
    if validate_all is None:
        print("自检跳过：validate.py 不可用", flush=True)
        return HEALTH
    try:
        report = validate_all(STATIC_DIR, USER_DIR)
        top = [f"[{i['scope']}] {i['message']}" for i in (report['errors'] + report['warnings'])[:8]]
        HEALTH = {
            "errors": len(report['errors']),
            "warnings": len(report['warnings']),
            "top": top,
            "checked": True,
        }
        stats = report['stats']
        print(f"数据自检: 阵容 {stats['comps']} / 弈子 {stats['champions']} / "
              f"羁绊 {stats['traits']} / 装备 {stats['items']} | "
              f"错误 {len(report['errors'])} 条，告警 {len(report['warnings'])} 条", flush=True)
        for row in top[:5]:
            print(f"  ! {row}", flush=True)
    except Exception as e:
        print(f"自检异常（不阻断启动）: {type(e).__name__}: {e}", flush=True)
    return HEALTH


# ================= API 路由与 HTTP 服务 =================
class TFTRequestHandler(SimpleHTTPRequestHandler):
    """仅监听本机的静态页面 + JSON 接口；权限边界见文件顶部说明。"""

    def __init__(self, *args, **kwargs):
        # 显式指定静态根目录，替代原先的全局 os.chdir(STATIC_DIR)
        kwargs.setdefault('directory', STATIC_DIR)
        super().__init__(*args, **kwargs)

    def _send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self):
        """读取并校验 JSON 请求体；限制大小，防止超大请求占用内存。"""
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            raise ValueError('invalid Content-Length')
        if length <= 0:
            raise ValueError('empty request body')
        if length > MAX_BODY_BYTES:
            # 分块丢弃超限请求体，避免客户端在发送途中遭遇连接重置；内存占用仍受上限约束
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

    def do_GET(self):
        path = self.path.split('?', 1)[0]

        if path == '/':
            self.path = '/index.html'
            return super().do_GET()

        if path == '/api/champions':
            try:
                with open(resource_path('champions_db.json'), 'r', encoding='utf-8') as f:
                    self._send_json(200, json.loads(f.read()))
            except Exception:
                traceback.print_exc()
                self._send_json(500, {"error": "failed to load champions_db.json"})
            return

        if path == '/api/items':
            try:
                with open(resource_path('items_db.json'), 'r', encoding='utf-8') as f:
                    self._send_json(200, json.loads(f.read()))
            except Exception:
                traceback.print_exc()
                self._send_json(500, {"error": "failed to load items_db.json"})
            return

        if path == '/api/comps':
            # 直接返回全部 19.1 阵容，供页面默认展示，无需先输入海克斯或弈子。
            # ?items=a,b 时顺带按这批装备算好「装备运用」，让默认列表也能给出调整建议。
            q = urllib.parse.parse_qs(self.path.split('?', 1)[1]) if '?' in self.path else {}
            owned_items = [x for x in (q.get('items', [''])[0]).split(',') if x.strip()][:20]
            comps = []
            for name, data in search_engine.meta_comps.items():
                item = search_engine.decorate_comp(name, data, owned_items)
                item.update({"fit_score": 0, "hex_hits": [], "unit_hits": []})
                comps.append(item)
            self._send_json(200, {"status": "success", "data": comps})
            return

        if path == '/api/equips':
            # 装备库：成装 + 散件 + 配方 + 属性，供推荐页「已有装备」点选
            try:
                with open(resource_path('equips_db.json'), 'r', encoding='utf-8') as f:
                    self._send_json(200, json.loads(f.read()))
            except Exception:
                traceback.print_exc()
                self._send_json(500, {"error": "failed to load equips_db.json"})
            return

        if path == '/api/hexes':
            # 海克斯库：按稀有度（白银/黄金/棱彩）分好组，供推荐页做三色选择
            # 附带六类分类（人工规则产物）；只加一个顶层键，不改原有分组 / 索引 / 筛选
            try:
                with open(resource_path('hexes_db.json'), 'r', encoding='utf-8') as f:
                    data = json.loads(f.read())
                try:
                    with open(resource_path('hex_categories.json'), 'r', encoding='utf-8') as f:
                        cat = json.loads(f.read())
                    data['categories'] = {
                        'order': cat.get('order', []),
                        'counts': cat.get('counts', {}),
                        'map': cat.get('map', {}),
                        'version': (cat.get('_meta') or {}).get('version', ''),
                    }
                except Exception:
                    pass  # 分类文件缺失时降级返回原库，不影响既有功能
                self._send_json(200, data)
            except Exception:
                traceback.print_exc()
                self._send_json(500, {"error": "failed to load hexes_db.json"})
            return

        if path == '/api/health':
            # 只读：完整数据健康报告，供「实验室」展示，不开放任何写操作
            try:
                report = validate_all(STATIC_DIR, USER_DIR) if validate_all else {
                    'errors': [], 'warnings': [], 'infos': [], 'stats': {}}
                self._send_json(200, {'status': 'success', 'data': report})
            except Exception as e:
                self._send_json(500, {'status': 'error', 'message': str(e)})
            return

        if path == '/api/trait_rewards':
            try:
                with open(resource_path('trait_rewards.json'), 'r', encoding='utf-8') as f:
                    self._send_json(200, {'status': 'success', 'data': json.loads(f.read())})
            except Exception as e:
                self._send_json(500, {'status': 'error', 'message': str(e)})
            return

        if path == '/api/season_diff':
            # 只读：update_season.py 产出的差异清单，供实验室展示
            try:
                with open(resource_path('season_diff.json'), 'r', encoding='utf-8') as f:
                    self._send_json(200, {'status': 'success', 'data': json.loads(f.read())})
            except FileNotFoundError:
                self._send_json(404, {'status': 'error', 'message': '尚未生成 season_diff.json，请先在命令行运行 update_season.py'})
            except Exception as e:
                self._send_json(500, {'status': 'error', 'message': str(e)})
            return

        if path == '/api/config':
            # 评分配置 + 数据规模 + 启动自检结果，供前端做动态统计与“算力明细”说明
            payload = {
                "status": "success",
                "data": {
                    "scoring": search_engine.scoring.as_public_dict() if search_engine.scoring else {
                        "version": "unknown", "note": "scoring.json 未加载，权重回退到 traits_db",
                        "default_weights": {}, "tier_base_score": {}, "fit_weights": {},
                        "trait_count": 0, "warnings": []
                    },
                    "stats": search_engine.dataset_stats(),
                    "health": HEALTH or {"errors": 0, "warnings": 0, "top": [], "checked": False},
                    "editable": True
                }
            }
            self._send_json(200, payload)
            return

        if path.startswith('/api/'):
            self._send_json(404, {"status": "error", "message": "not found"})
            return

        # 静态只读白名单：只放行 6 个业务页面，源码/数据库文件不再可通过 HTTP 直取
        if path not in STATIC_ALLOWLIST:
            self.send_error(404)
            return
        return super().do_GET()

    def do_POST(self):
        path = self.path.split('?', 1)[0]
        if path not in POST_ALLOWLIST:
            self._send_json(405, {"status": "error", "message": "method not allowed"})
            return

        try:
            req = self._read_json_body()

            if path == '/api/add_comp':
                # 变量导流：写入用户层真实目录（权限语义不变）
                comps_file = user_data_path('meta_comps.json')

                if os.path.exists(comps_file):
                    with open(comps_file, 'r', encoding='utf-8') as f:
                        try:
                            comps_data = json.load(f)
                        except json.JSONDecodeError:
                            comps_data = {}
                else:
                    # 如果用户存档不存在，基于自带默认档进行叠加
                    try:
                        with open(resource_path('meta_comps.json'), 'r', encoding='utf-8') as f:
                            comps_data = json.load(f)
                    except Exception:
                        comps_data = {}

                if not isinstance(comps_data, dict):
                    comps_data = {}

                comps_data.update(req)

                # 原子替换：避免写入中断导致用户存档损坏，路径与权限不变
                tmp_file = comps_file + '.tmp'
                with open(tmp_file, 'w', encoding='utf-8') as f:
                    json.dump(comps_data, f, ensure_ascii=False, indent=2)
                os.replace(tmp_file, comps_file)

                search_engine.meta_comps = comps_data
                self._send_json(200, {"status": "success", "message": "写入成功"})
                return

            units = self._units_from(req)

            if path == '/api/transition':
                target_pop = self._target_pop_from(req, 6)
                if target_pop - len(units) > 4:
                    raise ValueError(f"系统限制：目标 {target_pop} 人口推演需至少锁定 {target_pop - 4} 张底牌变量")
                results = search_engine.find_best_transitions(units, target_pop)
                self._send_json(200, {"status": "success", "data": results})
                return

            if path == '/api/recommend':
                target_pop = self._target_pop_from(req, 8)
                owned_items = req.get('owned_items') or []
                if isinstance(owned_items, str):
                    owned_items = [x.strip() for x in owned_items.split(',') if x.strip()]
                if not isinstance(owned_items, list) or len(owned_items) > 20:
                    raise ValueError("owned_items 需为最多 20 件的装备名列表")
                templates = search_engine.recommend_comps(
                    req.get('hextechs', ""), units, top_n=28, owned_items=owned_items)
                flex = search_engine.generate_flex_comps(units, target_pop)
                self._send_json(200, {"status": "success", "data": {
                    "templates": templates,
                    "flex": flex
                }})
                return

        except ValueError as e:
            self._send_json(400, {"status": "error", "message": str(e)})
        except Exception:
            traceback.print_exc()
            self._send_json(500, {"status": "error", "message": "internal server error"})


# ================= 启动链路 =================
def start_logic():
    PORT = 8002
    # 权限边界：固定回环地址，不改为 0.0.0.0
    server = HTTPServer(('127.0.0.1', PORT), TFTRequestHandler)
    print(f"本地引擎已拉起: http://127.0.0.1:{PORT}", flush=True)
    server.serve_forever()


if __name__ == '__main__':
    run_self_check()

    # 开启后台子线程跑 Web 服务
    t = threading.Thread(target=start_logic)
    t.daemon = True
    t.start()

    if '--headless' in sys.argv:
        # 无桌面窗口模式：便于服务器/容器部署，HTTP 行为与桌面模式完全一致
        print('headless 模式：仅启动本地 HTTP 服务，按 Ctrl+C 退出', flush=True)
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            print('服务退出', flush=True)
    else:
        # 主线程创建窗口，默认访问根目录，即 index.html
        webview.create_window('金铲铲全栈助手 V1.0', 'http://127.0.0.1:8002', width=1200, height=800)
        webview.start()