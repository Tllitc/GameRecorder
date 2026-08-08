"""数据写入模块 - 生成所有 JSON / JSONL 输出文件"""

import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .input_capture import (
    KeyEvent, MouseButtonEvent, MouseMoveByEvent, MouseMoveToEvent,
)


class DataWriter:
    """管理所有输出文件的写入"""

    def __init__(self, output_dir: Path, video_start_timestamp: float):
        self.output_dir = output_dir
        self._video_start_ts = video_start_timestamp
        self._absolute_start = time.time()  # 录制开始时的本地绝对时间

        # 帧数据累积
        self._frames: list[dict] = []

        # macroEvents 累积
        self._macro_events: list[dict] = []

        # FPS 记录
        self._fps_records: list[dict] = []

        # 写入锁
        self._macro_lock = threading.Lock()

    def add_frame(self, frame_index: int, frame_timestamp: float,
                  key_events: list[KeyEvent],
                  mouse_button_events: list[MouseButtonEvent],
                  mouse_move_by_events: list[MouseMoveByEvent],
                  mouse_absolute: MouseMoveToEvent | None):
        """添加一帧的完整数据"""
        time_since_start_ms = (frame_timestamp - self._video_start_ts) * 1000.0

        # 该帧时间窗口内的所有事件都已在 input_capture 的时间范围内
        frame_data = {
            "frame_index": frame_index,
            "timestamp": frame_timestamp,
            "time_since_start_ms": round(time_since_start_ms, 3),
            "key_events": [
                {
                    "event_type": e.event_type,
                    "key_code": e.key_code,
                    "key_name": e.key_name,
                    "timestamp": e.timestamp,
                    "time_since_start_ms": round((e.timestamp - self._video_start_ts) * 1000.0, 3),
                }
                for e in key_events
            ],
            "mouse_button_events": [
                {
                    "event_type": e.event_type,
                    "button": e.button,
                    "x": e.x, "y": e.y,
                    "timestamp": e.timestamp,
                    "time_since_start_ms": round((e.timestamp - self._video_start_ts) * 1000.0, 3),
                }
                for e in mouse_button_events
            ],
            "mouse_move_by_events": [
                {
                    "dx": e.dx, "dy": e.dy,
                    "timestamp": e.timestamp,
                    "time_since_start_ms": round((e.timestamp - self._video_start_ts) * 1000.0, 3),
                }
                for e in mouse_move_by_events
            ],
            "mouse_absolute": {
                "x": mouse_absolute.x,
                "y": mouse_absolute.y,
                "timestamp": mouse_absolute.timestamp,
                "time_since_start_ms": round((mouse_absolute.timestamp - self._video_start_ts) * 1000.0, 3),
            } if mouse_absolute else None,
        }
        self._frames.append(frame_data)

        # 同时追加到 macroEvents
        with self._macro_lock:
            self._append_macro_events(key_events, mouse_button_events, mouse_move_by_events)

    def add_fps_record(self, frame_index: int, frame_timestamp: float, fps: float):
        """记录逐帧 FPS"""
        self._fps_records.append({
            "frame_index": frame_index,
            "timestamp": frame_timestamp,
            "fps": round(fps, 3),
        })

    def _append_macro_events(self, key_events, mouse_button_events, mouse_move_by_events):
        for e in key_events:
            self._macro_events.append({
                "type": e.event_type,
                "timestamp": e.timestamp,
                "time_since_start_ms": round((e.timestamp - self._video_start_ts) * 1000.0, 3),
                "key_code": e.key_code,
                "key_name": e.key_name,
            })
        for e in mouse_button_events:
            self._macro_events.append({
                "type": e.event_type,
                "timestamp": e.timestamp,
                "time_since_start_ms": round((e.timestamp - self._video_start_ts) * 1000.0, 3),
                "button": e.button,
            })
        for e in mouse_move_by_events:
            self._macro_events.append({
                "type": "mouse_move_by",
                "timestamp": e.timestamp,
                "time_since_start_ms": round((e.timestamp - self._video_start_ts) * 1000.0, 3),
                "dx": e.dx,
                "dy": e.dy,
            })

    def write_all(self):
        """将所有累积数据写入磁盘"""
        # video-km-frames.json
        frames_path = self.output_dir / config.FILE_FRAMES
        with open(frames_path, "w", encoding="utf-8") as f:
            json.dump(self._frames, f, ensure_ascii=False, indent=2)

        # macroEvents.jsonl
        macro_path = self.output_dir / config.FILE_MACRO
        with open(macro_path, "w", encoding="utf-8") as f:
            for e in self._macro_events:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")

        # mouseMoveByMacroEvents.jsonl
        mouse_by_path = self.output_dir / config.FILE_MOUSE_BY
        with open(mouse_by_path, "w", encoding="utf-8") as f:
            for e in self._macro_events:
                if e["type"] == "mouse_move_by":
                    f.write(json.dumps(e, ensure_ascii=False) + "\n")

        # mouseMoveToMacroEvents.jsonl - 从帧数据中提取
        mouse_to_path = self.output_dir / config.FILE_MOUSE_TO
        with open(mouse_to_path, "w", encoding="utf-8") as f:
            for frame in self._frames:
                ma = frame.get("mouse_absolute")
                if ma:
                    f.write(json.dumps(ma, ensure_ascii=False) + "\n")

        # fps.jsonl
        fps_path = self.output_dir / config.FILE_FPS
        with open(fps_path, "w", encoding="utf-8") as f:
            for rec in self._fps_records:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
