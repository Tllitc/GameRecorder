"""视频采集模块 - 基于 dxcam + ffmpeg 管道编码"""

import subprocess
import threading
import time
import queue
from pathlib import Path

import cv2
import dxcam
import numpy as np

from . import config


class VideoCapture:
    """使用 dxcam 抓屏，通过管道送给 ffmpeg 编码为 H.264 MKV"""

    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.output_path = output_dir / config.FILE_VIDEO
        self.camera = None
        self._process: subprocess.Popen | None = None
        self._running = False
        self._thread: threading.Thread | None = None
        self._start_timestamp: float = 0.0
        self._frame_queue = queue.Queue(maxsize=300)
        self._fps_samples: list[float] = []
        self._frame_index = 0
        self._start_perf: float = 0.0
        self._lock = threading.Lock()

    @property
    def frame_index(self) -> int:
        with self._lock:
            return self._frame_index

    @property
    def fps_samples(self) -> list[float]:
        with self._lock:
            return list(self._fps_samples)

    def start(self) -> float:
        """启动视频采集，返回视频起始的绝对时间戳"""
        if self._running:
            return self._start_timestamp

        self.camera = dxcam.create(output_idx=0, output_color="BGR")
        if self.camera is None:
            raise RuntimeError("无法创建 dxcam 采集器，请检查显卡驱动与 DirectX 环境")

        cmd = [
            config.FFMPEG_PATH,
            "-f", "rawvideo",
            "-pix_fmt", "bgr24",
            "-s", f"{config.VIDEO_WIDTH}x{config.VIDEO_HEIGHT}",
            "-r", str(config.VIDEO_FPS),
            "-i", "-",
            "-c:v", config.VIDEO_CODEC,
            "-preset", config.VIDEO_PRESET,
            "-crf", config.VIDEO_CRF,
            "-pix_fmt", config.VIDEO_PIX_FMT,
            "-y",
            str(self.output_path),
        ]
        self._process = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        self._running = True
        self._start_timestamp = time.time()
        self._start_perf = time.perf_counter()
        self._frame_index = 0
        self._fps_samples.clear()

        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()

        return self._start_timestamp

    def stop(self):
        """停止视频采集"""
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=5.0)

        if self._process is not None and self._process.stdin is not None:
            try:
                self._process.stdin.close()
            except Exception:
                pass
            try:
                self._process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()

        if self.camera is not None:
            try:
                del self.camera
            except Exception:
                pass
            self.camera = None

    def _capture_loop(self):
        """抓屏主循环 - 墙钟 slot 驱动，保证严格 60fps 输出"""
        target_interval = 1.0 / config.VIDEO_FPS
        next_slot_time = time.perf_counter()
        last_frame_data: np.ndarray | None = None

        while self._running:
            # 获取最新帧
            frame = self.camera.grab()
            now = time.perf_counter()

            if frame is not None:
                if frame.shape[1] != config.VIDEO_WIDTH or frame.shape[0] != config.VIDEO_HEIGHT:
                    frame = cv2.resize(frame, (config.VIDEO_WIDTH, config.VIDEO_HEIGHT))
                last_frame_data = frame.copy()
            elif last_frame_data is None:
                # 还没有任何有效帧，跳过
                time.sleep(0.001)
                continue

            # 对每个已过去的 1/60s slot，输出一帧到 ffmpeg
            while next_slot_time <= now and self._running:
                if last_frame_data is not None:
                    if self._process and self._process.stdin:
                        try:
                            self._process.stdin.write(last_frame_data.tobytes())
                        except BrokenPipeError:
                            self._running = False
                            break

                    frame_timestamp = self._start_timestamp + (next_slot_time - self._start_perf)

                    with self._lock:
                        self._frame_index += 1
                        self._fps_samples.append(config.VIDEO_FPS)

                    try:
                        self._frame_queue.put_nowait(
                            (self._frame_index, frame_timestamp, target_interval)
                        )
                    except queue.Full:
                        pass

                next_slot_time += target_interval

            # 等待下一个 slot
            wait = next_slot_time - time.perf_counter()
            if wait > 0.001:
                time.sleep(min(wait - 0.001, target_interval * 0.5))

    def get_frame_events(self) -> list[tuple[int, float, float]]:
        """消费帧队列中积累的帧元数据，返回 [(frame_idx, timestamp, delta), ...]"""
        events = []
        while not self._frame_queue.empty():
            try:
                events.append(self._frame_queue.get_nowait())
            except queue.Empty:
                break
        return events
