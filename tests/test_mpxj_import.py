import os

import pytest

from live_mpp_mcp.mpxj_import import MpxjSession, duration_to_days, open_plan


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


@pytest.mark.skipif(not os.environ.get("LIVE_MPP_SAMPLE"),
                    reason="set LIVE_MPP_SAMPLE to a real .mpp file")
def test_microsoft_scheduler_edit():
    session = MpxjSession(os.environ["LIVE_MPP_SAMPLE"])
    plan = session.reschedule()
    assert any(t.is_critical for t in plan.tasks.values())
    target = next(t for t in plan.tasks.values()
                  if t.is_critical and not t.is_summary and t.duration_days > 0)
    finish_before = max(t.file_finish for t in plan.tasks.values() if t.file_finish)
    plan = session.update_task(target.id, duration_days=target.duration_days + 5)
    finish_after = max(t.file_finish for t in plan.tasks.values() if t.file_finish)
    assert finish_after > finish_before
