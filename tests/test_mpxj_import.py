import os

import pytest

from live_mpp_mcp.mpxj_import import duration_to_days, open_plan


def test_duration_to_days():
    assert duration_to_days(8, "h") == 1.0
    assert duration_to_days(2, "w") == 10.0
    assert duration_to_days(480, "m") == 1.0
    assert duration_to_days(1, "ed") == 1.0


@pytest.mark.skipif(not os.environ.get("LIVE_MPP_SAMPLE"),
                    reason="set LIVE_MPP_SAMPLE to a real .mpp file")
def test_open_real_mpp():
    plan = open_plan(os.environ["LIVE_MPP_SAMPLE"])
    assert plan.tasks
    assert all(t.name for t in plan.tasks.values())
