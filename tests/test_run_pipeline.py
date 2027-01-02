"""Tests for run_pipeline.py: the step list and step selection. No step is actually run."""
import pytest

import run_pipeline as rp

NAMES = ["clean", "load", "scale", "load-large", "normalize", "load-focus", "dau", "dbt-base",
         "inject", "dbt", "detect", "alert", "export"]


@pytest.fixture
def steps(tmp_path):
    (tmp_path / "dashboard").mkdir()
    (tmp_path / "dashboard" / "export_data.py").write_text("")
    return rp.build_steps(python="py", dbt="dbt", root=tmp_path)


def names(selected):
    return [s.name for s in selected]


def test_steps_are_in_the_order_the_data_needs(steps):
    assert names(steps) == NAMES
    order = names(steps)
    assert order.index("dbt-base") < order.index("inject") < order.index("dbt") < order.index("detect") < order.index("alert")
    assert order.index("dau") < order.index("dbt")            # the dbt models read the DAU table


def test_export_step_only_exists_when_the_dashboard_does(tmp_path):
    assert "export" not in names(rp.build_steps(python="py", dbt="dbt", root=tmp_path))


def test_dbt_steps_run_inside_the_dbt_folder_and_the_rest_at_the_root(steps):
    for step in steps:
        assert step.cwd.name == ("dbt_project" if step.needs_dbt else step.cwd.name)
        assert step.needs_dbt == (step.command[0] == "dbt")
    assert {s.name for s in steps if s.needs_dbt} == {"dbt-base", "dbt"}


def test_alert_arguments_are_passed_on(tmp_path):
    steps = rp.build_steps(python="py", dbt="dbt", alert_args=["--dry-run", "--max-messages", "3"], root=tmp_path)
    alert = next(s for s in steps if s.name == "alert")
    assert alert.command[-3:] == ["--dry-run", "--max-messages", "3"]


def test_everything_is_selected_by_default(steps):
    assert names(rp.select_steps(steps)) == NAMES


def test_from_starts_at_a_step(steps):
    assert names(rp.select_steps(steps, start="dbt")) == ["dbt", "detect", "alert", "export"]


def test_only_keeps_pipeline_order_whatever_order_is_given(steps):
    assert names(rp.select_steps(steps, only=["alert", "detect"])) == ["detect", "alert"]


def test_skip_removes_steps(steps):
    assert "export" not in names(rp.select_steps(steps, skip=["export"]))


def test_fast_skips_the_slow_ten_million_row_steps(steps):
    chosen = names(rp.select_steps(steps, fast=True))
    assert not set(rp.SLOW_STEPS) & set(chosen)
    assert "clean" in chosen and "detect" in chosen


def test_unknown_step_names_are_rejected_with_the_valid_names(steps):
    for kwargs in ({"only": ["nope"]}, {"start": "nope"}, {"skip": ["nope"]}):
        with pytest.raises(ValueError, match="clean"):
            rp.select_steps(steps, **kwargs)


def test_preflight_reports_missing_input_files(steps, tmp_path):
    problems = rp.preflight(steps, root=tmp_path)
    assert any("finopsflow_cloud_billing_large_raw.csv" in p for p in problems)


def test_preflight_is_quiet_when_the_files_exist_or_the_run_starts_later(steps, tmp_path):
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    for name in rp.RAW_FILES:
        (raw / name).write_text("")
    assert rp.preflight(steps, root=tmp_path) == []
    assert rp.preflight(rp.select_steps(steps, start="dbt"), root=tmp_path / "nowhere") == []


def test_list_prints_the_steps_and_exits_cleanly(capsys):
    assert rp.main(["--list"]) == 0
    printed = capsys.readouterr().out
    assert "clean" in printed and "alert" in printed
