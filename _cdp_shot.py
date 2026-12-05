# -*- coding: utf-8 -*-
"""最小 CDP 截图/度量工具（无需 websocket 库）。"""
import base64
import json
import os
import socket
import struct
import sys
import time
import urllib.parse
import urllib.request

PORT = 9225


def ws_connect(url):
    u = urllib.parse.urlparse(url)
    host, port = u.hostname, u.port or 80
    path = u.path + ('?' + u.query if u.query else '')
    s = socket.create_connection((host, port), timeout=30)
    key = base64.b64encode(os.urandom(16)).decode()
    req = (
        f'GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\n'
        'Upgrade: websocket\r\nConnection: Upgrade\r\n'
        f'Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n'
    )
    s.sendall(req.encode())
    buf = b''
    while b'\r\n\r\n' not in buf:
        buf += s.recv(4096)
    return s


def send(s, obj):
    payload = json.dumps(obj).encode()
    header = b'\x81'
    n = len(payload)
    mask = os.urandom(4)
    if n < 126:
        header += bytes([0x80 | n])
    elif n < 65536:
        header += bytes([0x80 | 126]) + struct.pack('>H', n)
    else:
        header += bytes([0x80 | 127]) + struct.pack('>Q', n)
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    s.sendall(header + mask + masked)


def recv(s):
    def readn(n):
        b = b''
        while len(b) < n:
            c = s.recv(n - len(b))
            if not c:
                raise IOError('closed')
            b += c
        return b

    b1, b2 = readn(2)
    n = b2 & 0x7F
    if n == 126:
        n = struct.unpack('>H', readn(2))[0]
    elif n == 127:
        n = struct.unpack('>Q', readn(8))[0]
    data = readn(n)
    return json.loads(data.decode('utf-8', 'replace'))


class Session:
    def __init__(self):
        info = json.load(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json'))
        page = [t for t in info if t.get('type') == 'page'][0]
        self.s = ws_connect(page['webSocketDebuggerUrl'])
        self.i = 0
        self.events = []

    def cmd(self, method, params=None):
        self.i += 1
        mid = self.i
        send(self.s, {'id': mid, 'method': method, 'params': params or {}})
        while True:
            msg = recv(self.s)
            if msg.get('id') == mid:
                if 'error' in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get('result', {})
            if 'method' in msg:
                self.events.append(msg)

    def goto(self, url, w, h, mobile=True):
        self.cmd('Emulation.setDeviceMetricsOverride', {
            'width': w, 'height': h, 'deviceScaleFactor': 1, 'mobile': mobile})
        self.cmd('Page.enable')
        self.cmd('Page.navigate', {'url': url})
        time.sleep(2.5)

    def eval(self, expr):
        r = self.cmd('Runtime.evaluate', {
            'expression': expr, 'returnByValue': True, 'awaitPromise': True})
        return r.get('result', {}).get('value')

    def shot(self, path):
        r = self.cmd('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': False})
        with open(path, 'wb') as f:
            f.write(base64.b64decode(r['data']))
        return path


if __name__ == '__main__':
    target = sys.argv[1] if len(sys.argv) > 1 else 'index.html'
    if not target.startswith('/'):
        target = '/' + target
    w = int(sys.argv[2]) if len(sys.argv) > 2 else 390
    h = int(sys.argv[3]) if len(sys.argv) > 3 else 900
    out = sys.argv[4] if len(sys.argv) > 4 else 'shot.png'
    ses = Session()
    ses.goto(f'http://127.0.0.1:8002{target}', w, h, mobile=(w < 800))
    m = ses.eval('''(() => {
      const h1 = document.querySelector('h1');
      const r = h1 ? h1.getBoundingClientRect() : null;
      const over = [...document.querySelectorAll('*')].filter(e => {
        const b = e.getBoundingClientRect();
        return b.width > 0 && b.right > innerWidth + 0.6;
      }).slice(0, 5).map(e => e.tagName + '.' + (e.className || '').toString().split(' ')[0] + '@' + Math.round(e.getBoundingClientRect().right));
      return JSON.stringify({
        innerWidth, clientWidth: document.documentElement.clientWidth,
        scrollWidth: document.documentElement.scrollWidth,
        h1: r ? {x: r.x, y: r.y, w: r.width, h: r.height} : null,
        h1Lines: h1 ? h1.innerText.split('\\n').length : 0,
        lh: h1 ? getComputedStyle(h1).lineHeight : null,
        overflow: over
      });
    })()''')
    ses.shot(out)
    print(m)
    print('saved', out)
