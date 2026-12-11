from __future__ import annotations

import pytest

from redox.runner import run_vault


@pytest.fixture
def seal_key(tmp_path):
    return tmp_path / "seal.key"


@pytest.fixture
def run_v1(tmp_path, seal_key):
    return run_vault(
        tmp_path / "v1",
        wall_version=1,
        key_path=seal_key,
        operator="test-operator",
        run_id="test-v1",
    )


@pytest.fixture
def run_v2(tmp_path, seal_key):
    return run_vault(
        tmp_path / "v2",
        wall_version=2,
        key_path=seal_key,
        operator="test-operator",
        patched_from=1,
        run_id="test-v2",
    )
