#!/usr/bin/env python3
"""PG-P4016 映射器 —— 原型后端（Python，仅用于验证交互与延迟）。

架构：
    浏览器 UI  <--HTTP/SSE-->  本进程  <--HID-->  手台
                                  |
                                  +--合成按键--> 系统

生产版建议用 Rust 重写（见 README），本文件只负责把产品形态跑通。
"""
import argparse
import json
import os
import pathlib
import sys
import tempfile
import threading
import time
import webbrowser

import hidcompat as hid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VID, PID = 0x2563, 0x0119
# 打包成单文件后资源在 _MEIPASS 下，配置文件放用户目录
BASE = pathlib.Path(getattr(sys, "_MEIPASS", pathlib.Path(__file__).parent))
WEB = BASE / "web"
def _pick_cfg():
    """配置目录：环境变量 > 用户目录 > 临时目录 > 当前目录，逐级降级。"""
    cands = []
    if os.environ.get("P4016_CONFIG"):
        cands.append(pathlib.Path(os.environ["P4016_CONFIG"]))
    cands.append(pathlib.Path.home() / ".p4016-mapper" / "config.json")
    cands.append(pathlib.Path(tempfile.gettempdir()) / "p4016-mapper" / "config.json")
    cands.append(pathlib.Path.cwd() / "p4016-config.json")
    for c in cands:
        try:
            c.parent.mkdir(parents=True, exist_ok=True)
            probe = c.parent / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return c
        except Exception:
            continue
    return cands[-1]


CFG_PATH = _pick_cfg()
CFG_DIR = CFG_PATH.parent

HAT_DIRS = {0: [0], 1: [0, 2], 2: [2], 3: [2, 4], 4: [4], 5: [4, 6], 6: [6], 7: [6, 0]}

DEFAULT_CONFIG = {
    "enabled": False,
    "output": "keyboard",
    "mode": "arcade",
    "axis_threshold": 40,
    "axis_deadzone": 12,
    "pulse_ms": 60,
    "xinput_preset": "xbox",
    "xinput_face": {"1": "X", "2": "A", "3": "B", "4": "Y"},
    "bindings": {
        "btn:1": "z", "btn:2": "x", "btn:3": "c", "btn:4": "v",
        "btn:5": "a", "btn:6": "s", "btn:7": "d", "btn:8": "f",
        "btn:9": "q", "btn:10": "w", "btn:13": "",
        "hat:0": "up", "hat:2": "right", "hat:4": "down", "hat:6": "left",
        "btn:14": "", "touch:left": "", "touch:right": "",
        "axis:X-": "", "axis:X+": "", "axis:Y-": "", "axis:Y+": "",
        "axis:Z-": "", "axis:Z+": "", "axis:Rz-": "", "axis:Rz+": "",
    },
}

lock = threading.Lock()
state = {"connected": False, "error": None, "bits": [], "hat": 8,
         "axes": {"X": 128, "Y": 128, "Z": 128, "Rz": 128},
         "rx": 0, "ry": 0, "ts": 0, "version": 0, "hz": 0}

config = json.loads(json.dumps(DEFAULT_CONFIG))
if CFG_PATH.exists():
    try:
        config.update(json.loads(CFG_PATH.read_text()))
    except Exception:
        pass
# 安全设计：启用状态不持久化，每次启动都必须手动开启
config["enabled"] = False

_held = set()
_kbd = None
_kbd_lock = threading.Lock()
_pulse_until = {}
_detected = "arcade"
_output = None
_output_kind = None


def get_output():
    """按需创建输出后端；失败则抛异常由调用方处理。"""
    global _output, _output_kind
    kind = config.get("output", "keyboard")
    if kind == _output_kind:
        return _output
    _output_kind = kind
    if kind == "xinput":
        from output_xinput import XInputOutput
        _output = XInputOutput()
    else:
        _output = None
    return _output
_rep_count = 0
_rate = 0.0
_rate_t = time.time()


def get_keyboard():
    global _kbd
    if _kbd is None:
        from pynput.keyboard import Controller
        _kbd = Controller()
    return _kbd


def to_key(name):
    from pynput.keyboard import Key
    if len(name) == 1:
        return name
    return getattr(Key, name)


