# Morning Briefing Agent

A Python agent that pulls together a simple morning briefing from:

- Gmail unread messages
- Google Calendar upcoming events
- Slack channel activity

It uses:

- `strands-agents`
- `LiteLLM`
- OpenRouter

## What It Does

The agent calls three tools in order:

1. `check_gmail`
2. `check_calendar`
3. `check_slack`

Then it generates a briefing with these sections:

- `URGENT`
- `UPCOMING EVENTS`
- `SLACK HIGHLIGHTS`
- `OTHER EMAILS`
- `SUGGESTED ACTIONS`

## Requirements

- Python 3.12+
- An OpenRouter API key
- A Slack bot token
- Google OAuth client credentials for Gmail and Calendar

## Setup

Create a virtual environment and install dependencies:

```bash
python -m venv .venv
.venv/bin/pip install strands-agents litellm python-dotenv google-api-python-client google-auth google-auth-oauthlib slack-sdk
```

Create a `.env` file:

```env
OPENROUTER_API_KEY=your_openrouter_key
SLACK_BOT_TOKEN=your_slack_bot_token
```

Add your Google OAuth client file as:

```text
credentials.json
```

The first Google API call will open a local OAuth flow and create:

```text
token.json
```

## Google Scopes

This project requests:

- `gmail.readonly`
- `calendar.readonly`

## Slack Notes

The Slack bot can only read channels it has access to.

If a channel does not appear in results, the most common reasons are:

- the bot is not in that channel
- the app is missing scopes
- the channel has no recent messages in the selected time window

## Run The Agent

```bash
python agent.py
```

## Test Individual Tools

Gmail:

```bash
.venv/bin/python -c "import json; from agent import check_gmail; print(json.dumps(check_gmail(hours_back=24), indent=2))"
```

Calendar:

```bash
.venv/bin/python -c "import json; from agent import check_calendar; print(json.dumps(check_calendar(hours_ahead=24), indent=2))"
```

Slack:

```bash
.venv/bin/python -c "import json; from agent import check_slack; print(json.dumps(check_slack(hours_back=24), indent=2))"
```

Lighter Slack test:

```bash
.venv/bin/python -c "import json; from agent import check_slack; print(json.dumps(check_slack(hours_back=24, max_channels=1), indent=2))"
```

## Project Files

- `agent.py` - main agent and tool definitions
- `test_model.py` - simple OpenRouter connectivity test
- `.env` - local secrets, not committed
- `credentials.json` - Google OAuth client config, not committed
- `token.json` - Google OAuth token cache, not committed

## Security

Do not commit:

- `.env`
- `credentials.json`
- `token.json`

These are already ignored by `.gitignore`.
