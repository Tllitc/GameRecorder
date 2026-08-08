# 游戏视频与操作录制工具

一个 Windows 平台下的游戏视频与键鼠操作录制工具，支持 1080p@60fps H.264 视频采集，同时记录毫秒级对齐的键盘/鼠标输入数据。

## 功能特性

- **视频录制**：1920×1080@60fps，H.264 编码 (MKV)，基于 D3D 屏幕复制 (dxcam) + ffmpeg 管道编码
- **键盘记录**：全局键盘钩子，记录 key_down / key_up 事件，含 key_code 和 key_name
- **鼠标记录**：同时记录 OS 光标绝对坐标 + Raw Input 相对位移 (delta)
- **毫秒级时间戳**：所有事件使用绝对时间戳打标，精度 ≤ 1ms
- **逐帧对齐**：主数据文件按帧组织，每帧包含该时间窗口内的所有输入事件
- **全局快捷键**：Alt + Q 开始录制，Alt + S 停止录制
- **灵活输出**：支持源码运行和 PyInstaller 单文件 exe 打包

## 输出数据

每次录制生成一个 session 目录（`session_001`、`session_002`…），结构如下：

```
output/
└── session_001/
    ├── video.mkv                    # 录制视频 (H.264, 1080p@60fps)
    ├── video-km-frames.json         # 逐帧对齐的键鼠事件（主数据文件）
    ├── macroEvents.jsonl            # 键盘 + 鼠标相对位移事件流（打平格式）
    ├── mouseMoveByMacroEvents.jsonl # 鼠标相对位移事件（从 macroEvents 过滤）
    ├── mouseMoveToMacroEvents.jsonl # 鼠标绝对坐标事件
    ├── fps.jsonl                    # 逐帧 FPS 记录
    ├── videoStartTime.txt           # 视频起始绝对时间戳
    ├── systemInfo.json              # 录制元信息（分辨率、帧率等）
    └── pc.json                      # 采集机硬件信息（WMI + DxDiag）
```

## 快速开始

### 源码运行

1. **安装依赖**

   ```bash
   pip install -r requirements.txt
   ```

2. **放置 ffmpeg**

   将 `ffmpeg.exe` 放入 `recorder/` 目录下。

3. **启动**

   ```bash
   python run.py
   ```

### 单文件 EXE

编译好的 `游戏录制工具.exe` 可直接运行，无需安装 Python 环境。输出目录自动生成在 exe 同目录的 `output/` 下。

## 快捷键

| 快捷键 | 功能 |
|--------|------|
| Alt + Q | 开始录制 |
| Alt + S | 停止录制 |

## 项目结构

```
.
├── run.py                 # 启动入口
├── requirements.txt       # Python 依赖
├── recorder/
│   ├── __init__.py        # 包入口
│   ├── config.py          # 配置常量
│   ├── video_capture.py   # 视频采集（dxcam + ffmpeg 管道）
│   ├── input_capture.py   # 输入采集（键盘/鼠标/Raw Input）
│   ├── data_writer.py     # 数据写入（逐帧 JSON + JSONL）
│   ├── system_info.py     # 系统与硬件信息采集
│   └── main.py            # 主协调器（快捷键 + 录制状态机）
└── dist/
    └── 游戏录制工具.exe    # PyInstaller 打包的单文件
```

## 技术栈

- **视频采集**：[dxcam](https://github.com/ra1nty/DXcam) (D3D 屏幕复制)
- **视频编码**：ffmpeg H.264 (`libx264`, `ultrafast` preset)
- **输入捕获**：[pynput](https://github.com/moses-palmer/pynput) + Windows Raw Input API
- **系统信息**：WMI + DxDiag
- **打包**：[PyInstaller](https://pyinstaller.org/)

## 打包

```bash
pip install pyinstaller
python -m PyInstaller --onefile --console --name "游戏录制工具" \
  --add-binary "recorder/ffmpeg.exe;." \
  --hidden-import=pynput.keyboard._win32 \
  --hidden-import=pynput.mouse._win32 \
  --hidden-import=win32com --hidden-import=win32com.client \
  --hidden-import=wmi --hidden-import=cv2 --hidden-import=dxcam --hidden-import=numpy \
  run.py
```

生成的文件位于 `dist/游戏录制工具.exe`。

## 许可证

MIT
