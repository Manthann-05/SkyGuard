import shutil
import subprocess
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_FIRMWARE = _REPO_ROOT / "firmware" / "esp32"
_COMPILER = shutil.which("g++")


@pytest.mark.skipif(
    _COMPILER is None,
    reason="A native C++ compiler is required for edge parity tests.",
)
def test_native_edge_pipeline_integrity_physics_and_l3_rules(tmp_path: Path) -> None:
    executable = tmp_path / "test_edge_pipeline.exe"
    subprocess.run(
        [
            str(_COMPILER),
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-pedantic",
            f"-I{_FIRMWARE / 'tests' / 'native' / 'include'}",
            f"-I{_FIRMWARE / 'main'}",
            str(_FIRMWARE / "tests" / "native" / "test_edge_pipeline.cpp"),
            str(_FIRMWARE / "main" / "edge_pipeline.cpp"),
            "-o",
            str(executable),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run([str(executable)], check=True)
