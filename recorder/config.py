"""录制工具配置常量"""

import os
import sys


def _get_base_dir() -> str:
    """获取资源根目录，兼容 PyInstaller 打包"""
    if getattr(sys, 'frozen', False):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def _get_output_root() -> str:
    """获取输出根目录。打包后为 exe 所在目录下的 output，开发时为项目根目录下的 output"""
    if getattr(sys, 'frozen', False):
        return os.path.join(os.path.dirname(sys.executable), "output")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "output")


# ffmpeg 路径
FFMPEG_PATH = os.path.join(_get_base_dir(), "ffmpeg.exe")

# 视频配置
VIDEO_WIDTH = 1920
VIDEO_HEIGHT = 1080
VIDEO_FPS = 60
VIDEO_CODEC = "libx264"
VIDEO_PRESET = "ultrafast"
VIDEO_CRF = "18"
VIDEO_FORMAT = "mkv"
VIDEO_PIX_FMT = "yuv420p"

# 快捷键
HOTKEY_START = "<alt>+q"
HOTKEY_STOP = "<alt>+s"

# 输出目录
OUTPUT_ROOT = _get_output_root()

# 数据文件名
FILE_VIDEO = "video.mkv"
FILE_FRAMES = "video-km-frames.json"
FILE_MACRO = "macroEvents.jsonl"
FILE_MOUSE_BY = "mouseMoveByMacroEvents.jsonl"
FILE_MOUSE_TO = "mouseMoveToMacroEvents.jsonl"
FILE_FPS = "fps.jsonl"
FILE_VIDEO_START_TIME = "videoStartTime.txt"
FILE_SYSTEM_INFO = "systemInfo.json"
FILE_PC_INFO = "pc.json"

# 绝对时间戳格式
TIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%f"
