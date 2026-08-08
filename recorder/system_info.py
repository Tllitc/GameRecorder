"""系统信息采集模块 - 收集 WMI + DxDiag 信息"""

import json
import subprocess
import platform
import os
from pathlib import Path

from . import config


def collect_system_info(output_dir: Path):
    """收集游戏录制元信息"""
    info = {
        "game_name": os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "resolution": f"{config.VIDEO_WIDTH}x{config.VIDEO_HEIGHT}",
        "fps": config.VIDEO_FPS,
        "codec": config.VIDEO_CODEC,
        "format": config.VIDEO_FORMAT,
        "os": platform.system(),
        "os_version": platform.version(),
        "python_version": platform.python_version(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "recording_start_local": None,   # 由 main 填充
        "recording_stop_local": None,
    }
    path = output_dir / config.FILE_SYSTEM_INFO
    with open(path, "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
    return info


def update_system_info(output_dir: Path, start_ts: float, stop_ts: float):
    """更新录制起止时间"""
    path = output_dir / config.FILE_SYSTEM_INFO
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            info = json.load(f)
    else:
        info = {}
    from datetime import datetime, timezone
    info["recording_start_local"] = datetime.fromtimestamp(start_ts, tz=timezone.utc).strftime(config.TIME_FORMAT)
    info["recording_stop_local"] = datetime.fromtimestamp(stop_ts, tz=timezone.utc).strftime(config.TIME_FORMAT)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)


def collect_pc_info(output_dir: Path):
    """收集采集机硬件信息（WMI + DxDiag）"""
    pc_info = {}

    # ── WMI 查询 ──
    try:
        import wmi
        c = wmi.WMI()

        # CPU
        cpus = []
        for cpu in c.Win32_Processor():
            cpus.append({
                "name": cpu.Name.strip() if cpu.Name else "",
                "cores": cpu.NumberOfCores,
                "threads": cpu.NumberOfLogicalProcessors,
                "max_clock_mhz": cpu.MaxClockSpeed,
            })
        pc_info["cpu"] = cpus

        # GPU
        gpus = []
        for gpu in c.Win32_VideoController():
            gpus.append({
                "name": gpu.Name.strip() if gpu.Name else "",
                "driver_version": gpu.DriverVersion,
                "vram_mb": gpu.AdapterRAM // (1024 * 1024) if gpu.AdapterRAM else 0,
            })
        pc_info["gpu"] = gpus

        # RAM
        rams = []
        for mem in c.Win32_PhysicalMemory():
            rams.append({
                "capacity_gb": round(int(mem.Capacity) / (1024**3), 1) if mem.Capacity else 0,
                "speed_mhz": mem.Speed,
            })
        pc_info["ram"] = rams

        # 主板
        for board in c.Win32_BaseBoard():
            pc_info["motherboard"] = {
                "manufacturer": board.Manufacturer or "",
                "product": board.Product or "",
            }
            break

        # OS
        for os_info in c.Win32_OperatingSystem():
            pc_info["os"] = {
                "name": os_info.Caption or "",
                "version": os_info.Version or "",
                "build": os_info.BuildNumber or "",
            }
            break
    except ImportError:
        pc_info["wmi_error"] = "pywin32 not installed (required for wmi module)"
    except Exception as e:
        pc_info["wmi_error"] = str(e)

    # ── DxDiag ──
    try:
        dxdiag_path = output_dir / "_dxdiag_temp.txt"
        subprocess.run(
            ["dxdiag", "/t", str(dxdiag_path)],
            capture_output=True, timeout=30,
        )
        if dxdiag_path.exists():
            with open(dxdiag_path, "r", encoding="utf-8", errors="replace") as f:
                dxdiag_text = f.read()
            pc_info["dxdiag"] = _parse_dxdiag(dxdiag_text)
            dxdiag_path.unlink()  # 删除临时文件
    except Exception as e:
        pc_info["dxdiag_error"] = str(e)

    path = output_dir / config.FILE_PC_INFO
    with open(path, "w", encoding="utf-8") as f:
        json.dump(pc_info, f, ensure_ascii=False, indent=2)

    return pc_info


def _parse_dxdiag(text: str) -> dict:
    """简单解析 DxDiag 输出，提取关键信息"""
    result = {}
    current_section = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("---"):
            current_section = line.strip("-").strip()
            continue
        if ":" in line and current_section:
            key, _, val = line.partition(":")
            key = key.strip()
            val = val.strip()
            if val:
                if current_section not in result:
                    result[current_section] = {}
                result[current_section][key] = val
    return result
