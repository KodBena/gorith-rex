"""Build the ctypes-backed native library as a platform-tagged wheel."""
from __future__ import annotations

from setuptools import Distribution, setup
from wheel.bdist_wheel import bdist_wheel


class NativeDistribution(Distribution):
    """Mark the wheel as platform-dependent despite having no CPython extension."""

    def has_ext_modules(self) -> bool:
        return True


class NativeWheel(bdist_wheel):
    """Use a stable Python-independent tag with the host's actual platform tag."""

    def get_tag(self) -> tuple[str, str, str]:
        _, _, platform = super().get_tag()
        return "py3", "none", platform


setup(
    distclass=NativeDistribution,
    cmdclass={"bdist_wheel": NativeWheel},
)
