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


def available_ram_bytes() -> int | None:
    """Return available host RAM on POSIX when sysconf exposes it."""
    try:
        pages = os.sysconf("SC_AVPHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        if pages > 0 and page_size > 0:
            return int(pages * page_size)
    except (AttributeError, OSError, ValueError):
        pass
    return None


def _run(command: list[str], timeout: float = 2.0) -> str | None:
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=True
        )
        return result.stdout
    except (OSError, subprocess.SubprocessError):
        return None


def _nvidia_free_vram() -> int | None:
    output = _run([
        "nvidia-smi", "--query-gpu=memory.free",
        "--format=csv,noheader,nounits",
    ])
    if output is None:
        return None
    values = []
    for line in output.splitlines():
        match = re.search(r"^\s*(\d+)\s*$", line)
        if match:
            values.append(int(match.group(1)) * 1024 * 1024)
    return max(values) if values else None


def _amd_free_vram() -> int | None:
    # ROCm SMI versions differ. Prefer total-minus-used counters when present.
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
        free_values = [total - current for total, current in zip(totals, used) if total >= current]
        return max(free_values) if free_values else None
    # Some ROCm releases expose a direct free-memory counter.
    values = [int(value) for value in re.findall(
        r"VRAM[^\n]*free[^\n]*?(\d+)\s*(?:bytes?|b)?\s*$",
        output, re.IGNORECASE | re.MULTILINE
    )]
    return max(values) if values else None

def probe_hardware() -> HardwareSnapshot:
    host = platform.system().lower()
    ram = available_ram_bytes()
    nvidia = _nvidia_free_vram()
    if nvidia is not None:
        return HardwareSnapshot(host, "nvidia", nvidia, ram, "Free VRAM reported by nvidia-smi.")
    amd = _amd_free_vram()
    if amd is not None:
        return HardwareSnapshot(host, "amd_rocm", amd, ram, "Free VRAM reported by rocm-smi.")
    if host == "darwin":
        # Metal unified-memory availability is not reliably exposed by this probe.
        return HardwareSnapshot(host, "apple_metal_unverified", None, ram,
                                "Metal memory availability is not exposed by the current safe probe.")
    return HardwareSnapshot(host, "unknown", None, ram,
                            "No supported free-VRAM probe returned a reliable value.")
