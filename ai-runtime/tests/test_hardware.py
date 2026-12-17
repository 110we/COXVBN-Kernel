from coxvbn_runtime import hardware


def test_nvidia_probe_parses_total_used_and_free_memory(monkeypatch):
    monkeypatch.setattr(
        hardware, "_run",
        lambda command, timeout=2.0: "8192, 2048, 6144\n4096, 1024, 3072\n",
    )
    assert hardware._nvidia_memory() == (8192 * 1024**2, 2048 * 1024**2, 6144 * 1024**2)
    assert hardware._nvidia_free_vram() == 6144 * 1024**2


def test_amd_probe_calculates_total_used_and_free_memory(monkeypatch):
    output = (
        "GPU[0] : VRAM Total Memory (B): 8589934592\n"
        "GPU[0] : VRAM Total Used Memory (B): 2147483648\n"
    )
    monkeypatch.setattr(hardware, "_run", lambda command, timeout=2.0: output)
    assert hardware._amd_memory() == (8 * 1024**3, 2 * 1024**3, 6 * 1024**3)
    assert hardware._amd_free_vram() == 6 * 1024**3


def test_ram_snapshot_parses_proc_meminfo(monkeypatch):
    from io import StringIO

    monkeypatch.setattr(
        "builtins.open",
        lambda *args, **kwargs: StringIO(
            "MemTotal:       1000 kB\nMemFree:         100 kB\nMemAvailable:    400 kB\n"
        ),
    )
    assert hardware._ram_snapshot() == (1000 * 1024, 600 * 1024, 400 * 1024)


def test_unknown_platform_reports_unknown_accelerator(monkeypatch):
    monkeypatch.setattr(hardware.platform, "system", lambda: "Linux")
    monkeypatch.setattr(hardware, "_ram_snapshot", lambda: (None, None, None))
    monkeypatch.setattr(hardware, "_nvidia_memory", lambda: None)
    monkeypatch.setattr(hardware, "_amd_memory", lambda: None)
    snapshot = hardware.probe_hardware()
    assert snapshot.accelerator == "unknown"
    assert snapshot.free_vram_bytes is None
    assert snapshot.total_ram_bytes is None


def test_macos_does_not_claim_unmeasured_metal_memory(monkeypatch):
    monkeypatch.setattr(hardware.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(hardware, "_ram_snapshot", lambda: (16 * 1024**3, 8 * 1024**3, 8 * 1024**3))
    monkeypatch.setattr(hardware, "_nvidia_memory", lambda: None)
    monkeypatch.setattr(hardware, "_amd_memory", lambda: None)
    snapshot = hardware.probe_hardware()
    assert snapshot.accelerator == "apple_metal_unverified"
    assert snapshot.free_vram_bytes is None
    assert snapshot.total_ram_bytes == 16 * 1024**3
