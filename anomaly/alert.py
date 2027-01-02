"""Day 18: turn anomaly alerts into incidents and send them to a webhook.

  * Alerts for the same thing on nearby days become ONE incident, so a 10-day
    cost increase sends one message instead of ten.
  * Account-level alerts that fall inside a service incident are counted in it,
    not sent separately.
  * A log table (alert_log) remembers what was sent, and which incidents a digest
    message covered, so running this twice never sends the same thing again.
  * Messages go to Discord, Slack or any service that accepts JSON. The webhook
    URL is a secret: it is read from the environment or from a local .env file
    (which is ignored by Git) and never printed in full.

Run from the repo root (after anomaly/detect.py):
    python anomaly/alert.py --dry-run          show the messages, send nothing
    python anomaly/alert.py                    send (needs WEBHOOK_URL)
    python anomaly/alert.py --max-messages 3 --since 2026-02-01

Settings (environment variable or .env file):
    WEBHOOK_URL    the webhook address
    WEBHOOK_TYPE   discord (default), slack or generic

Output tables in data/finopsflow.duckdb: anomaly_incidents, alert_log
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import duckdb
import pandas as pd

DB_PATH = Path("data/finopsflow.duckdb")
ENV_PATH = Path(".env")
MAX_GAP_DAYS = 3          # alerts this close together belong to one incident
DISCORD_LIMIT = 2000      # Discord rejects longer messages
KINDS = ("discord", "slack", "generic")


# ---- settings ---------------------------------------------------------------------------
def load_env(path=ENV_PATH):
    """Read KEY=VALUE lines from a .env file. Missing file gives an empty dict."""
    path = Path(path)
    values = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def setting(name, env_file, default=""):
    return os.environ.get(name) or env_file.get(name) or default


def mask_url(url):
    """Show only the host of a webhook address. The rest of it is a secret."""
    parts = urllib.parse.urlparse(url)
    return f"{parts.scheme}://{parts.netloc}/..." if parts.netloc else "(not set)"


# ---- incidents --------------------------------------------------------------------------
def _runs(dates, max_gap_days):
    """Number each date by the run it belongs to: a gap above max_gap_days starts a new run."""
    return (dates.diff().dt.days.fillna(0) > max_gap_days).cumsum()


def _group(frame, keys, level, max_gap_days):
    rows = []
    for _, group in frame.groupby(keys, dropna=False):
        group = group.sort_values("charge_date")
        for _, run in group.groupby(_runs(group["charge_date"], max_gap_days)):
            top = run.loc[run["anomaly_score"].idxmax()]
            account = top["sub_account_id"] if level == "resource" else None
            start, end = run["charge_date"].min(), run["charge_date"].max()
            excess = float(run["excess_cost"].sum())
            rows.append({
                "incident_id": f"{level}:{top['service_category']}:{account or 'all'}:{top['direction']}:{start:%Y-%m-%d}",
                "level": level,
                "service_category": top["service_category"],
                "sub_account_id": account,
                "direction": top["direction"],
                "start_date": start,
                "end_date": end,
                "span_days": (end - start).days + 1,
                "flagged_days": int(run["charge_date"].nunique()),
                "alerts": len(run),
                "max_score": float(top["anomaly_score"]),
                "peak_cost_ratio": top["ratio_to_baseline"],
                "peak_unit_cost_ratio": top["unit_cost_ratio"],
                "excess_cost": excess,
                "impact": abs(excess),
                "related_resource_alerts": 0,
            })
    return rows


COLUMNS = ["incident_id", "level", "service_category", "sub_account_id", "direction", "start_date", "end_date",
           "span_days", "flagged_days", "alerts", "max_score", "peak_cost_ratio", "peak_unit_cost_ratio",
           "excess_cost", "impact", "related_resource_alerts"]


def build_incidents(alerts, max_gap_days=MAX_GAP_DAYS):
    """Group alerts into incidents, largest estimated impact first.

    excess_cost is the spend above (or below) the baseline on the flagged days:
    cost minus cost / ratio_to_baseline. It is an estimate, because the baseline is itself noisy.
    """
    if alerts.empty:
        return pd.DataFrame(columns=COLUMNS)
    alerts = alerts.copy()
    alerts["charge_date"] = pd.to_datetime(alerts["charge_date"])
    baseline = alerts["cost"] / alerts["ratio_to_baseline"]
    alerts["excess_cost"] = (alerts["cost"] - baseline).fillna(0.0)

    service = alerts[alerts["level"] == "service"]
    resource = alerts[alerts["level"] == "resource"].copy()
    incidents = pd.DataFrame(_group(service, ["service_category", "direction"], "service", max_gap_days),
                             columns=COLUMNS)

    # Account-level alerts inside a service incident (or within the gap tolerance after it)
    # are counted there, not reported again.
    inside = pd.Series(False, index=resource.index)
    for i, inc in incidents.iterrows():
        match = ((resource["service_category"] == inc["service_category"])
                 & (resource["charge_date"] >= inc["start_date"])
                 & (resource["charge_date"] <= inc["end_date"] + pd.Timedelta(days=max_gap_days))
                 & ~inside)
        incidents.loc[i, "related_resource_alerts"] = int(match.sum())
        inside |= match
    resource = resource[~inside]

    account_incidents = pd.DataFrame(
        _group(resource, ["service_category", "sub_account_id", "direction"], "resource", max_gap_days),
        columns=COLUMNS)
    result = pd.concat([incidents, account_incidents], ignore_index=True)
    return result.sort_values(["impact", "max_score"], ascending=False).reset_index(drop=True)


# ---- messages ---------------------------------------------------------------------------
def _usd(value):
    return f"${abs(value):,.0f}"


def _day(ts):
    return f"{ts:%b} {ts.day}"


def describe(incident):
    """(title, lines) for one incident, as plain text."""
    up = incident["direction"] == "up"
    where = (f"{incident['service_category']} (all accounts)" if incident["level"] == "service"
             else f"{incident['sub_account_id']} / {incident['service_category']}")
    title = f"{'Cost spike' if up else 'Cost drop'}: {where}"

    start, end = incident["start_date"], incident["end_date"]
    if incident["span_days"] > 1:
        when = f"{_day(start)} to {_day(end)}, {end.year} ({incident['span_days']} days, {incident['flagged_days']} flagged)"
    else:
        when = f"{_day(start)}, {start.year}"
    lines = [when]

    measures = []
    if pd.notna(incident["peak_cost_ratio"]):
        measures.append(f"cost {incident['peak_cost_ratio']:.2f}x its baseline")
    if pd.notna(incident["peak_unit_cost_ratio"]):
        measures.append(f"cost per 1K transactions {incident['peak_unit_cost_ratio']:.2f}x")
    if measures:
        lines.append("Worst day: " + ", ".join(measures))

    if incident["impact"] >= 1:
        side = "above" if incident["excess_cost"] > 0 else "below"
        lines.append(f"Estimated spend {side} baseline on flagged days: {_usd(incident['excess_cost'])}")
    if incident["related_resource_alerts"] > 0:
        n = int(incident["related_resource_alerts"])
        lines.append(f"Also flagged: {n} account-level alert{'s' if n != 1 else ''} in this window")
    return title, lines


def _payload(text, kind, extra=None):
    if kind == "discord":
        return {"content": text[:DISCORD_LIMIT], "username": "FinOpsFlow"}
    if kind == "slack":
        return {"text": text}
    return {"text": text, **(extra or {})}


def format_message(incident, kind="discord"):
    """The JSON body to send for one incident."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    title, lines = describe(incident)
    bold = {"discord": f"**{title}**", "slack": f"*{title}*"}.get(kind, title)
    data = {k: (v.isoformat() if hasattr(v, "isoformat") else v)
            for k, v in incident.to_dict().items() if not (isinstance(v, float) and pd.isna(v))}
    return _payload("\n".join([bold, *lines]), kind, {"incident": data})


