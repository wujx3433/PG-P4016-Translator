#!/usr/bin/env python3
"""纯 ctypes 的 Windows HID 后端（不需要编译、不需要 hidapi）。

API 与 hidapi 保持一致：enumerate() / device().open_path() / read() / close()
"""
import ctypes
from ctypes import wintypes as w

IS64 = ctypes.sizeof(ctypes.c_void_p) == 8
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 1
FILE_SHARE_WRITE = 2
OPEN_EXISTING = 3
FILE_FLAG_OVERLAPPED = 0x40000000
DIGCF_PRESENT = 0x02
DIGCF_DEVICEINTERFACE = 0x10
ERROR_IO_PENDING = 997
WAIT_OBJECT_0 = 0
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class GUID(ctypes.Structure):
    _fields_ = [("Data1", w.DWORD), ("Data2", w.WORD), ("Data3", w.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("InterfaceClassGuid", GUID),
                ("Flags", w.DWORD), ("Reserved", ctypes.c_void_p)]


class SP_DEVICE_INTERFACE_DETAIL_DATA_W(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("DevicePath", w.WCHAR * 1)]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Size", w.ULONG), ("VendorID", w.USHORT),
                ("ProductID", w.USHORT), ("VersionNumber", w.USHORT)]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [("Usage", w.USHORT), ("UsagePage", w.USHORT),
                ("InputReportByteLength", w.USHORT),
                ("OutputReportByteLength", w.USHORT),
                ("FeatureReportByteLength", w.USHORT),
                ("Reserved", w.USHORT * 17),
                ("NumberLinkCollectionNodes", w.USHORT),
                ("NumberInputButtonCaps", w.USHORT),
                ("NumberInputValueCaps", w.USHORT),
                ("NumberInputDataIndices", w.USHORT),
                ("NumberOutputButtonCaps", w.USHORT),
                ("NumberOutputValueCaps", w.USHORT),
                ("NumberOutputDataIndices", w.USHORT),
                ("NumberFeatureButtonCaps", w.USHORT),
                ("NumberFeatureValueCaps", w.USHORT),
                ("NumberFeatureDataIndices", w.USHORT)]


class OVERLAPPED(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p),
                ("Offset", w.DWORD), ("OffsetHigh", w.DWORD), ("hEvent", w.HANDLE)]


hid = ctypes.WinDLL("hid.dll")
setupapi = ctypes.WinDLL("setupapi.dll")
kernel32 = ctypes.WinDLL("kernel32.dll")

hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(GUID)]
hid.HidD_GetAttributes.argtypes = [w.HANDLE, ctypes.POINTER(HIDD_ATTRIBUTES)]
hid.HidD_GetPreparsedData.argtypes = [w.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
hid.HidD_GetProductString.argtypes = [w.HANDLE, ctypes.c_wchar_p, w.ULONG]
hid.HidD_GetManufacturerString.argtypes = [w.HANDLE, ctypes.c_wchar_p, w.ULONG]
hid.HidD_GetSerialNumberString.argtypes = [w.HANDLE, ctypes.c_wchar_p, w.ULONG]
hid.HidD_GetFeature.argtypes = [w.HANDLE, ctypes.c_void_p, w.ULONG]
hid.HidD_SetFeature.argtypes = [w.HANDLE, ctypes.c_void_p, w.ULONG]

setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), w.LPCWSTR, w.HWND, w.DWORD]
setupapi.SetupDiGetClassDevsW.restype = w.HANDLE
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.POINTER(GUID), w.DWORD, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [w.HANDLE, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA), ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [w.HANDLE]

kernel32.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE]
kernel32.CreateFileW.restype = w.HANDLE
kernel32.CloseHandle.argtypes = [w.HANDLE]
kernel32.ReadFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.POINTER(OVERLAPPED)]
kernel32.WriteFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.POINTER(OVERLAPPED)]
kernel32.GetLastError.restype = w.DWORD
kernel32.CreateEventW.argtypes = [ctypes.c_void_p, w.BOOL, w.BOOL, w.LPCWSTR]
kernel32.CreateEventW.restype = w.HANDLE
kernel32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
kernel32.WaitForSingleObject.restype = w.DWORD
kernel32.GetOverlappedResult.argtypes = [w.HANDLE, ctypes.POINTER(OVERLAPPED),
                                         ctypes.POINTER(w.DWORD), w.BOOL]
kernel32.GetOverlappedResult.restype = w.BOOL
kernel32.CancelIo.argtypes = [w.HANDLE]
kernel32.CancelIo.restype = w.BOOL


def _guid():
    g = GUID()
    hid.HidD_GetHidGuid(ctypes.byref(g))
    return g


last_open_errors = []


def _open(info_path):
    """先要读写权限，失败退回只读（部分 HID 设备拒绝写）。"""
    last = 0
    for access in (GENERIC_READ | GENERIC_WRITE, GENERIC_READ):
        h = kernel32.CreateFileW(info_path, access,
                                 FILE_SHARE_READ | FILE_SHARE_WRITE, None,
                                 OPEN_EXISTING, FILE_FLAG_OVERLAPPED, None)
        if h is not None and h != INVALID_HANDLE_VALUE:
            return h
        last = kernel32.GetLastError()
    raise OSError(last, "CreateFileW 失败, lastError=%d" % last)


