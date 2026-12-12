from __future__ import annotations

import gorith_rex


def test_every_declared_public_export_resolves() -> None:
    names = gorith_rex.__all__

    assert len(names) == len(set(names))
    assert all(isinstance(name, str) and name for name in names)
    for name in names:
        assert hasattr(gorith_rex, name), f"public export {name!r} is missing"