def format_digest(remaining, kind="discord"):
    """One message that stands in for incidents that were not sent individually."""
    text = (f"{len(remaining)} more cost incident(s) not sent individually "
            f"(largest remaining impact {_usd(remaining['impact'].max())}). "
            "See the table anomaly_incidents for the full list.")
    return _payload(text, kind, {"incident_count": len(remaining)})


# ---- sending ----------------------------------------------------------------------------
def send_webhook(url, payload, retries=3, timeout=10, sleep=time.sleep):
    """POST the payload as JSON. Returns (ok, http status). Retries on server errors and rate limits."""
    body = json.dumps(payload).encode("utf-8")
    # Discord refuses requests that use Python's default User-Agent, so one is set.
    headers = {"Content-Type": "application/json", "User-Agent": "FinOpsFlow/1.0"}
    status = None
    for attempt in range(1, retries + 1):
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return True, response.status
        except urllib.error.HTTPError as error:
            status = error.code
            if status == 429:
                wait = float(error.headers.get("Retry-After", 2) or 2)
                sleep(min(wait, 30))
                continue
            if 400 <= status < 500:
                return False, status          # a client error will not fix itself: do not retry
        except (urllib.error.URLError, TimeoutError, OSError):
            status = None
        if attempt < retries:
            sleep(2 ** attempt)
    return False, status


# ---- log of what was sent -------------------------------------------------------------------
def ensure_log(con):
    con.execute("CREATE TABLE IF NOT EXISTS alert_log "
                "(incident_id VARCHAR, sent_at TIMESTAMP, kind VARCHAR, status VARCHAR)")


def handled_ids(con):
    """Incidents that need no message: sent on their own, or covered by a digest that was sent."""
    return {r[0] for r in con.execute(
        "SELECT incident_id FROM alert_log WHERE status IN ('sent', 'digested')").fetchall()}


def record(con, incident_id, kind, ok):
    con.execute("INSERT INTO alert_log VALUES (?, now(), ?, ?)", [incident_id, kind, "sent" if ok else "failed"])


def record_digested(con, incident_ids, kind):
    for incident_id in incident_ids:
        con.execute("INSERT INTO alert_log VALUES (?, now(), ?, 'digested')", [incident_id, kind])


