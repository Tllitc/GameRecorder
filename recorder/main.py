"""游戏视频与操作录制工具 - 主入口

启动录制：Ctrl + Shift + R
停止录制：Ctrl + Shift + S
"""

import ctypes
import ctypes.wintypes
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from pynput import keyboard

from . import config
from .video_capture import VideoCapture
from .input_capture import InputCapture
from .data_writer import DataWriter
from .system_info import collect_system_info, update_system_info, collect_pc_info


class GameRecorder:
    """游戏录制主控制器"""

    def __init__(self):
        self._recording = False
        self._stop_event = threading.Event()

        self._video: VideoCapture | None = None
        self._input: InputCapture | None = None
        self._writer: DataWriter | None = None
        self._output_dir: Path | None = None
        self._main_thread: threading.Thread | None = None

        self._state_lock = threading.Lock()

    # ── 快捷键回调 ───────────────────────────────────────────────

    def _on_start(self):
        """Ctrl+Shift+R：启动录制"""
        with self._state_lock:
            if self._recording:
                print("[WARN] 已在录制中，请先停止")
                return
            self._recording = True

        # 创建输出目录
        base = Path(config.OUTPUT_ROOT)
        idx = 1
        while (base / f"session_{idx:03d}").exists():
            idx += 1
        self._output_dir = base / f"session_{idx:03d}"
        self._output_dir.mkdir(parents=True, exist_ok=True)

        print(f"\n{'='*50}")
        print(f"[REC] 开始录制 → {self._output_dir}")
        print(f"{'='*50}\n")

        # 写入系统信息
        collect_system_info(self._output_dir)
        threading.Thread(target=collect_pc_info, args=(self._output_dir,), daemon=True).start()

        # 启动输入采集
        self._input = InputCapture()
        self._input.start()

        # 启动视频采集
        self._video = VideoCapture(self._output_dir)
        video_start_ts = self._video.start()

        # 记录视频起始时间
        start_time_path = self._output_dir / config.FILE_VIDEO_START_TIME
        with open(start_time_path, "w", encoding="utf-8") as f:
            dt = datetime.fromtimestamp(video_start_ts, tz=timezone.utc)
            f.write(dt.strftime(config.TIME_FORMAT) + "\n")
            f.write(str(video_start_ts) + "\n")

        # 创建数据写入器
        self._writer = DataWriter(self._output_dir, video_start_ts)

        # 启动帧同步主循环
        self._stop_event.clear()
        self._main_thread = threading.Thread(target=self._sync_loop, daemon=True)
        self._main_thread.start()

    def _on_stop(self):
        """Ctrl+Shift+S：停止录制"""
        with self._state_lock:
            if not self._recording:
                print("[WARN] 当前没有活跃的录制")
                return
            self._recording = False

        print(f"\n{'='*50}")
        print("[STOP] 停止录制，正在写入数据...")
        print(f"{'='*50}\n")

        stop_ts = time.time()

        # 捕获视频起始时间戳（在 writer 被清空前）
        video_start_ts = self._writer._video_start_ts if self._writer else time.time()

        # 停止帧同步循环
        self._stop_event.set()
        if self._main_thread:
            self._main_thread.join(timeout=5.0)
            self._main_thread = None

        # 停止视频采集
        if self._video:
            self._video.stop()
            self._video = None

        # 停止输入采集
        if self._input:
            self._input.stop()
            self._input = None

        # 写入所有数据
        if self._writer:
            self._writer.write_all()
            self._writer = None

        # 更新 systemInfo 起止时间
        if self._output_dir:
            update_system_info(self._output_dir, video_start_ts, stop_ts)

        print(f"[DONE] 录制数据已保存到 {self._output_dir}\n")

    # ── 帧同步主循环 ─────────────────────────────────────────────

    def _sync_loop(self):
        """逐帧收集并对齐输入事件与视频帧"""
        frame_duration = 1.0 / config.VIDEO_FPS

        while not self._stop_event.is_set():
            if self._video is None or self._writer is None:
                time.sleep(0.001)
                continue

            # 获取帧元数据
            frame_events = self._video.get_frame_events()

            if not frame_events:
                time.sleep(1.0 / (config.VIDEO_FPS * 4))
                continue

            # 获取输入事件
            key_events = self._input.get_key_events() if self._input else []
            mouse_btn_events = self._input.get_mouse_button_events() if self._input else []
            mouse_move_by = self._input.get_mouse_move_by_events() if self._input else []
            mouse_absolute = self._input.create_mouse_move_to_event() if self._input else None

            # 对每个帧，写入该帧时间窗口内的事件
            for frame_idx, frame_ts, frame_delta in frame_events:
                self._writer.add_frame(
                    frame_index=frame_idx,
                    frame_timestamp=frame_ts,
                    key_events=key_events,
                    mouse_button_events=mouse_btn_events,
                    mouse_move_by_events=mouse_move_by,
                    mouse_absolute=mouse_absolute,
                )
                if frame_delta > 0:
                    self._writer.add_fps_record(frame_idx, frame_ts, 1.0 / frame_delta)

                # 同一批事件只归入第一个帧，后续帧清空
                key_events = []
                mouse_btn_events = []
                mouse_move_by = []

            time.sleep(frame_duration * 0.5)

    def run(self):
        """程序入口：注册全局快捷键并进入消息循环"""
        print("=" * 50)
        print("  游戏视频与操作录制工具")
        print(f"  启动录制: Alt + Q")
        print(f"  停止录制: Alt + S")
        print("=" * 50)

        # 在主线程创建 Raw Input 窗口
        InputCapture.init_raw_window()

        # 手动跟踪 Alt 键状态，避免 pynput HotKey.parse 对 Alt 的兼容问题
        self._alt_pressed = False
        self._hotkey_fired = False  # 防止重复触发

        def on_press(key):
            # 跟踪 Alt 状态
            if key in (keyboard.Key.alt, keyboard.Key.alt_l, keyboard.Key.alt_r):
                self._alt_pressed = True
                return

            if self._alt_pressed and not self._hotkey_fired:
                try:
                    char = key.char.lower() if hasattr(key, 'char') and key.char else None
                except Exception:
                    char = None

                if char == 'q':
                    self._hotkey_fired = True
                    self._on_start()
                elif char == 's':
                    self._hotkey_fired = True
                    self._on_stop()

        def on_release(key):
            if key in (keyboard.Key.alt, keyboard.Key.alt_l, keyboard.Key.alt_r):
                self._alt_pressed = False
                self._hotkey_fired = False

        listener = keyboard.Listener(on_press=on_press, on_release=on_release)
        listener.start()

        # Windows 消息循环（用于 Raw Input）
        try:
            msg = ctypes.wintypes.MSG()
            while listener.running:
                # 泵取 Windows 消息
                while ctypes.windll.user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    ctypes.windll.user32.TranslateMessage(ctypes.byref(msg))
                    ctypes.windll.user32.DispatchMessageW(ctypes.byref(msg))
                time.sleep(0.01)
        except KeyboardInterrupt:
            pass
        finally:
            listener.stop()
            if self._recording:
                self._on_stop()
            InputCapture.destroy_raw_window()
            print("\n[EXIT] 录制工具已退出")


def main():
    recorder = GameRecorder()
    recorder.run()


if __name__ == "__main__":
    main()
