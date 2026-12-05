import json
import os
import itertools
import time
from http.server import HTTPServer, SimpleHTTPRequestHandler

os.chdir(os.path.dirname(os.path.abspath(__file__)))

try:
    from scoring import ScoringConfig
except Exception:
    ScoringConfig = None


# ================= 1. 核心推演算法引擎 =================
class TFTSearchEngine:
    def __init__(self):
        try:
            with open('champions_db.json', 'r', encoding='utf-8') as f:
                self.champions = json.load(f)
            with open('traits_db.json', 'r', encoding='utf-8') as f:
                self.traits = json.load(f)
        except Exception as e:
            print(f"引擎初始化警告: {e}")
            self.champions = {}
            self.traits = {}
        self.scoring = ScoringConfig(os.path.abspath) if ScoringConfig else None

    def _weights_for(self, trait, entry):
        if self.scoring:
            return self.scoring.weights_for(trait, entry)
        return entry.get('power_weights', {})

    def calculate_score(self, board):
        trait_counts = {}
        unique_board = list(set(board))

        for unit in unique_board:
            if unit not in self.champions: continue
            for t in self.champions[unit].get('traits', []):
                trait_counts[t] = trait_counts.get(t, 0) + 1

        total_score = 0
        active_details = {}
        active_count = 0
        has_core_trait = 0  # 核心变量：是否满足3张同羁绊

        for trait, count in trait_counts.items():
            if trait in self.traits:
                # 记录是否满足优先级一
                if count >= 3:
                    has_core_trait = 1

                breakpoints = sorted(self.traits[trait]['breakpoints'], reverse=True)
                weights = self._weights_for(trait, self.traits[trait])
                for bp in breakpoints:
                    if count >= bp:
                        score = weights.get(str(bp), 0)
                        total_score += score
                        active_details[f"{trait}({count}/{bp})"] = score
                        active_count += 1
                        break

        return total_score, active_details, active_count, has_core_trait

    def find_best_transitions(self, owned_units, target_pop=6, max_cost=3, top_n=2):
        missing_slots = target_pop - len(owned_units)

        if missing_slots <= 0:
            score, details, count, has_core = self.calculate_score(owned_units)
            return [{"board": owned_units, "score": score, "details": details, "active_count": count}]

        candidates = [
            name for name, data in self.champions.items()
            if data.get('cost', 1) <= max_cost and name not in owned_units
        ]

        all_results = []
        for combo in itertools.combinations(candidates, missing_slots):
            test_board = owned_units + list(combo)
            score, details, active_count, has_core_trait = self.calculate_score(test_board)
            all_results.append({
                "board": test_board,
                "score": score,
                "details": details,
                "active_count": active_count,
                "has_core_trait": has_core_trait
            })

        # 核心逻辑替换：多维元组降序排序
        all_results.sort(key=lambda x: (x['has_core_trait'], x['active_count'], x['score']), reverse=True)

        unique_transitions = []
        seen_trait_signatures = set()

        # 指纹去重提取
        for r in all_results:
            signature = tuple(sorted([k.split('(')[0] for k in r['details'].keys()]))
            if signature not in seen_trait_signatures:
                seen_trait_signatures.add(signature)
                unique_transitions.append(r)
            if len(unique_transitions) >= top_n:
                break

        return unique_transitions


# 全局实例化引擎，避免高并发IO瓶颈
search_engine = TFTSearchEngine()


# ================= 2. API 路由与服务 =================
class TFTRequestHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/':
            self.path = '/builder.html'
            return super().do_GET()

        elif self.path == '/api/champions':
            self.send_response(200)
            self.send_header('Content-type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps(search_engine.champions, ensure_ascii=False).encode('utf-8'))
            return

        elif self.path == '/api/items':
            self.send_response(200)
            self.send_header('Content-type', 'application/json; charset=utf-8')
            self.end_headers()
            try:
                with open('items_db.json', 'r', encoding='utf-8') as f:
                    self.wfile.write(f.read().encode('utf-8'))
            except:
                self.wfile.write(b"{}")
            return

        return super().do_GET()

    def do_POST(self):
        # 原有：增加阵容功能
        if self.path == '/api/add_comp':
            # ... (保持之前的保存逻辑不变)
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            try:
                new_comp = json.loads(post_data.decode('utf-8'))
                comps_file = 'meta_comps.json'
                comps_data = {}
                if os.path.exists(comps_file):
                    with open(comps_file, 'r', encoding='utf-8') as f:
                        try:
                            comps_data = json.load(f)
                        except:
                            pass
                comps_data.update(new_comp)
                with open(comps_file, 'w', encoding='utf-8') as f:
                    json.dump(comps_data, f, ensure_ascii=False, indent=2)
                self.send_response(200)
                self.send_header('Content-type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(json.dumps({"status": "success"}).encode('utf-8'))
            except Exception as e:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(json.dumps({"status": "error", "message": str(e)}).encode('utf-8'))

        # 新增：过渡阵容智能推演接口
        elif self.path == '/api/transition':
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            try:
                req = json.loads(post_data.decode('utf-8'))
                owned_units = req.get('owned_units', [])
                target_pop = req.get('target_pop', 6)

                # 调用核心引擎
                results = search_engine.find_best_transitions(owned_units, target_pop)

                self.send_response(200)
                self.send_header('Content-type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(json.dumps({"status": "success", "data": results}, ensure_ascii=False).encode('utf-8'))
            except Exception as e:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(json.dumps({"status": "error", "message": str(e)}).encode('utf-8'))


if __name__ == '__main__':
    PORT = 8000
    server = HTTPServer(('127.0.0.1', PORT), TFTRequestHandler)
    print(f"后端服务运行中: http://127.0.0.1:{PORT}")
    server.serve_forever()