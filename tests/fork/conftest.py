"""Fork-specific environment markers; upstream owns network isolation."""
import shutil
import subprocess

import pytest


def pytest_configure(config):
    config.addinivalue_line("markers", "requires_blender: needs the Blender executable")
    config.addinivalue_line("markers", "requires_gpu: needs a working NVIDIA GPU runtime")


@pytest.fixture(autouse=True)
def require_marked_runtime(request):
    if request.node.get_closest_marker("requires_blender") and not shutil.which("blender"):
        pytest.skip("Blender executable unavailable")
    if request.node.get_closest_marker("requires_gpu"):
        command = shutil.which("nvidia-smi")
        result = subprocess.run([command, "-L"], capture_output=True, check=False) if command else None
        if result is None or result.returncode or not result.stdout.startswith(b"GPU "):
            pytest.skip("GPU runtime unavailable")
