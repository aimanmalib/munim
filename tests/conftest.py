import os

import pytest


def pytest_collection_modifyitems(config, items):
    if os.environ.get("MUNIM_OFFLINE") != "1":
        return
    skip = pytest.mark.skip(reason="MUNIM_OFFLINE=1")
    for item in items:
        if "network" in item.keywords:
            item.add_marker(skip)
