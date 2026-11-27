# PG-P4016 Translator

把 **ipega PG-P4016（初音未来 Project DIVA 街机风格手台）** 的按键翻译成键盘事件或虚拟 Xbox 手柄，带网页配置界面，支持 macOS 与 Windows。

[产品官方主页](https://www.ipega.com.cn/ps4ps3peijian/68-468.html)

[Product Official Page](https://ipega.hk/ps3ps4series/76-488.html)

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

一台 PS4 控制器，用于游玩 Project DIVA 系列游戏。

本控制器在计算机上伪装成 `Wire PS4 Controller`（VID:PID `2563:0119`）。

它本身没有官方配置软件，也没有可用的改键通道。这个项目绕开固件，在**用户态**读 HID 报文并重新翻译输出：

```
手台 ──USB HID──> 本程序 ──┬──> 键盘事件
                          └──> 虚拟 Xbox 手柄（XInput，仅 Windows）
```

- 不用改固件，不用驱动（键盘模式）
- 配置在网页里点，实时看到手台的按键/摇杆/触摸板状态
- 换台电脑只要拷这个目录

### 与 Steam Input 的关系

本设备在系统中以 DS4 兼容 HID 的身份枚举（`2563:0119`，Report ID `0x01`，DS4 报文布局），Steam 客户端会将其识别为 PlayStation 手柄并纳入 Steam Input 的管辖范围。具体走哪条翻译路径，取决于游戏自身的输入实现：

| 游戏的输入实现 | Steam 的处理方式 | 与本工具的关系 |
|---|---|---|
| Steam Input API（`ISteamInput`，配合 IGA / VDF 动作集） | 物理输入在 Steam 内部被翻译为 abstraction 层的 action，游戏接触不到原始设备 | 设备原生可用，无需本工具 |
| XInput / DirectInput / RawInput / Windows.Gaming.Input | Windows 上由 Steam Overlay（安装目录下的 `GameOverlayRenderer64.dll`）hook 上述 API，并注入一个模拟 Xbox 手柄（Valve VID `0x28DE`）；macOS / Linux 上由驱动提供模拟设备 | 游戏看到的是虚拟手柄，物理设备已被 Steam 接管 |
| 仅键盘 | Steam Input 的 Mouse & Keyboard Emulation | Steam 直接合成键鼠事件，与本工具的注入层同源 |

技术附注：Steam Input 的服务端逻辑位于 Steam 客户端（`steamclient64.dll`）内部，游戏侧通过 `steam_api64.dll` 导出的 `ISteamInput` 接口访问（早期版本为 `ISteamController`），按键语义由随游戏分发的 IGA（In-Game Actions）文件与 VDF 布局描述；不使用该接口的游戏，则由 Overlay 在 API 层做 hook 与注入。这也是同一台设备在不同游戏里可能分别表现为「原生 PlayStation 手柄」与「虚拟 Xbox 手柄」的原因。

> ‼️ **在 Steam 中游玩时不要启用本工具。** Steam Input 一旦接管物理设备，本工具将无法再次枚举该设备。
>
> 原因在于 Steam 以独占共享模式（`dwShareMode = 0`）打开该 HID 接口，其他进程的 `CreateFileW` 会收到 `ERROR_SHARING_VIOLATION (32)`。本工具会捕获该错误码，并在界面顶部给出明确提示。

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

第一步先克隆本仓库到本地：

```shell
git clone https://github.com/wujx3433/PG-P4016-Translator
```

随后进入仓库文件夹：

```shell
cd PG-P4016-Translator
```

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

### 设备被占用

界面顶部出现红色横幅、提示「设备被其他程序独占」时，说明有别的进程以独占模式打开了这个 HID 接口。常见占用者：

| 进程 / 软件 | 说明 |
|---|---|
| Steam（Steam Input / PlayStation 控制器支持） | 接管后会主动隐藏物理设备，避免与虚拟手柄重复 |
| DS4Windows（Hide DS4 Controller） | 同上，通过独占模式把设备从游戏枚举中藏起来 |
| HidHide | 白名单式隐藏，需要在配置里放行本工具 |
| 本工具自身 | 同一时间只允许一个实例 |

错误码映射如下：

| 界面提示 | 底层错误 | 含义与处理 |
|---|---|---|
| 设备被其他程序独占 | `ERROR_SHARING_VIOLATION (32)` / macOS IOKit seize | 其他进程独占打开，关掉对应软件后重试 |
| 打开设备被拒绝 | `ERROR_ACCESS_DENIED (5)` | 权限不足，尝试以管理员身份运行 |
| 设备存在但打开失败 | 其他错误码 | 驱动或线材问题，运行 `diag.py` 查看细节 |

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

- 同一时间只能运行一个实例（HID 接口独占；被其他软件占用时界面会给出具体原因）
- 键盘模式注入的是合成事件，极少数游戏会过滤；对这类游戏请用 XInput 模式
- 与 Steam Input 同时启用会发生输入叠加，详见上文「与 Steam Input 的关系」
- 延迟下限由设备决定：250 Hz ≈ 4 ms，软件层无法改善
- 设备固件无公开文档，模式为编译期固定，无法硬件层面上切换到 Xbox/Switch 模式

## 许可

[MIT](LICENSE)

## 更新记录

- 2026-11-27：新增设备占用检测。把 `ERROR_SHARING_VIOLATION (32)`、`ERROR_ACCESS_DENIED (5)` 与 macOS 的 IOKit 独占失败映射为界面上的明确提示，取代原来一律显示「未连接」的行为。
