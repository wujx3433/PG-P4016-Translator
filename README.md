# PG-P4016 Translator

把 **ipega PG-P4016（初音未来 Project DIVA 街机手台）** 的按键翻译成键盘事件或虚拟 Xbox 手柄，带网页配置界面，支持 macOS 与 Windows。

> ## ⚠️ 关于代码来源的声明
>
> **本项目代码由 AI 辅助生成。**
>
> - 代码主体（架构、实现、排错）在 AI 编程助手的协助下完成，人工参与需求定义、方向决策与实机验证。
> - **作者不对代码质量、正确性、稳定性、安全性做任何形式的保障。**
> - 已知的兼容性与边界条件仅在本 README 与 `docs/` 中尽力说明，不构成承诺。
> - 使用本软件造成的任何后果（包括但不限于设备异常、数据丢失、游戏账号问题）由使用者自行承担。
> - 本项目采用 MIT 许可证，按「现状」提供，不含任何明示或暗示的担保。

---

## 这是什么

一台山寨 PS4 手台，伪装成 `Wire PS4 Controller`（VID:PID `2563:0119`）。
它本身没有官方配置软件，也没有可用的改键通道。这个项目绕开固件，在**用户态**读 HID 报文并重新翻译输出：

```
手台 ──USB HID──> 本程序 ──┬──> 键盘事件
                          └──> 虚拟 Xbox 手柄（XInput，仅 Windows）
```

- 不用改固件，不用驱动（键盘模式）
- 配置在网页里点，实时看到手台的按键/摇杆/触摸板状态
- 换台电脑只要拷这个目录

## 功能

| 功能 | 说明 |
|---|---|
| 按键映射 | 4 个大键、十字键、L1/R1/L2/R2、share/options/HOME |
| 触摸板 | 1920×960 坐标，支持双指，可映射按压与左右分区 |
| 双摇杆 | 绝对位置阈值映射（NORMAL 档） |
| 滑条 | ARCADE 档按相对手势映射为脉冲键 |
| 键盘输出 | 跨平台，映射到任意键盘按键 |
| XInput 输出 | Windows，虚拟 Xbox 360 手柄，摇杆/扳机为真模拟量 |
| 面键预设 | Xbox / Switch Pro / PS 语义 三套，可逐键自定义 |
| 实时可视化 | 250 Hz 跟随显示当前输入状态 |

## 快速开始

### macOS

```bash
./run.command          # 双击也可以
```

首次运行会自动创建 `.venv` 并安装依赖（需要联网）。

**首次启用映射会要求授权**：系统设置 → 隐私与安全性 → 辅助功能 → 勾选「终端」。

### Windows

双击 `run.bat`，或在命令行执行：

```bat
run.bat
```

首次运行同样会自动建环境装依赖。**不需要 Visual Studio，也不需要编译**——Windows 上的 HID 读取走纯 ctypes 实现（`hid_win.py`）。

启动后浏览器会自动打开 <http://127.0.0.1:8777/>。

## 使用

1. 手台用主 USB 线插上（机身那个 Type-C 公头只有供电，没有数据线）
2. 点界面任意控件，按键盘上想绑的键
3. **点「启用映射」** —— 不点这个按钮，程序不会输出任何东西
4. 点「保存」写入配置

> **「启用映射」是全局开关。** 未启用时界面照样实时显示手台状态，但不会向系统发送任何按键。程序每次启动都默认关闭，需要手动开启（刻意的安全设计）。

### XInput 模式（仅 Windows）

需要先装 [ViGEmBus](https://github.com/nefarius/ViGEmBus/releases) 驱动（一次性），然后在界面右上角把「输出」切到 XInput。

面键映射提供三套预设：

| 预设 | 方框 □ | 叉 × | 圈 ○ | 三角 △ |
|---|---|---|---|---|
| Xbox（默认） | X | A | B | Y |
| Switch Pro | Y | B | A | X |
| PS 语义 | X | B | A | Y |

也可逐键自定义。扳机走模拟量（LT/RT），双摇杆直通，十字键走 D-Pad。

## 出问题时

双击 `diag.py` 所在目录的 `run.bat` 无法解决时，直接运行诊断脚本：

```bash
python diag.py        # 或 .venv/bin/python diag.py
```

会在同目录生成「诊断日志.txt」，里面有完整的枚举流程与错误码，提 issue 时请附上。

## 设备规格（实测）

| 项目 | 值 |
|---|---|
| USB 身份 | `2563:0119` Wire PS4 Controller（厂商串 QIXIONG，VID 属山湾 ShanWan） |
| Bootloader | `2F81:7209` ShanWan Update（按住 HOME 上电进入） |
| 主控 | SHAN WAN BM-947 |
| 报文率 | 250 Hz（约 4 ms 一帧） |
| 报文 | 64 字节，Report ID `0x01`，DS4 克隆布局 |
| 按键 | bit 1–4 方框/叉/圈/三角；5–8 L1/R1/L2/R2；9–10 share/options；13 HOME；14 触摸板按压 |
| 十字键 | 标准 hat（上 0 / 右 2 / 下 4 / 左 6 / 松手 8） |
| 扳机 | L2/R2 为模拟量，走 Rx/Ry 轴（0–255） |
| 触摸板 | 报文 35–42 字节，DS4 格式，1920×960，支持双指 |
| 滑条 | ARCADE=相对手势，NORMAL=绝对位置 |

更详细的分析见 [docs/device-notes.md](docs/device-notes.md)。

## 已知限制

- 同一时间只能运行一个实例（HID 接口独占）
- 键盘模式注入的是合成事件，极少数游戏会过滤；对这类游戏请用 XInput 模式
- 延迟下限由设备决定：250 Hz ≈ 4 ms，软件层无法改善
- 设备固件无公开文档，模式为编译期固定，无法切换到 Xbox/Switch 模式

## 许可

[MIT](LICENSE)

---

## English summary

A userspace translator for the ipega PG-P4016 Hatsune Miku Project DIVA arcade controller.
Reads raw HID reports (VID:PID `2563:0119`, 250 Hz, DS4-style report) and re-emits them as keyboard events, or as a virtual Xbox 360 pad via ViGEmBus on Windows.

```bash
./run.command     # macOS
run.bat           # Windows
```

Then open <http://127.0.0.1:8777/>.

**The code was produced with AI assistance. No warranty of any kind is provided —
use at your own risk.** Licensed under MIT, provided "as is".
