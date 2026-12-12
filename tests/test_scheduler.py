from datetime import date

from live_mpp_mcp.model import Plan, Predecessor
from live_mpp_mcp.mspdi import export_mspdi
from live_mpp_mcp.scheduler import schedule, task_dates


def make_plan() -> Plan:
    plan = Plan(name="Demo", start_date=date(2026, 12, 14))  # Monday
    design = plan.add_task("Design", 5)
    build = plan.add_task("Build", 10, [Predecessor(design.id)])
    plan.add_task("Docs", 3, [Predecessor(design.id)])
    plan.add_task("Ship", 0, [Predecessor(build.id)])
    return plan


def test_critical_path_and_float():
    plan = schedule(make_plan())
    by_name = {t.name: t for t in plan.tasks.values()}
    assert by_name["Design"].is_critical
    assert by_name["Build"].is_critical
    assert by_name["Ship"].is_critical
    assert not by_name["Docs"].is_critical
    assert by_name["Docs"].total_float == 7


def test_weekend_skip():
    plan = schedule(make_plan())
    build = next(t for t in plan.tasks.values() if t.name == "Build")
    start, finish = task_dates(plan, build)
    assert start == date(2026, 12, 21)  # Monday after Design's week
    assert finish == date(2027, 1, 1)   # 10 working days, weekends skipped


def test_mspdi_export():
    xml = export_mspdi(make_plan())
    assert "<Name>Build</Name>" in xml
    assert "PredecessorLink" in xml
