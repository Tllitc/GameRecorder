"""游戏视频与操作录制工具 - 启动脚本

直接双击运行或命令行运行:
    python run.py
"""

import sys
import os

# 确保项目根目录在 sys.path 中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from recorder.main import main

if __name__ == "__main__":
    main()
