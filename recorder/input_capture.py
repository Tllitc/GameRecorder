"""输入采集模块 - 键盘/鼠标事件 + Raw Input 鼠标相对位移"""

import ctypes
import ctypes.wintypes
import threading
import time
from collections import deque
from dataclasses import dataclass, field

from pynput import keyboard, mouse

# ── Windows Raw Input API ──────────────────────────────────────────────

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

RIDEV_INPUTSINK = 0x00000100
RID_INPUT = 0x10000003
RIM_TYPEMOUSE = 0
WM_INPUT = 0x00FF

# RAWINPUTDEVICE
class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [
        ("usUsagePage", ctypes.wintypes.USHORT),
        ("usUsage", ctypes.wintypes.USHORT),
        ("dwFlags", ctypes.wintypes.DWORD),
        ("hwndTarget", ctypes.wintypes.HWND),
    ]

# WNDCLASSW (ctypes.wintypes 未内置)
WNDPROC = ctypes.WINFUNCTYPE(ctypes.wintypes.LPARAM, ctypes.wintypes.HWND, ctypes.wintypes.UINT, ctypes.wintypes.WPARAM, ctypes.wintypes.LPARAM)

class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", ctypes.wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", ctypes.wintypes.HANDLE),
        ("hIcon", ctypes.wintypes.HICON),
        ("hCursor", ctypes.wintypes.HCURSOR),
        ("hbrBackground", ctypes.wintypes.HBRUSH),
        ("lpszMenuName", ctypes.wintypes.LPCWSTR),
        ("lpszClassName", ctypes.wintypes.LPCWSTR),
    ]

# RAWINPUTHEADER
class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [
        ("dwType", ctypes.wintypes.DWORD),
        ("dwSize", ctypes.wintypes.DWORD),
        ("hDevice", ctypes.wintypes.HANDLE),
        ("wParam", ctypes.wintypes.WPARAM),
    ]

# RAWMOUSE
class RAWMOUSE(ctypes.Structure):
    class _union_USBUTTONS(ctypes.Union):
        class _struct(ctypes.Structure):
            _fields_ = [
                ("usButtonFlags", ctypes.wintypes.USHORT),
                ("usButtonData", ctypes.wintypes.USHORT),
            ]
        _fields_ = [
            ("ulButtons", ctypes.wintypes.ULONG),
            ("struct", _struct),
        ]

    _fields_ = [
        ("usFlags", ctypes.wintypes.USHORT),
        ("ulButtonsUnion", _union_USBUTTONS),
        ("ulRawButtons", ctypes.wintypes.ULONG),
        ("lLastX", ctypes.wintypes.LONG),
        ("lLastY", ctypes.wintypes.LONG),
        ("ulExtraInformation", ctypes.wintypes.ULONG),
    ]

# RAWINPUT
class RAWINPUT(ctypes.Structure):
    _fields_ = [
        ("header", RAWINPUTHEADER),
        ("mouse", RAWMOUSE),
    ]

# Set argtypes for correct 64-bit marshalling (must be after all struct definitions)
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.RegisterClassW.restype = ctypes.wintypes.ATOM
user32.CreateWindowExW.argtypes = [
    ctypes.wintypes.DWORD, ctypes.wintypes.LPCWSTR, ctypes.wintypes.LPCWSTR,
    ctypes.wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.wintypes.HWND, ctypes.wintypes.HMENU, ctypes.wintypes.HINSTANCE, ctypes.wintypes.LPVOID,
]
user32.CreateWindowExW.restype = ctypes.wintypes.HWND
user32.DefWindowProcW.argtypes = [ctypes.wintypes.HWND, ctypes.wintypes.UINT, ctypes.wintypes.WPARAM, ctypes.wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.wintypes.LPARAM
user32.DestroyWindow.argtypes = [ctypes.wintypes.HWND]
user32.DestroyWindow.restype = ctypes.wintypes.BOOL
user32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(RAWINPUTDEVICE), ctypes.wintypes.UINT, ctypes.wintypes.UINT]
user32.RegisterRawInputDevices.restype = ctypes.wintypes.BOOL
user32.GetRawInputData.argtypes = [ctypes.wintypes.HANDLE, ctypes.wintypes.UINT, ctypes.wintypes.LPVOID, ctypes.POINTER(ctypes.wintypes.UINT), ctypes.wintypes.UINT]
user32.GetRawInputData.restype = ctypes.wintypes.UINT


