from __future__ import annotations

import pytest

from gorith_rex.costs import CostProfile, load_default_cost_profile


@pytest.fixture
def cost_profile() -> CostProfile:
    return load_default_cost_profile()
