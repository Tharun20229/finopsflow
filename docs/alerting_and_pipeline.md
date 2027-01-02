# Alerting and the pipeline runner (Day 18)

## Run everything

```
python run_pipeline.py              # raw CSVs to alerts, about a minute on a laptop
python run_pipeline.py --list       # show the 13 steps
python run_pipeline.py --fast       # skip the slow 10M-row steps when they are already loaded
python run_pipeline.py --from dbt   # continue from a step, for example after a failure
python run_pipeline.py --dry-run    # the alert step shows messages instead of sending them
```

The steps, in order: clean, load, scale, load-large, normalize, load-focus, dau, dbt-base, inject, dbt,
detect, alert, export. The run stops at the first failure and prints the command to continue from there.
`dbt-base` builds the few models the anomaly step reads, then `inject` creates the anomaly copy, then `dbt`
builds and tests everything. That order is needed because the feature models read the anomaly copy.

## From alerts to incidents

The detector produces alerts (one per unusual resource-day or service-day). `anomaly/alert.py` groups them:

- Alerts for the same service and direction (up or down) within 3 days of each other become one incident,
  so the 10-day deployment is one message, not ten.
- Account-level alerts inside a service incident, or up to 3 days after it, are counted in it
  ("Also flagged: N account-level alerts") instead of being sent separately.
- The estimated impact is the spend above (or below) the baseline on the flagged days. It is an estimate,
  because the baseline is itself noisy.

On the seed 42 data, 133 alerts become 116 incidents. The deployment is the largest: Compute,
7 to 16 February 2026, about $6,215 above baseline on the 7 flagged days.

## Send alerts to Discord or Slack

1. Create a webhook.
   - Discord: Server Settings, Integrations, Webhooks, New Webhook, Copy Webhook URL.
   - Slack: create an Incoming Webhook at api.slack.com/apps and copy its URL.
2. Copy `.env.example` to `.env` and fill it in:
   ```
   WEBHOOK_URL=<the URL you copied>
   WEBHOOK_TYPE=discord        (or slack, or generic)
   ```
3. Look first, then send:
   ```
   python anomaly/alert.py --dry-run
   python anomaly/alert.py --max-messages 2
   ```

### Options

| Option | Meaning |
|---|---|
| `--dry-run` | print the messages, send nothing (also the default when no URL is set) |
| `--max-messages N` | send the N largest incidents one by one (default 5); the rest become one digest message |
| `--since 2026-02-01` or `--last-days 30` | only incidents that ended in that period |
| `--min-impact 500` | ignore incidents below this many dollars |
| `--resend` | send incidents again even if they were sent before |

### It never repeats itself

`alert_log` records each incident that was sent, and every incident a digest covered. Running the alert step
again sends nothing new, unless new incidents appear (for example after a daily run) or `--resend` is used.
A failed send is logged as failed and tried again next time.

## Keep the webhook URL secret

A webhook URL lets anyone post to your channel. The repository is public.

- Keep it only in `.env`, which is ignored by Git. Check that `git status` never lists `.env`.
- The program shows only the host name of the URL, never the rest.
- If it is ever committed or shown, delete the webhook in Discord or Slack and create a new one.
  Removing the file from the repository does not help, because Git keeps the history.

## What was tested

- The sending code is tested against a local web server: the JSON body, the custom User-Agent that Discord
  requires, retries on server errors and rate limits, no retry on client errors, and a clean failure when the
  server is unreachable.
- The command-line tool was run against a local server: 3 messages on the first run and none on later runs.
- It has **not** been tested against a real Discord or Slack server. The message formats follow their
  documented webhook formats (Discord `content`, Slack `text`), so send one test message to your own channel
  first.
