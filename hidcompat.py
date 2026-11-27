"""HID 后端选择器。

macOS / Linux 用 hidapi（有现成 wheel）。
Windows 优先 hidapi；缺失时自动退回纯 ctypes 实现（无需编译器）。
"""
import sys

if sys.platform == "win32":
    try:
        import hid as _h
        enumerate = _h.enumerate
        device = _h.device
        backend = "hidapi"
    except Exception:
        from hid_win import enumerate, device
        backend = "ctypes-win"
else:
    import hid as _h
    enumerate = _h.enumerate
    device = _h.device
    backend = "hidapi"


def open_errors():
    """Windows ctypes 后端：最近一次枚举中打开失败的 (errno, path) 列表。"""
    if sys.platform == "win32" and backend == "ctypes-win":
        try:
            from hid_win import last_open_errors
            return list(last_open_errors)
        except Exception:
            return []
    return []