# ---- the whole run ------------------------------------------------------------------------------
def run(con, url, kind="discord", dry_run=True, max_messages=5, since=None, last_days=None,
        min_impact=0.0, resend=False, max_gap_days=MAX_GAP_DAYS, sleep=time.sleep, out=print):
    """Build incidents, choose which to send, send them. Returns a summary dict."""
    ensure_log(con)
    alerts = con.execute("SELECT * FROM anomaly_alerts").fetchdf()
    incidents = build_incidents(alerts, max_gap_days)
    con.register("incidents_df", incidents)
    con.execute("CREATE OR REPLACE TABLE anomaly_incidents AS SELECT * FROM incidents_df")

    chosen = incidents
    if last_days is not None and not incidents.empty:
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        latest = (con.execute("SELECT max(charge_date) FROM anomaly_test_daily_cost").fetchone()[0]
                  if "anomaly_test_daily_cost" in tables else None)
        latest = pd.Timestamp(latest) if latest is not None else incidents["end_date"].max()
        since = latest - pd.Timedelta(days=last_days - 1)
    if since is not None:
        chosen = chosen[chosen["end_date"] >= pd.Timestamp(since)]
    chosen = chosen[chosen["impact"] >= min_impact]
    already = set() if (resend or dry_run) else handled_ids(con)
    pending = chosen[~chosen["incident_id"].isin(already)]
    to_send, rest = pending.head(max_messages), pending.iloc[max_messages:]

    summary = {"alerts": len(alerts), "incidents": len(incidents), "selected": len(chosen),
               "already_sent": len(chosen) - len(pending), "sent": 0, "failed": 0, "shown": 0,
               "digest": len(rest)}
    messages = [(row["incident_id"], format_message(row, kind)) for _, row in to_send.iterrows()]
    if len(rest):
        messages.append((None, format_digest(rest, kind)))

    for number, (incident_id, payload) in enumerate(messages):
        text = payload.get("content") or payload.get("text")
        if dry_run:
            out("-" * 60)
            out(text)
            summary["shown"] += 1
            continue
        if number:
            sleep(1.0)                        # stay under the webhook rate limits
        ok, status = send_webhook(url, payload, sleep=sleep)
        if incident_id is not None:
            record(con, incident_id, kind, ok)
        elif ok:
            record_digested(con, rest["incident_id"], kind)   # the digest covered these incidents
        summary["sent" if ok else "failed"] += 1
        if not ok:
            out(f"Send failed (HTTP {status}) for {incident_id or 'digest'}")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="show the messages, send nothing")
    parser.add_argument("--kind", choices=KINDS, help="message format (default: WEBHOOK_TYPE or discord)")
    parser.add_argument("--max-messages", type=int, default=5, help="incidents sent one by one (default 5)")
    parser.add_argument("--since", help="only incidents ending on or after this date (YYYY-MM-DD)")
    parser.add_argument("--last-days", type=int, help="only incidents in the last N days of data")
    parser.add_argument("--min-impact", type=float, default=0.0, help="ignore incidents below this many dollars")
    parser.add_argument("--resend", action="store_true", help="send incidents even if they were sent before")
    parser.add_argument("--max-gap-days", type=int, default=MAX_GAP_DAYS)
    args = parser.parse_args()

    if not DB_PATH.exists():
        raise SystemExit(f"Missing {DB_PATH}. Run the pipeline first.")
    env_file = load_env()
    url = setting("WEBHOOK_URL", env_file)
    kind = args.kind or setting("WEBHOOK_TYPE", env_file, "discord")
    if kind not in KINDS:
        raise SystemExit(f"WEBHOOK_TYPE must be one of {KINDS}, not {kind!r}")

    dry_run = args.dry_run
    if not url and not dry_run:
        print("WEBHOOK_URL is not set, so this is a dry run. Put it in .env to send for real.\n")
        dry_run = True
    if url and not dry_run and not (url.startswith("https://") or url.startswith("http://localhost")):
        raise SystemExit("WEBHOOK_URL must start with https://")

    with duckdb.connect(str(DB_PATH)) as con:
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        if "anomaly_alerts" not in tables:
            raise SystemExit("Table anomaly_alerts not found. Run anomaly/detect.py first.")
        summary = run(con, url, kind, dry_run, args.max_messages, args.since, args.last_days,
                      args.min_impact, args.resend, args.max_gap_days)

    mode = "DRY RUN" if dry_run else f"sent to {mask_url(url)} as {kind}"
    print(f"\n{mode}")
    print(f"{summary['alerts']} alerts became {summary['incidents']} incidents; {summary['selected']} selected, "
          f"{summary['already_sent']} already sent before.")
    if dry_run:
        print(f"Messages shown: {summary['shown']} (digest for {summary['digest']} more incidents)")
    else:
        print(f"Sent {summary['sent']}, failed {summary['failed']} (digest covers {summary['digest']} more incidents)")
    sys.exit(1 if summary["failed"] else 0)


if __name__ == "__main__":
    main()