def compute_outputs(st):
    """返回 (持续按住, 手势脉冲) 两组键。

    NORMAL 模式：轴 = 绝对位置，越过阈值就按住（持续语义）
    ARCADE 模式：轴 = 相对中线的滑动手势，触发后按 pulse_ms 松开（脉冲语义）
    """
    hold, gesture = set(), set()
    b = config["bindings"]
    for bit in st["bits"]:
        k = b.get(f"btn:{bit}")
        if k:
            hold.add(k)
    for d in HAT_DIRS.get(st["hat"], []):
        k = b.get(f"hat:{d}")
        if k:
            hold.add(k)
    for t in st.get("touch", []):
        if not t["a"]:
            continue
        k = b.get("touch:left" if t["x"] < 960 else "touch:right")
        if k:
            hold.add(k)
    arcade = st.get("detected", "arcade") == "arcade"
    thr = config["axis_threshold"]
    dz = config["axis_deadzone"]
    for axis, raw in st["axes"].items():
        delta = raw - 128
        if abs(delta) <= dz or abs(delta) < thr:
            continue
        k = b.get(f"axis:{axis}{'-' if delta < 0 else '+'}")
        if not k:
            continue
        (gesture if arcade else hold).add(k)
    return hold, gesture


def _release_all():
    global _held
    if _output is not None:
        _output.release()
    if not _held:
        return
    with _kbd_lock:
        kb = get_keyboard()
        for k in _held:
            try:
                kb.release(to_key(k))
            except Exception:
                pass
    _held = set()


def apply_injection(st):
    global _held
    if not config["enabled"]:
        _release_all()
        _pulse_until.clear()
        return
    if config.get("output") == "xinput":
        try:
            out = get_output()
            if out is not None:
                out.set_face(config.get("xinput_face"))
                out.apply(st)
        except Exception as e:
            print("XInput 输出失败，回退键盘:", e, flush=True)
            config["output"] = "keyboard"
        return

    hold, gesture = compute_outputs(st)
    now = time.time()
    with _kbd_lock:
        kb = get_keyboard()
        for k in hold - _held:
            try:
                kb.press(to_key(k))
            except Exception:
                pass
        for k in _held - hold:
            if k not in _pulse_until:
                try:
                    kb.release(to_key(k))
                except Exception:
                    pass
    _held = hold | (_held & set(_pulse_until))
    # 手势键：触发即按下，并不断续期
    pulse = config.get("pulse_ms", 60) / 1000.0
    with _kbd_lock:
        kb = get_keyboard()
        for k in gesture:
            if k not in _pulse_until:
                try:
                    kb.press(to_key(k))
                except Exception:
                    pass
            _pulse_until[k] = now + pulse
        for k in list(_pulse_until):
            if now > _pulse_until[k]:
                try:
                    kb.release(to_key(k))
                except Exception:
                    pass
                del _pulse_until[k]


def parse(data):
    b = bytes(data)
    body = b[1:] if b[0] == 0x01 and len(b) > 40 else b
    if len(body) < 9:
        return None
    hat = body[4] & 0x0F
    buttons = ((body[4] >> 4) | (body[5] << 4) | (body[6] << 12)) & 0x3FFF
    bits = [i + 1 for i in range(14) if buttons >> i & 1]
    touch = []
    for off in (35, 39):
        if off + 3 < len(body) + 9 and off + 3 < len(b):
            a = (b[off] & 0x80) == 0
            x = b[off + 1] | ((b[off + 2] & 0x0F) << 8)
            y = ((b[off + 2] & 0xF0) >> 4) | (b[off + 3] << 4)
            touch.append({"a": a, "x": x, "y": y})
    return {"bits": bits, "hat": hat, "touch": touch,
            "axes": {"X": body[0], "Y": body[1], "Z": body[2], "Rz": body[3]},
            "rx": body[7] if len(body) > 7 else 0,
            "ry": body[8] if len(body) > 8 else 0}


