"""Best-effort host resource probes; unknown values remain unknown."""
from __future__ import annotations

import os
import platform
import re
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class HardwareSnapshot:
    platform: str
    accelerator: str
    free_vram_bytes: int | None
    available_ram_bytes: int | None
    probe_note: str
    total_vram_bytes: int | None = None
    used_vram_bytes: int | None = None
    total_ram_bytes: int | None = None
    used_ram_bytes: int | None = None


def _ram_snapshot() -> tuple[int | None, int | None, int | None]:
    """Return total, used and available host RAM from procfs/sysconf."""
    try:
        values: dict[str, int] = {}
        with open("/proc/meminfo", encoding="ascii") as source:
            for line in source:
                match = re.match(r"^(MemTotal|MemAvailable|MemFree):\s+(\d+)\s+kB$", line)
                if match:
                    values[match.group(1)] = int(match.group(2)) * 1024
        total = values.get("MemTotal")
        available = values.get("MemAvailable", values.get("MemFree"))
        if total is not None and available is not None and total >= available:
            return total, total - available, available
    except (OSError, ValueError):
        pass
    try:
        total_pages = os.sysconf("SC_PHYS_PAGES")
        available_pages = os.sysconf("SC_AVPHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        if min(total_pages, available_pages, page_size) > 0:
            total = int(total_pages * page_size)
            available = min(total, int(available_pages * page_size))
            return total, total - available, available
    except (AttributeError, OSError, ValueError):
        pass
    return None, None, None


def available_ram_bytes() -> int | None:
    """Compatibility helper returning available host RAM."""
    return _ram_snapshot()[2]


def _run(command: list[str], timeout: float = 2.0) -> str | None:
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=True
        )
        return result.stdout
    except (OSError, subprocess.SubprocessError):
        return None


def _nvidia_memory() -> tuple[int, int, int] | None:
    output = _run([
        "nvidia-smi",
        "--query-gpu=memory.total,memory.used,memory.free",
        "--format=csv,noheader,nounits",
    ])
    if output is None:
        return None
    devices = []
    for line in output.splitlines():
        match = re.match(r"^\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*$", line)
        if match:
            total, used, free = (int(value) * 1024 * 1024 for value in match.groups())
            if total >= used and total >= free:
                devices.append((total, used, free))
    # For multi-GPU hosts report the device with the most free memory, not a
    # misleading sum that could imply one model can span unrelated devices.
    return max(devices, key=lambda item: item[2]) if devices else None


def _nvidia_free_vram() -> int | None:
    memory = _nvidia_memory()
    return memory[2] if memory else None


def _amd_memory() -> tuple[int, int, int] | None:
    output = _run(["rocm-smi", "--showmeminfo", "vram"])
    if output is None:
        return None
    totals = [int(value) for value in re.findall(
        r"VRAM Total Memory \(B\):\s*(\d+)", output, re.IGNORECASE
    )]
    used = [int(value) for value in re.findall(
        r"VRAM Total Used Memory \(B\):\s*(\d+)", output, re.IGNORECASE
    )]
    if totals and used and len(totals) == len(used):
        devices = [(total, current, total - current)
                   for total, current in zip(totals, used) if total >= current]
        return max(devices, key=lambda item: item[2]) if devices else None
    return None


def _amd_free_vram() -> int | None:
    memory = _amd_memory()
    return memory[2] if memory else None


def probe_hardware() -> HardwareSnapshot:
    host = platform.system().lower()
    total_ram, used_ram, available_ram = _ram_snapshot()
    nvidia = _nvidia_memory()
    if nvidia is not None:
        total, used, free = nvidia
        return HardwareSnapshot(host, "nvidia", free, available_ram,
                                "VRAM total/used/free reported by nvidia-smi; host RAM from procfs/sysconf.",
                                total, used, total_ram, used_ram)
    amd = _amd_memory()
    if amd is not None:
        total, used, free = amd
        return HardwareSnapshot(host, "amd_rocm", free, available_ram,
                                "VRAM total/used/free reported by rocm-smi; host RAM from procfs/sysconf.",
                                total, used, total_ram, used_ram)
    if host == "darwin":
        return HardwareSnapshot(host, "apple_metal_unverified", None, available_ram,
                                "Metal memory availability is not exposed by the current safe probe.",
                                None, None, total_ram, used_ram)
    return HardwareSnapshot(host, "unknown", None, available_ram,
                            "No supported free-VRAM probe returned a reliable value.",
                            None, None, total_ram, used_ram)