def _caps(h):
    pp = ctypes.c_void_p()
    if not hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
        return None
    c = HIDP_CAPS()
    ok = hid.HidP_GetCaps(pp, ctypes.byref(c))
    hid.HidD_FreePreparsedData(pp)
    return c if ok else None


def _string(fn, h):
    buf = ctypes.create_unicode_buffer(256)
    try:
        if fn(h, buf, 256):
            return buf.value
    except Exception:
        pass
    return ""


def enumerate(*args):
    """args 兼容 hidapi 的 (vid, pid) 过滤。"""
    filt = None
    if len(args) >= 2 and args[0] is not None and args[1] is not None:
        filt = (args[0], args[1])
    del last_open_errors[:]
    g = _guid()
    hdev = setupapi.SetupDiGetClassDevsW(ctypes.byref(g), None, None,
                                        DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if hdev == INVALID_HANDLE_VALUE:
        return []
    out = []
    try:
        i = 0
        while True:
            did = SP_DEVICE_INTERFACE_DATA()
            did.cbSize = ctypes.sizeof(did)
            if not setupapi.SetupDiEnumDeviceInterfaces(hdev, None, ctypes.byref(g), i, ctypes.byref(did)):
                break
            i += 1
            size = w.DWORD()
            setupapi.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(did), None, 0, ctypes.byref(size), None)
            if size.value == 0:
                continue
            buf = ctypes.create_string_buffer(size.value)
            cb = 8 if IS64 else 6
            ctypes.memmove(buf, ctypes.byref(w.DWORD(cb)), 4)
            if not setupapi.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(did), buf, size.value, ctypes.byref(size), None):
                continue
            # 注意：DevicePath 声明为 WCHAR[1]，直接取字段只会得到 1 个字符。
            # 真实路径从结构体偏移 4（cbSize 之后）开始，必须按宽字符串读。
            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            try:
                h = _open(path)
            except OSError as e:
                last_open_errors.append((getattr(e, "errno", 0) or 0, path))
                continue
            try:
                attrs = HIDD_ATTRIBUTES()
                attrs.Size = ctypes.sizeof(attrs)
                hid.HidD_GetAttributes(h, ctypes.byref(attrs))
                if filt and (attrs.VendorID, attrs.ProductID) != filt:
                    continue
                c = _caps(h)
                out.append({
                    "vendor_id": attrs.VendorID,
                    "product_id": attrs.ProductID,
                    "product_string": _string(hid.HidD_GetProductString, h),
                    "manufacturer_string": _string(hid.HidD_GetManufacturerString, h),
                    "serial_number": _string(hid.HidD_GetSerialNumberString, h),
                    "usage_page": c.UsagePage if c else 0,
                    "usage": c.Usage if c else 0,
                    "interface_number": -1,
                    "path": path,
                })
            finally:
                kernel32.CloseHandle(h)
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(hdev)
    return out


class device:
    def __init__(self):
        self._h = None
        self._caps = None

    def open(self, vid, pid):
        for d in enumerate(vid, pid):
            self.open_path(d["path"])
            return
        raise OSError("设备未找到")

    def open_path(self, path):
        self._h = _open(path)
        self._caps = _caps(self._h)

    def read(self, size, timeout_ms=None):
        if self._h is None:
            return []
        n = w.DWORD()
        ov = OVERLAPPED()
        ev = kernel32.CreateEventW(None, True, False, None)
        ov.hEvent = ev
        buf = ctypes.create_string_buffer(max(size, 65))
        ok = kernel32.ReadFile(self._h, buf, size, ctypes.byref(n), ctypes.byref(ov))
        try:
            if not ok:
                if kernel32.GetLastError() != ERROR_IO_PENDING:
                    return []
                r = kernel32.WaitForSingleObject(ev, int(timeout_ms or 1000))
                if r != WAIT_OBJECT_0:
                    kernel32.CancelIo(self._h)
                    return []
                if not kernel32.GetOverlappedResult(self._h, ctypes.byref(ov), ctypes.byref(n), False):
                    return []
            return list(buf.raw[:n.value])
        finally:
            kernel32.CloseHandle(ev)

    def get_feature_report(self, report_id, length):
        buf = ctypes.create_string_buffer(length)
        buf[0] = bytes([report_id])
        if not hid.HidD_GetFeature(self._h, buf, length):
            raise OSError("GetFeature 失败")
        return list(buf.raw[:length])

    def send_feature_report(self, data):
        b = bytes(data)
        buf = ctypes.create_string_buffer(b, len(b))
        if not hid.HidD_SetFeature(self._h, buf, len(b)):
            raise OSError("SetFeature 失败")
        return len(b)

    def get_product_string(self):
        return _string(hid.HidD_GetProductString, self._h)

    def get_manufacturer_string(self):
        return _string(hid.HidD_GetManufacturerString, self._h)

    def get_serial_number_string(self):
        return _string(hid.HidD_GetSerialNumberString, self._h)

    def close(self):
        if self._h:
            kernel32.CloseHandle(self._h)
            self._h = None
