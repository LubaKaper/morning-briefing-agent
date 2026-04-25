import json
import os
import socket
import time
import urllib.error
from datetime import datetime, timedelta, timezone
from typing import Any

from dotenv import load_dotenv
from strands import Agent, tool
from strands.models import LiteLLMModel

load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
SLACK_BOT_TOKEN = os.getenv("SLACK_BOT_TOKEN")

GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.readonly",
]

SYSTEM_PROMPT = """
You are a Morning Briefing Agent.

You must always call these three tools in this exact order before writing your answer:
1. check_gmail
2. check_calendar
3. check_slack

After calling all three tools, synthesize a concise morning briefing using these exact section headings:
URGENT
UPCOMING EVENTS
SLACK HIGHLIGHTS
OTHER EMAILS
SUGGESTED ACTIONS

Use each tool strictly as its own source of truth:
- `check_calendar` data may only appear in `UPCOMING EVENTS`.
- `check_slack` data may only appear in `SLACK HIGHLIGHTS`.
- `check_gmail` data may only appear in `URGENT` and `OTHER EMAILS`.
- Do not move items from one source into another section.
- Do not invent events, messages, or emails that were not returned by a tool.
- If a tool returns no relevant items for its section, write `None`.
- If a tool returns an error, mention that error briefly in the matching section instead of guessing.

Prioritize genuinely urgent emails in `URGENT`; put non-urgent emails in `OTHER EMAILS`.
Do not skip any section, even if some sections are empty.
""".strip()


def get_google_credentials():
    """Load Google OAuth credentials from token.json or run the local auth flow."""
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as exc:
        raise RuntimeError(
            "Google API dependencies are missing. Install google-api-python-client, "
            "google-auth-oauthlib, and google-auth."
        ) from exc

    creds = None
    token_path = "token.json"
    credentials_path = "credentials.json"

    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, GOOGLE_SCOPES)

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    elif not creds or not creds.valid:
        if not os.path.exists(credentials_path):
            raise FileNotFoundError(
                "Missing credentials.json for Google OAuth. Download an OAuth client "
                "configuration and place it next to agent.py."
            )
        flow = InstalledAppFlow.from_client_secrets_file(credentials_path, GOOGLE_SCOPES)
        creds = flow.run_local_server(port=0)
        with open(token_path, "w", encoding="utf-8") as token_file:
            token_file.write(creds.to_json())

    return creds


def _truncate(text: str, limit: int) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def _safe_iso_from_unix(unix_ts: float | int) -> str:
    return datetime.fromtimestamp(float(unix_ts), tz=timezone.utc).isoformat()


def _slack_api_call_with_retry(api_call, *args, max_retries: int = 3, **kwargs):
    """Retry Slack API calls when the workspace temporarily rate limits the app."""
    from slack_sdk.errors import SlackApiError

    for attempt in range(max_retries + 1):
        try:
            return api_call(*args, **kwargs)
        except SlackApiError as exc:
            error_code = exc.response.get("error", "")
            if error_code != "ratelimited" or attempt == max_retries:
                raise
            retry_after = exc.response.headers.get("Retry-After", "5")
            try:
                delay = max(int(retry_after), 1)
            except (TypeError, ValueError):
                delay = 5
            time.sleep(delay)
        except (TimeoutError, socket.timeout, urllib.error.URLError):
            raise


@tool
def check_gmail(hours_back: int = 12) -> list[dict[str, Any]]:
    """Fetch unread Gmail messages and return sender, subject, date, and a short snippet."""
    try:
        from googleapiclient.discovery import build
    except ImportError as exc:
        return [
            {
                "error": "Google API dependencies are missing. Install google-api-python-client.",
                "details": str(exc),
            }
        ]

    try:
        creds = get_google_credentials()
        service = build("gmail", "v1", credentials=creds)
        after_ts = int((datetime.now(timezone.utc) - timedelta(hours=hours_back)).timestamp())

        response = (
            service.users()
            .messages()
            .list(userId="me", q=f"is:unread after:{after_ts}", maxResults=25)
            .execute()
        )
        messages = response.get("messages", [])
        results: list[dict[str, Any]] = []

        for message in messages:
            full_message = (
                service.users()
                .messages()
                .get(userId="me", id=message["id"], format="metadata")
                .execute()
            )
            headers = {
                header.get("name", "").lower(): header.get("value", "")
                for header in full_message.get("payload", {}).get("headers", [])
            }
            results.append(
                {
                    "sender": headers.get("from", ""),
                    "subject": headers.get("subject", ""),
                    "date": headers.get("date", ""),
                    "snippet": _truncate(full_message.get("snippet", ""), 200),
                }
            )

        return results
    except Exception as exc:
        return [{"error": "Failed to fetch Gmail messages.", "details": str(exc)}]


