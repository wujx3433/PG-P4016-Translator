#!/usr/bin/env python3
"""XInput 输出后端（仅 Windows）。

依赖：
  1. ViGEmBus 驱动（https://github.com/nefarius/ViGEmBus/releases）
  2. pip install vgamepad

面键（□ × ○ △）可配置：预设 xbox / switch / ps，或逐键自定义。
"""
import sys

# 面键默认：Xbox 位置映射
FACE_DEFAULT = {1: "X", 2: "A", 3: "B", 4: "Y"}

# 预设
FACE_PRESETS = {
    "xbox":   {1: "X", 2: "A", 3: "B", 4: "Y"},   # □=X ×=A ○=B △=Y（位置对应）
    "switch": {1: "Y", 2: "B", 3: "A", 4: "X"},   # Switch Pro 位置（A/B、X/Y 互换）
    "ps":     {1: "X", 2: "B", 3: "A", 4: "Y"},   # PS 语义：○=确认→A，×=取消→B
}

# 非面键按钮
BTN_MAP = {
    5: "LEFT_SHOULDER",
    6: "RIGHT_SHOULDER",
    9: "BACK",
    10: "START",
    13: "GUIDE",
}

HAT_MAP = {0: "DPAD_UP", 2: "DPAD_RIGHT", 4: "DPAD_DOWN", 6: "DPAD_LEFT"}
HAT_DIAG = {1: [0, 2], 3: [2, 4], 5: [4, 6], 7: [6, 0]}


def axis_to_stick(v):
    """0..255 → -32768..32767（128 为中位）"""
    return max(-32768, min(32767, (v - 128) * 256))


class XInputOutput:
    def __init__(self):
        if sys.platform != "win32":
            raise RuntimeError("XInput 输出仅支持 Windows")
        import vgamepad as vg
        self.vg = vg
        self.pad = vg.VX360Gamepad()
        self.face = dict(FACE_DEFAULT)

    def set_face(self, face):
        """face: {"1":"X","2":"A",...} → 只接受 A/B/X/Y"""
        if not face:
            self.face = dict(FACE_DEFAULT)
            return
        out = {}
        for k, v in face.items():
            try:
                bit = int(k)
                name = str(v).upper()
                if bit in (1, 2, 3, 4) and name in ("A", "B", "X", "Y"):
                    out[bit] = name
            except Exception:
                continue
        self.face = {**FACE_DEFAULT, **out}

    def _press(self, short):
        self.pad.press_button(button=getattr(self.vg.XUSB_BUTTON,
                                              "XUSB_GAMEPAD_" + short))

    def apply(self, st):
        pad = self.pad
        pad.reset()

        for bit in st.get("bits", []):
            if bit in (1, 2, 3, 4):
                self._press(self.face.get(bit, FACE_DEFAULT[bit]))
            else:
                name = BTN_MAP.get(bit)
                if name:
                    self._press(name)

        hat = st.get("hat", 8)
        dirs = HAT_DIAG.get(hat, [hat] if hat in HAT_MAP else [])
        for d in dirs:
            name = HAT_MAP.get(d)
            if name:
                self._press(name)

        ax = st.get("axes", {})
        pad.left_joystick(x_value=axis_to_stick(ax.get("X", 128)),
                          y_value=axis_to_stick(ax.get("Y", 128)))
        pad.right_joystick(x_value=axis_to_stick(ax.get("Z", 128)),
                           y_value=axis_to_stick(ax.get("Rz", 128)))

        pad.left_trigger(value=int(st.get("rx", 0)))
        pad.right_trigger(value=int(st.get("ry", 0)))

        pad.update()

    def release(self):
        try:
            self.pad.reset()
            self.pad.update()
        except Exception:
            pass
