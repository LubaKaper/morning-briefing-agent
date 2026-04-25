# AGENTS.md

## Purpose

This repository contains a small Morning Briefing Agent built in Python with:

- `strands-agents`
- `LiteLLM`
- OpenRouter
- Gmail API
- Google Calendar API
- Slack SDK

The main entrypoint is `agent.py`.

## Files

- `agent.py`: main agent, tools, and runtime entrypoint
- `test_model.py`: minimal OpenRouter connectivity test
- `README.md`: setup and usage instructions

## Environment

Expected local environment variables:

- `OPENROUTER_API_KEY`
- `SLACK_BOT_TOKEN`

Local auth files used by Google integrations:

- `credentials.json`
- `token.json`

These files are local-only and must not be committed.

## Tool Behavior

### Gmail

- `check_gmail(hours_back=12)`
- Reads unread Gmail messages from the recent time window
- Returns sender, subject, date, and a truncated snippet

### Calendar

- `check_calendar(hours_ahead=24)`
- Reads upcoming events from the primary Google Calendar
- Returns title, start, end, location, and attendees

### Slack

- `check_slack(hours_back=12, max_channels=5)`
- Looks at accessible Slack channels with recent activity
- Returns channel name and recent messages
- The bot can only read channels it has access to

## Editing Notes

- Keep secrets out of source control
- Prefer small, direct changes
- Preserve the system prompt section structure:
  - `URGENT`
  - `UPCOMING EVENTS`
  - `SLACK HIGHLIGHTS`
  - `OTHER EMAILS`
  - `SUGGESTED ACTIONS`
- Keep source separation strict:
  - calendar data only in `UPCOMING EVENTS`
  - Slack data only in `SLACK HIGHLIGHTS`
  - Gmail data only in `URGENT` and `OTHER EMAILS`

## Run Commands

Run the full agent:

```bash
python agent.py
```

Test tools individually:

```bash
.venv/bin/python -c "import json; from agent import check_gmail; print(json.dumps(check_gmail(hours_back=24), indent=2))"
```

```bash
.venv/bin/python -c "import json; from agent import check_calendar; print(json.dumps(check_calendar(hours_ahead=24), indent=2))"
```

```bash
.venv/bin/python -c "import json; from agent import check_slack; print(json.dumps(check_slack(hours_back=24), indent=2))"
```
