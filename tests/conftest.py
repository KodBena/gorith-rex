from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from gorith_rex.costs import CostProfile, load_default_cost_profile
from gorith_rex.native import load_native_library


@pytest.fixture
def cost_profile() -> CostProfile:
    return load_default_cost_profile()


@pytest.fixture(scope="session")
def native_library(tmp_path_factory: pytest.TempPathFactory) -> ctypes.CDLL:
    """The native kernel: REX_NATIVE_LIB if set (for sanitizer builds), else built from source."""
    configured = os.environ.get("REX_NATIVE_LIB")
    if configured:
        configured_library = load_native_library(Path(configured))
        assert configured_library is not None, f"cannot load REX_NATIVE_LIB={configured}"
        return configured_library
    compiler = shutil.which("g++") or shutil.which("c++") or shutil.which("clang++")
    source = Path(__file__).resolve().parents[1] / "native" / "rex_kernel.cpp"
    if compiler is None or not source.is_file():
        pytest.skip("native kernel tests need a C++20 compiler and native/rex_kernel.cpp")
    output = tmp_path_factory.mktemp("native") / "librex_kernel.so"
    subprocess.run(
        [compiler, "-std=c++20", "-O1", "-fPIC", "-shared", "-o", str(output), str(source)],
        check=True,
        capture_output=True,
    )
    library = load_native_library(output)
    assert library is not None
    return library
