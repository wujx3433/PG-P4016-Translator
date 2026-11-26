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
