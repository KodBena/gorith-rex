"""Build the ctypes-backed native library locally during package installation."""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import warnings
from pathlib import Path

from setuptools import Distribution, setup
from setuptools.command.build_py import build_py
from wheel.bdist_wheel import bdist_wheel


class LocalNativeBuildPy(build_py):
    """Compile and stage the native kernel from this source checkout when possible.

    This runs inside the local PEP 517 build. No hosted or downloaded binary is
    used. Python-only installations remain supported when the native toolchain
    is unavailable; native-required execution then remains explicitly unavailable.
    """

    def run(self) -> None:
        self._build_native_kernel_locally()
        super().run()

    def _build_native_kernel_locally(self) -> None:
        if sys.platform != "linux":
            warnings.warn(
                "gorith-rex native build skipped: automatic native packaging is currently Linux-only; "
                "Python strategies remain available, but native-required execution will be unavailable",
                RuntimeWarning,
                stacklevel=2,
            )
            return

        make_words = shlex.split(os.environ.get("MAKE", "make"))
        make = shutil.which(make_words[0]) if make_words else None
        configured_cxx = os.environ.get("CXX")
        if configured_cxx:
            compiler_words = shlex.split(configured_cxx)
            compiler = shutil.which(compiler_words[0]) if compiler_words else None
        else:
            compiler = next(
                (candidate for name in ("g++", "c++", "clang++")
                 if (candidate := shutil.which(name)) is not None),
                None,
            )
            configured_cxx = compiler

        if make is None or compiler is None or not configured_cxx:
            missing = []
            if make is None:
                missing.append("make")
            if compiler is None:
                missing.append("a C++20 compiler (g++, c++, or clang++)")
            warnings.warn(
                "gorith-rex native build skipped; missing " + " and ".join(missing)
                + ". The Python optimizer remains available, but native-required "
                  "execution will be unavailable.",
                RuntimeWarning,
                stacklevel=2,
            )
            return

        source_root = Path(__file__).resolve().parent
        native_source = source_root / "native"
        if not (native_source / "rex_kernel.cpp").is_file():
            raise RuntimeError(
                "gorith-rex native build sources are missing from this source distribution"
            )

        environment = os.environ.copy()
        environment["CXX"] = configured_cxx
        self.announce(
            "building gorith-rex native kernel locally with " + configured_cxx,
            level=1,
        )
        subprocess.run(
            [make, *make_words[1:], "-C", str(native_source), "install"],
            check=True,
            env=environment,
        )


class NativeDistribution(Distribution):
    """Mark the wheel as platform-dependent because it may contain a shared library."""

    def has_ext_modules(self) -> bool:
        return True


class NativeWheel(bdist_wheel):
    """Use a stable Python-independent tag with the host platform tag."""

    def get_tag(self) -> tuple[str, str, str]:
        _, _, platform = super().get_tag()
        return "py3", "none", platform


setup(
    distclass=NativeDistribution,
    cmdclass={"build_py": LocalNativeBuildPy, "bdist_wheel": NativeWheel},
)
