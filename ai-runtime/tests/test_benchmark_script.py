from pathlib import Path
import py_compile
import subprocess
import sys


SCRIPT = Path(__file__).parents[1] / "scripts" / "benchmark-runtime.py"


def test_benchmark_script_compiles():
    py_compile.compile(str(SCRIPT), doraise=True)


def test_benchmark_script_help_is_available():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "--model" in result.stdout
    assert "--warmup" in result.stdout