@dataclass
class KeyEvent:
    timestamp: float
    event_type: str          # "key_down" or "key_up"
    key_code: int
    key_name: str


@dataclass
class MouseButtonEvent:
    timestamp: float
    event_type: str          # "mouse_button_down" or "mouse_button_up"
    button: str
    x: int
    y: int


@dataclass
class MouseMoveByEvent:
    timestamp: float
    dx: int
    dy: int


@dataclass
class MouseMoveToEvent:
    timestamp: float
    x: int
    y: int


# ── 自定义窗口类用于接收 WM_INPUT ─────────────────────────────────────

class _RawInputWindow:
    """隐藏窗口，用于接收 Raw Input WM_INPUT 消息"""
    def __init__(self):
        self._hwnd = None
        self._mouse_moves: deque[MouseMoveByEvent] = deque()
        self._lock = threading.Lock()

    def create(self):
        wc = WNDCLASSW()
        wc.lpfnWndProc = _raw_input_wnd_proc
        wc.hInstance = kernel32.GetModuleHandleW(None)
        wc.lpszClassName = "RawInputRecorder"
        user32.RegisterClassW(ctypes.byref(wc))
        self._hwnd = user32.CreateWindowExW(
            0, "RawInputRecorder", "RawInputRecorder", 0, 0, 0, 0, 0, None, None, wc.hInstance, None
        )

        # 注册 Raw Input 设备（鼠标），使用 RIDEV_INPUTSINK 确保后台也能接收
        rid = RAWINPUTDEVICE()
        rid.usUsagePage = 0x01       # Generic Desktop
        rid.usUsage = 0x02          # Mouse
        rid.dwFlags = RIDEV_INPUTSINK
        rid.hwndTarget = self._hwnd
        if not user32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(rid)):
            raise RuntimeError("注册 Raw Input 设备失败")

    def destroy(self):
        if self._hwnd:
            user32.DestroyWindow(self._hwnd)
            self._hwnd = None

    def pump_messages(self):
        """泵取 Windows 消息队列"""
        msg = ctypes.wintypes.MSG()
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):  # PM_REMOVE
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def get_mouse_moves(self) -> list[MouseMoveByEvent]:
        with self._lock:
            moves = list(self._mouse_moves)
            self._mouse_moves.clear()
        return moves

    def clear_mouse_moves(self):
        with self._lock:
            self._mouse_moves.clear()


# 全局窗口实例引用
_raw_window: _RawInputWindow | None = None


@WNDPROC
def _raw_input_wnd_proc(hwnd, msg, wparam, lparam):
    if msg == WM_INPUT:
        # 获取 Raw Input 数据大小
        size = ctypes.wintypes.UINT()
        user32.GetRawInputData(lparam, 0x10000003, None, ctypes.byref(size), ctypes.sizeof(RAWINPUTHEADER))
        if size.value == 0:
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        buf = (ctypes.c_byte * size.value)()
        if user32.GetRawInputData(lparam, 0x10000003, buf, ctypes.byref(size), ctypes.sizeof(RAWINPUTHEADER)) != size.value:
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        raw = ctypes.cast(buf, ctypes.POINTER(RAWINPUT)).contents
        if raw.header.dwType == RIM_TYPEMOUSE:
            dx = raw.mouse.lLastX
            dy = raw.mouse.lLastY
            if dx != 0 or dy != 0:
                ts = time.time()
                evt = MouseMoveByEvent(timestamp=ts, dx=dx, dy=dy)
                if _raw_window is not None:
                    with _raw_window._lock:
                        _raw_window._mouse_moves.append(evt)
        return 0
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


# ── 输入采集器 ─────────────────────────────────────────────────────────