def reader_loop():
    global state, _rep_count, _rate, _rate_t, _detected
    dev = None
    while True:
        if dev is None:
            path = None
            for d in hid.enumerate(VID, PID):
                if d["usage_page"] == 0x0001:
                    path = d["path"]
                    break
            if not path:
                err = None
                if sys.platform == "win32":
                    codes = {c for c, _ in hid.open_errors()}
                    if 32 in codes:
                        err = "sharing_violation"
                    elif 5 in codes:
                        err = "access_denied"
                    elif codes:
                        err = "open_failed"
                with lock:
                    if state["connected"] or state.get("error") != err:
                        state = {**state, "connected": False, "bits": [], "hat": 8,
                                 "error": err,
                                 "version": state["version"] + 1, "detected": _detected}
                time.sleep(0.5)
                continue
            try:
                dev = hid.device()
                dev.open_path(path)
            except Exception as e:
                dev = None
                if sys.platform == "win32":
                    code = getattr(e, "errno", None)
                    err = ("sharing_violation" if code == 32 else
                           "access_denied" if code == 5 else "open_failed")
                else:
                    err = "exclusive_access" if "open failed" in str(e) else "open_failed"
                with lock:
                    state = {**state, "connected": False, "error": err,
                             "version": state["version"] + 1}
                time.sleep(0.5)
                continue
        try:
            data = dev.read(64, timeout_ms=200)
        except Exception:
            try:
                dev.close()
            finally:
                dev = None
            continue
        if not data:
            continue
        st = parse(data)
        if not st:
            continue
        if abs(st["axes"]["Y"] - 128) > 20 or abs(st["axes"]["Rz"] - 128) > 20:
            _detected = "normal"
        st["detected"] = _detected
        _rep_count += 1
        now = time.time()
        if now - _rate_t >= 0.5:
            _rate = _rep_count / (now - _rate_t)
            _rep_count = 0
            _rate_t = now
        with lock:
            state = {**st, "connected": True, "error": None, "ts": now, "hz": round(_rate),
                     "version": state["version"] + 1, "detected": _detected}
        try:
            apply_injection(st)
        except Exception as e:
            print("注入失败:", e)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = (WEB / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/config":
            with lock:
                self._json(config)
        elif self.path == "/api/state":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            last = -1
            try:
                while True:
                    with lock:
                        st = dict(state)
                        ver = st["version"]
                    if ver != last:
                        last = ver
                        self.wfile.write(b"data: " + json.dumps(st).encode() + b"\n\n")
                        self.wfile.flush()
                    else:
                        time.sleep(0.004)
            except (BrokenPipeError, ConnectionResetError):
                pass
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n) if n else b"{}"
        try:
            payload = json.loads(raw or b"{}")
        except Exception:
            return self._json({"error": "bad json"}, 400)
        if self.path == "/api/config":
            with lock:
                if "bindings" in payload:
                    config["bindings"].update(payload["bindings"])
                for k in ("enabled", "output", "mode", "axis_threshold", "axis_deadzone",
                      "xinput_preset", "xinput_face"):
                    if k in payload:
                        config[k] = payload[k]
                saved, err = True, ""
                try:
                    to_save = {k: v for k, v in config.items() if k != "enabled"}
                    CFG_PATH.write_text(json.dumps(to_save, ensure_ascii=False, indent=2))
                except Exception as e:
                    saved, err = False, str(e)
            self._json({"ok": True, "saved": saved, "error": err, "config": config})
        elif self.path == "/api/test":
            self._json({"ok": True})
        else:
            self._json({"error": "not found"}, 404)


def _alive(url, timeout=1.5):
    """探测该端口上跑的是不是本程序。"""
    try:
        import urllib.request
        with urllib.request.urlopen(url + "api/config", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def _bind(port):
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8777)
    ap.add_argument("--open", action="store_true", help="启动后自动打开浏览器")
    args = ap.parse_args()

    url = f"http://127.0.0.1:{args.port}/"
    srv = None
    try:
        srv = _bind(args.port)
    except OSError as e:
        # 端口被占：先看是不是本程序的另一个实例
        if _alive(url):
            print(f"已有一个实例在运行：{url}", flush=True)
            if args.open:
                webbrowser.open(url)
            return
        # 不是本程序，往后找空闲端口
        for p in range(args.port + 1, args.port + 21):
            u = f"http://127.0.0.1:{p}/"
            try:
                srv = _bind(p)
                url = u
                print(f"端口 {args.port} 被占用，改用 {p}", flush=True)
                break
            except OSError:
                continue
        if srv is None:
            print(f"启动失败：{args.port}–{args.port + 20} 全部被占用", flush=True)
            print(f"原错误：{e}", flush=True)
            return

    threading.Thread(target=reader_loop, daemon=True).start()
    print(f"UI: {url}", flush=True)
    print(f"配置: {CFG_PATH}", flush=True)
    print("Ctrl-C 退出", flush=True)
    if args.open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
