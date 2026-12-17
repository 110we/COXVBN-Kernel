from coxvbn_runtime import hardware


def test_nvidia_probe_parses_free_memory(monkeypatch):
    monkeypatch.setattr(hardware, "_run", lambda command, timeout=2.0: "1024\n2048\n")
    assert hardware._nvidia_free_vram() == 2048 * 1024 * 1024


def test_amd_probe_calculates_free_memory(monkeypatch):
    output = (
        "GPU[0] : VRAM Total Memory (B): 8589934592\n"
        "GPU[0] : VRAM Total Used Memory (B): 2147483648\n"
    )
    monkeypatch.setattr(hardware, "_run", lambda command, timeout=2.0: output)
    assert hardware._amd_free_vram() == 6 * 1024**3


def test_unknown_platform_reports_unknown_accelerator(monkeypatch):
    monkeypatch.setattr(hardware.platform, "system", lambda: "Linux")
    monkeypatch.setattr(hardware, "_nvidia_free_vram", lambda: None)
    monkeypatch.setattr(hardware, "_amd_free_vram", lambda: None)
    snapshot = hardware.probe_hardware()
    assert snapshot.accelerator == "unknown"
    assert snapshot.free_vram_bytes is None


def test_macos_does_not_claim_unmeasured_metal_memory(monkeypatch):
    monkeypatch.setattr(hardware.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(hardware, "_nvidia_free_vram", lambda: None)
    monkeypatch.setattr(hardware, "_amd_free_vram", lambda: None)
    snapshot = hardware.probe_hardware()
    assert snapshot.accelerator == "apple_metal_unverified"
    assert snapshot.free_vram_bytes is None
