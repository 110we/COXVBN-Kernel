from pathlib import Path
import py_compile
import subprocess
import sys


SCRIPTS = Path(__file__).parents[1] / "scripts"


def test_stress_script_compiles():
    py_compile.compile(str(SCRIPTS / "stress-runtime.py"), doraise=True)


def test_stress_script_help_is_available():
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "stress-runtime.py"), "--help"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "--requests" in result.stdout
    assert "--concurrency" in result.stdout
