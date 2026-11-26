#!/usr/bin/env python3
"""PG-P4016 Windows 诊断工具 v2。

逐接口、逐步骤记录 SetupDi / CreateFileW 的返回值和 GetLastError。
输出：同目录下「诊断日志.txt」。
"""
import ctypes
import datetime
import os
import platform
import subprocess
import sys
import traceback
from ctypes import wintypes as w

VID_TARGET, PID_TARGET = 0x2563, 0x0119
LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "诊断日志.txt")
_fh = open(LOG_PATH, "w", encoding="utf-8", errors="replace")


def log(msg=""):
    try:
        print(msg)
    except Exception:
        pass
    _fh.write(str(msg) + "\n")
    _fh.flush()


def step(name):
    log()
    log("=" * 64)
    log("[STEP] " + name)
    log("=" * 64)


def main():
    log("PG-P4016 诊断日志 v2")
    log("时间: " + datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log("日志: " + LOG_PATH)

    step("1. 环境")
    log("platform : " + platform.platform())
    log("python   : " + sys.version.replace("\n", " "))
    log("exe      : " + sys.executable)
    log("admin?   : " + ("yes" if _is_admin() else "no"))

    step("2. 后端")
    hidapi_ok = False
    try:
        import hid
        hidapi_ok = True
        log("hidapi   : OK")
    except Exception as e:
        log("hidapi   : 不可用 " + repr(e))
    hidwin_ok = False
    try:
        import hid_win
        hidwin_ok = True
        log("hid_win  : OK")
    except Exception as e:
        log("hid_win  : 不可用 " + repr(e))

    if hidwin_ok:
        step("3. hid_win.enumerate()")
        try:
            devs = hid_win.enumerate()
            log("返回 %d 个设备" % len(devs))
            for i, d in enumerate(devs):
                log("  [%02d] %04X:%04X usage=0x%04X/0x%04X %s" % (
                    i, d["vendor_id"], d["product_id"], d["usage_page"], d["usage"],
                    d.get("product_string", "")))
        except Exception:
            log("异常:\n" + traceback.format_exc())

        step("4. 手工逐接口走一遍（关键）")
        try:
            _raw_walk()
        except Exception:
            log("异常:\n" + traceback.format_exc())

    step("5. Windows PnP 视角")
    try:
        ps = ("Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like '*VID_2563*' } | "
              "Select-Object Status,Class,FriendlyName,InstanceId | Format-List")
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           capture_output=True, text=True, timeout=40, errors="replace")
        log((r.stdout or "").strip() or "(空)")
    except Exception:
        log("查询失败:\n" + traceback.format_exc())

    step("6. 结论")
    log("把本文件发回即可。")


def _is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _raw_walk():
    import hid_win as hw
    k32, sp = hw.kernel32, hw.setupapi
    g = hw._guid()
    log("HID GUID: {%08X-%04X-%04X}" % (g.Data1, g.Data2, g.Data3))

    hdev = sp.SetupDiGetClassDevsW(ctypes.byref(g), None, None,
                                   hw.DIGCF_PRESENT | hw.DIGCF_DEVICEINTERFACE)
    log("ClassDevs handle = %r   lastError=%d" % (hdev, k32.GetLastError()))
    if hdev in (None, hw.INVALID_HANDLE_VALUE):
        log("!! 拿不到设备信息集，直接返回")
        return

    total = 0
    try:
        for i in range(128):
            did = hw.SP_DEVICE_INTERFACE_DATA()
            did.cbSize = ctypes.sizeof(did)
            ok = sp.SetupDiEnumDeviceInterfaces(hdev, None, ctypes.byref(g), i, ctypes.byref(did))
            if not ok:
                if i == 0:
                    log("!! 第 0 个接口枚举失败 lastError=%d" % k32.GetLastError())
                break
            total += 1

            size = w.DWORD()
            r1 = sp.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(did), None, 0,
                                                     ctypes.byref(size), None)
            _e = k32.GetLastError()
            log("[%02d] 取长度 ret=%s size=%d err=%d%s" % (
                i, bool(r1), size.value, _e,
                "  (122=ERROR_INSUFFICIENT_BUFFER，正常)" if _e == 122 else ""))
            if not size.value:
                continue

            buf = ctypes.create_string_buffer(size.value)
            ctypes.memmove(buf, ctypes.byref(w.DWORD(8 if hw.IS64 else 6)), 4)
            r2 = sp.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(did), buf,
                                                     size.value, ctypes.byref(size), None)
            log("[%02d] 取路径 ret=%s err=%d" % (i, bool(r2), k32.GetLastError()))
            if not r2:
                continue

            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            log("      path = %s" % path)

            for access, label in ((0, "query"), (hw.GENERIC_READ, "read"),
                                  (hw.GENERIC_READ | hw.GENERIC_WRITE, "rw")):
                h = k32.CreateFileW(path, access, 3, None, 3, 0, None)
                err = k32.GetLastError()
                valid = h is not None and h != hw.INVALID_HANDLE_VALUE
                log("      CreateFile(%-5s) ok=%s err=%d" % (label, valid, err))
                if not valid:
                    continue
                try:
                    attrs = hw.HIDD_ATTRIBUTES()
                    attrs.Size = ctypes.sizeof(attrs)
                    hw.hid.HidD_GetAttributes(h, ctypes.byref(attrs))
                    log("        attr = %04X:%04X" % (attrs.VendorID, attrs.ProductID))
                    caps = hw._caps(h)
                    if caps:
                        log("        usage = 0x%04X/0x%04X  in=%d out=%d feat=%d" % (
                            caps.UsagePage, caps.Usage,
                            caps.InputReportByteLength, caps.OutputReportByteLength,
                            caps.FeatureReportByteLength))
                    else:
                        log("        HidP_GetCaps 失败 err=%d" % k32.GetLastError())
                finally:
                    k32.CloseHandle(h)
    finally:
        sp.SetupDiDestroyDeviceInfoList(hdev)
    log("接口总数 = %d" % total)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log("顶层异常:\n" + traceback.format_exc())
    finally:
        _fh.close()
        try:
            input("\n按回车键关闭……")
        except Exception:
            pass