@tool
def check_calendar(hours_ahead: int = 24) -> list[dict[str, Any]]:
    """Fetch upcoming Google Calendar events and return title, start, end, location, and attendees."""
    try:
        from googleapiclient.discovery import build
    except ImportError as exc:
        return [
            {
                "error": "Google API dependencies are missing. Install google-api-python-client.",
                "details": str(exc),
            }
        ]

    try:
        creds = get_google_credentials()
        service = build("calendar", "v3", credentials=creds)
        now = datetime.now(timezone.utc)
        time_min = now.isoformat()
        time_max = (now + timedelta(hours=hours_ahead)).isoformat()

        response = (
            service.events()
            .list(
                calendarId="primary",
                timeMin=time_min,
                timeMax=time_max,
                singleEvents=True,
                orderBy="startTime",
                maxResults=25,
            )
            .execute()
        )

        results: list[dict[str, Any]] = []
        for event in response.get("items", []):
            attendees = [
                attendee.get("email", "")
                for attendee in event.get("attendees", [])
                if attendee.get("email")
            ]
            start_data = event.get("start", {})
            end_data = event.get("end", {})
            results.append(
                {
                    "title": event.get("summary", "(No title)"),
                    "start": start_data.get("dateTime") or start_data.get("date", ""),
                    "end": end_data.get("dateTime") or end_data.get("date", ""),
                    "location": event.get("location", ""),
                    "attendees": attendees,
                }
            )

        return results
    except Exception as exc:
        return [{"error": "Failed to fetch Calendar events.", "details": str(exc)}]


@tool
def check_slack(hours_back: int = 12, max_channels: int = 5) -> list[dict[str, Any]]:
    """Fetch recent Slack messages from the most recently active channels."""
    try:
        from slack_sdk import WebClient
        from slack_sdk.errors import SlackApiError
    except ImportError as exc:
        return [
            {
                "error": "Slack SDK is missing. Install slack-sdk.",
                "details": str(exc),
            }
        ]

    if not SLACK_BOT_TOKEN:
        return [{"error": "SLACK_BOT_TOKEN is not set in .env."}]

    client = WebClient(token=SLACK_BOT_TOKEN, timeout=15)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours_back)
    cutoff_ts = str(cutoff.timestamp())

    try:
        channels: list[dict[str, Any]] = []
        cursor: str | None = None

        while True:
            response = _slack_api_call_with_retry(
                client.conversations_list,
                types="public_channel,private_channel",
                exclude_archived=True,
                limit=25,
                cursor=cursor,
            )
            channels.extend(response.get("channels", []))
            cursor = response.get("response_metadata", {}).get("next_cursor") or None
            if not cursor or len(channels) >= 25:
                break

        channels = channels[: min(len(channels), 25)]
        active_channels: list[dict[str, Any]] = []
        for channel in channels:
            channel_id = channel.get("id")
            if not channel_id:
                continue
            try:
                history = _slack_api_call_with_retry(
                    client.conversations_history,
                    channel=channel_id,
                    oldest=cutoff_ts,
                    limit=1,
                    inclusive=True,
                )
            except SlackApiError:
                continue
            messages = history.get("messages", [])
            if not messages:
                continue
            latest_ts = float(messages[0].get("ts", 0))
            active_channels.append(
                {
                    "id": channel_id,
                    "name": channel.get("name", channel_id),
                    "latest_ts": latest_ts,
                }
            )

        active_channels.sort(key=lambda item: item["latest_ts"], reverse=True)
        selected_channels = active_channels[:max_channels]

        results: list[dict[str, Any]] = []
        for channel in selected_channels:
            try:
                history = _slack_api_call_with_retry(
                    client.conversations_history,
                    channel=channel["id"],
                    oldest=cutoff_ts,
                    limit=5,
                    inclusive=True,
                )
            except SlackApiError as exc:
                results.append(
                    {
                        "channel_name": channel["name"],
                        "error": f"Failed to fetch channel history: {exc.response.get('error', str(exc))}",
                    }
                )
                continue

            messages_out: list[dict[str, str]] = []
            for message in history.get("messages", []):
                text = (message.get("text") or "").strip()
                if not text:
                    continue
                messages_out.append(
                    {
                        "timestamp": _safe_iso_from_unix(message.get("ts", 0)),
                        "user": message.get("user") or message.get("username") or "unknown",
                        "text": _truncate(text, 300),
                    }
                )

            results.append(
                {
                    "channel_name": channel["name"],
                    "messages": messages_out[:5],
                }
            )

        return results
    except (TimeoutError, socket.timeout, urllib.error.URLError):
        return [
            {
                "error": "Slack request timed out.",
                "details": "The Slack API took too long to respond. Try again in a minute.",
            }
        ]
    except Exception as exc:
        return [{"error": "Failed to fetch Slack messages.", "details": str(exc)}]


def run():
    if not OPENROUTER_API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY is not set in .env.")

    model = LiteLLMModel(
        client_args={
            "api_base": "https://openrouter.ai/api/v1",
            "api_key": OPENROUTER_API_KEY,
        },
        model_id="openrouter/openrouter/free",
        params={"max_tokens": 4096},
    )

    agent = Agent(
        model=model,
        tools=[check_gmail, check_calendar, check_slack],
        system_prompt=SYSTEM_PROMPT,
        callback_handler=None,
    )

    result = agent("What did I miss? Give me my morning briefing.")
    print(str(result).strip())
    return result


if __name__ == "__main__":
    run()