class InputCapture:
    """采集键盘/鼠标事件 + Raw Input 鼠标位移

    Raw Input 窗口由 GameRecorder 在主线程创建，通过模块级 _raw_window 共享。
    """

    def __init__(self):
        self._keyboard_listener: keyboard.Listener | None = None
        self._mouse_listener: mouse.Listener | None = None
        self._running = False

        # 事件队列（线程安全）
        self._key_events: deque[KeyEvent] = deque()
        self._mouse_button_events: deque[MouseButtonEvent] = deque()
        self._key_lock = threading.Lock()
        self._mouse_btn_lock = threading.Lock()

    @classmethod
    def init_raw_window(cls):
        """在主线程创建 Raw Input 窗口（由 GameRecorder.run() 调用）"""
        global _raw_window
        _raw_window = _RawInputWindow()
        _raw_window.create()

    @classmethod
    def destroy_raw_window(cls):
        """销毁 Raw Input 窗口"""
        global _raw_window
        if _raw_window:
            _raw_window.destroy()
            _raw_window = None

    def start(self):
        if self._running:
            return
        self._running = True

        # 清空 Raw Input 积压事件
        if _raw_window:
            _raw_window.clear_mouse_moves()

        # 键盘监听
        self._keyboard_listener = keyboard.Listener(
            on_press=self._on_key_press,
            on_release=self._on_key_release,
        )
        self._keyboard_listener.start()

        # 鼠标监听（按钮事件 + 位置）
        self._mouse_listener = mouse.Listener(
            on_click=self._on_mouse_click,
        )
        self._mouse_listener.start()

    def stop(self):
        self._running = False
        if self._keyboard_listener:
            self._keyboard_listener.stop()
            self._keyboard_listener = None
        if self._mouse_listener:
            self._mouse_listener.stop()
            self._mouse_listener = None

    def get_key_events(self) -> list[KeyEvent]:
        with self._key_lock:
            events = list(self._key_events)
            self._key_events.clear()
        return events

    def get_mouse_button_events(self) -> list[MouseButtonEvent]:
        with self._mouse_btn_lock:
            events = list(self._mouse_button_events)
            self._mouse_button_events.clear()
        return events

    def get_mouse_move_by_events(self) -> list[MouseMoveByEvent]:
        if _raw_window:
            return _raw_window.get_mouse_moves()
        return []

    @staticmethod
    def get_mouse_position() -> tuple[int, int]:
        """获取当前 OS 光标绝对位置"""
        pt = ctypes.wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        return (pt.x, pt.y)

    @staticmethod
    def create_mouse_move_to_event() -> MouseMoveToEvent:
        x, y = InputCapture.get_mouse_position()
        return MouseMoveToEvent(timestamp=time.time(), x=x, y=y)

    # ── 回调 ──────────────────────────────────────────────────────

    def _on_key_press(self, key):
        if not self._running:
            return
        try:
            key_code = key.vk if hasattr(key, 'vk') else 0
        except Exception:
            key_code = 0
        try:
            key_name = key.char if hasattr(key, 'char') and key.char else str(key)
        except Exception:
            key_name = str(key)
        evt = KeyEvent(timestamp=time.time(), event_type="key_down",
                       key_code=key_code, key_name=key_name)
        with self._key_lock:
            self._key_events.append(evt)

    def _on_key_release(self, key):
        if not self._running:
            return
        try:
            key_code = key.vk if hasattr(key, 'vk') else 0
        except Exception:
            key_code = 0
        try:
            key_name = key.char if hasattr(key, 'char') and key.char else str(key)
        except Exception:
            key_name = str(key)
        evt = KeyEvent(timestamp=time.time(), event_type="key_up",
                       key_code=key_code, key_name=key_name)
        with self._key_lock:
            self._key_events.append(evt)

    def _on_mouse_click(self, x, y, button, pressed):
        if not self._running:
            return
        evt = MouseButtonEvent(
            timestamp=time.time(),
            event_type="mouse_button_down" if pressed else "mouse_button_up",
            button=str(button).replace("Button.", ""),
            x=x, y=y,
        )
        with self._mouse_btn_lock:
            self._mouse_button_events.append(evt)
