"""Tests for anomaly/alert.py. Sending is tested against a small local web server. Run: pytest"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import duckdb
import pandas as pd
import pytest

from anomaly.alert import (
    build_incidents, describe, ensure_log, format_digest, format_message, load_env, mask_url,
    handled_ids, record, run, send_webhook,
)


# ---- helpers ---------------------------------------------------------------------------------
def alert(day, service="Compute", account=None, level="service", score=0.6, direction="up",
          cost=150.0, ratio=1.5, unit=1.4):
    return {"level": level, "charge_date": pd.Timestamp(day), "service_category": service,
            "sub_account_id": account, "anomaly_score": score, "direction": direction,
            "cost": cost, "ratio_to_baseline": ratio, "unit_cost_ratio": unit, "reason": "x"}


def frame(*rows):
    return pd.DataFrame(list(rows))


# ---- incidents -------------------------------------------------------------------------------
def test_nearby_days_become_one_incident():
    alerts = frame(*(alert(f"2026-02-{d:02d}") for d in (7, 8, 9, 11, 12)))   # a gap of one missed day
    incidents = build_incidents(alerts)
    assert len(incidents) == 1
    row = incidents.iloc[0]
    assert row["flagged_days"] == 5 and row["span_days"] == 6 and row["alerts"] == 5


def test_far_apart_alerts_are_separate_incidents():
    incidents = build_incidents(frame(alert("2026-02-01"), alert("2026-02-20")))
    assert len(incidents) == 2


def test_services_and_directions_are_not_mixed():
    alerts = frame(alert("2026-02-01", service="Compute"), alert("2026-02-01", service="Storage"),
                   alert("2026-02-02", service="Compute", direction="down"))
    assert len(build_incidents(alerts)) == 3


def test_impact_is_spend_above_baseline():
    incident = build_incidents(frame(alert("2026-02-01", cost=150.0, ratio=1.5))).iloc[0]
    assert incident["excess_cost"] == pytest.approx(50.0)     # 150 - 150/1.5
    assert incident["impact"] == pytest.approx(50.0)


def test_a_drop_has_negative_excess_but_positive_impact():
    incident = build_incidents(frame(alert("2026-02-01", direction="down", cost=50.0, ratio=0.5))).iloc[0]
    assert incident["excess_cost"] == pytest.approx(-50.0)
    assert incident["impact"] == pytest.approx(50.0)


def test_account_alerts_inside_a_service_incident_are_counted_not_repeated():
    alerts = frame(
        alert("2026-02-07"), alert("2026-02-08"),
        alert("2026-02-08", level="resource", account="ACC-1"),      # inside the window
        alert("2026-02-09", level="resource", account="ACC-2"),      # inside the window
        alert("2026-05-01", level="resource", account="ACC-3"),      # far outside: its own incident
    )
    incidents = build_incidents(alerts)
    service = incidents[incidents["level"] == "service"].iloc[0]
    assert service["related_resource_alerts"] == 2
    assert list(incidents.loc[incidents["level"] == "resource", "sub_account_id"]) == ["ACC-3"]


def test_consecutive_alerts_on_one_account_are_one_incident():
    alerts = frame(alert("2026-03-01", level="resource", account="A1", service="Storage"),
                   alert("2026-03-02", level="resource", account="A1", service="Storage"),
                   alert("2026-03-02", level="resource", account="A2", service="Storage"))
    incidents = build_incidents(alerts)
    assert len(incidents) == 2


def test_incident_ids_are_stable_and_unique():
    alerts = frame(alert("2026-02-01"), alert("2026-06-01"), alert("2026-02-01", service="Storage"))
    a, b = build_incidents(alerts), build_incidents(alerts.sample(frac=1, random_state=1))
    assert a["incident_id"].is_unique
    assert set(a["incident_id"]) == set(b["incident_id"])


def test_largest_impact_comes_first():
    alerts = frame(alert("2026-02-01", cost=110, ratio=1.1), alert("2026-06-01", cost=900, ratio=3.0))
    assert build_incidents(alerts).iloc[0]["start_date"] == pd.Timestamp("2026-06-01")


def test_no_alerts_gives_no_incidents():
    assert build_incidents(frame()).empty


# ---- messages --------------------------------------------------------------------------------
def incident():
    return build_incidents(frame(*(alert(f"2026-02-{d:02d}") for d in (7, 8)),
                                 alert("2026-02-08", level="resource", account="A1"))).iloc[0]


def test_message_text_names_the_service_period_and_cost():
    title, lines = describe(incident())
    text = " ".join([title, *lines])
    assert "Compute (all accounts)" in title
    assert "Feb 7 to Feb 8, 2026" in text
    assert "1 account-level alert in this window" in text
    assert "$" in text


def test_payload_shapes_for_each_service():
    discord = format_message(incident(), "discord")
    slack = format_message(incident(), "slack")
    generic = format_message(incident(), "generic")
    assert discord["content"].startswith("**") and discord["username"] == "FinOpsFlow"
    assert slack["text"].startswith("*") and not slack["text"].startswith("**")
    assert generic["incident"]["service_category"] == "Compute"
    json.dumps(generic)                                    # must be serialisable


def test_discord_messages_are_cut_to_the_size_limit():
    long_incident = incident().copy()
    long_incident["service_category"] = "X" * 5000
    assert len(format_message(long_incident, "discord")["content"]) <= 2000


def test_unknown_kind_is_rejected():
    with pytest.raises(ValueError):
        format_message(incident(), "carrier-pigeon")


def test_digest_counts_the_remaining_incidents():
    rest = build_incidents(frame(alert("2026-02-01"), alert("2026-06-01")))
    assert "2 more" in format_digest(rest)["content"]


# ---- settings --------------------------------------------------------------------------------
def test_env_file_parsing(tmp_path):
    path = tmp_path / ".env"
    path.write_text('\ufeff# comment\nWEBHOOK_URL="https://example.com/x?a=1"\n\nWEBHOOK_TYPE = slack\nBROKEN LINE\n',
                    encoding="utf-8")
    assert load_env(path) == {"WEBHOOK_URL": "https://example.com/x?a=1", "WEBHOOK_TYPE": "slack"}
    assert load_env(tmp_path / "missing") == {}


def test_the_secret_part_of_the_url_is_never_shown():
    masked = mask_url("https://discord.com/api/webhooks/123456/SECRET-TOKEN")
    assert "SECRET" not in masked and "123456" not in masked and "discord.com" in masked
    assert mask_url("") == "(not set)"


# ---- sending (real HTTP to a local server) -------------------------------------------------------
class Server:
    """A tiny web server that replies with a scripted list of statuses and records what it receives."""

    def __init__(self, statuses):
        self.statuses, self.received = list(statuses), []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                outer.received.append({"body": json.loads(body), "agent": self.headers["User-Agent"],
                                       "type": self.headers["Content-Type"]})
                status = outer.statuses.pop(0) if outer.statuses else 204
                self.send_response(status)
                if status == 429:
                    self.send_header("Retry-After", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}/hook"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()


@pytest.fixture
def server():
    made = []

    def make(*statuses):
        made.append(Server(statuses))
        return made[-1]
    yield make
    for s in made:
        s.close()


def test_send_posts_json_with_a_custom_user_agent(server):
    s = server(204)
    ok, status = send_webhook(s.url, {"content": "hi"}, sleep=lambda _: None)
    assert (ok, status) == (True, 204)
    assert s.received[0]["body"] == {"content": "hi"}
    assert s.received[0]["type"] == "application/json"
    assert "python-urllib" not in s.received[0]["agent"].lower()      # Discord blocks that one


def test_server_errors_are_retried(server):
    s = server(500, 502, 204)
    ok, status = send_webhook(s.url, {"text": "x"}, sleep=lambda _: None)
    assert ok and len(s.received) == 3


def test_rate_limits_are_retried(server):
    s = server(429, 204)
    assert send_webhook(s.url, {"text": "x"}, sleep=lambda _: None)[0]


def test_client_errors_are_not_retried(server):
    s = server(400, 204)
    ok, status = send_webhook(s.url, {"text": "x"}, sleep=lambda _: None)
    assert (ok, status) == (False, 400) and len(s.received) == 1


def test_gives_up_after_the_retries(server):
    s = server(500, 500, 500, 204)
    ok, status = send_webhook(s.url, {"text": "x"}, retries=3, sleep=lambda _: None)
    assert (ok, status) == (False, 500) and len(s.received) == 3


def test_unreachable_server_fails_cleanly():
    ok, status = send_webhook("http://127.0.0.1:9/hook", {"text": "x"}, retries=1, timeout=1)
    assert ok is False and status is None


# ---- the whole run --------------------------------------------------------------------------------
@pytest.fixture
def con():
    connection = duckdb.connect()
    rows = [alert(f"2026-02-{d:02d}") for d in (7, 8, 9)]
    rows += [alert("2026-04-01", service="Storage", cost=200, ratio=2.0),
             alert("2026-06-01", service="Networking", cost=120, ratio=1.2),
             alert("2026-08-01", service="Analytics", cost=110, ratio=1.1)]
    alerts = pd.DataFrame(rows)
    connection.register("alerts_df", alerts)
    connection.execute("CREATE TABLE anomaly_alerts AS SELECT * FROM alerts_df")
    return connection


def test_dry_run_prints_and_sends_nothing(con, server):
    s = server()
    lines = []
    summary = run(con, s.url, dry_run=True, max_messages=2, out=lines.append)
    assert summary["shown"] == 3 and s.received == []                 # 2 incidents + a digest
    assert any("Compute (all accounts)" in line for line in lines)
    assert con.execute("SELECT count(*) FROM alert_log").fetchone()[0] == 0


def test_sends_the_top_incidents_then_a_digest(con, server):
    s = server()
    summary = run(con, s.url, "slack", dry_run=False, max_messages=2, sleep=lambda _: None)
    assert summary["incidents"] == 4 and summary["sent"] == 3 and summary["digest"] == 2
    assert len(s.received) == 3 and "more cost incident" in s.received[-1]["body"]["text"]


def test_the_same_incident_is_never_sent_twice(con, server):
    s = server()
    run(con, s.url, dry_run=False, max_messages=10, sleep=lambda _: None)
    first = len(s.received)
    second = run(con, s.url, dry_run=False, max_messages=10, sleep=lambda _: None)
    assert first == 4 and len(s.received) == first and second["already_sent"] == 4 and second["sent"] == 0


def test_resend_sends_again(con, server):
    s = server()
    run(con, s.url, dry_run=False, max_messages=10, sleep=lambda _: None)
    run(con, s.url, dry_run=False, max_messages=10, resend=True, sleep=lambda _: None)
    assert len(s.received) == 8


def test_failed_sends_are_logged_and_tried_again_next_time(con, server):
    s = server(400)                                       # the first message is refused
    summary = run(con, s.url, dry_run=False, max_messages=1, sleep=lambda _: None, out=lambda _: None)
    assert summary["failed"] >= 1
    assert "failed" in {r[0] for r in con.execute("SELECT status FROM alert_log").fetchall()}
    assert len(handled_ids(con)) < 4


def test_filters_by_date_and_impact(con, server):
    s = server()
    assert run(con, s.url, dry_run=True, since="2026-05-01", out=lambda _: None)["selected"] == 2
    assert run(con, s.url, dry_run=True, min_impact=100, out=lambda _: None)["selected"] == 2


def test_incidents_are_saved_in_a_table(con, server):
    run(con, server().url, dry_run=True, out=lambda _: None)
    assert con.execute("SELECT count(*) FROM anomaly_incidents").fetchone()[0] == 4


def test_log_records_sent_and_failed(con):
    ensure_log(con)
    record(con, "a", "discord", True)
    record(con, "b", "discord", False)
    assert handled_ids(con) == {"a"}


def test_a_capped_backlog_is_sent_once_and_never_trickles_out(con, server):
    """Two incidents are sent and a digest covers the rest. A second run must send nothing at all."""
    s = server()
    first = run(con, s.url, dry_run=False, max_messages=2, sleep=lambda _: None)
    assert first["sent"] == 3 and len(s.received) == 3                  # 2 incidents + 1 digest
    statuses = dict(con.execute("SELECT status, count(*) FROM alert_log GROUP BY status").fetchall())
    assert statuses == {"sent": 2, "digested": 2}
    second = run(con, s.url, dry_run=False, max_messages=2, sleep=lambda _: None)
    assert second["sent"] == 0 and second["digest"] == 0 and len(s.received) == 3


def test_a_failed_digest_leaves_its_incidents_for_next_time(con, server):
    s = server(204, 204, 400)                                           # the digest is refused
    run(con, s.url, dry_run=False, max_messages=2, sleep=lambda _: None, out=lambda _: None)
    assert len(handled_ids(con)) == 2
