"""Fetch upcoming Google Calendar events and keep the ones with external attendees."""

import os
from datetime import datetime, timezone, timedelta

from dotenv import load_dotenv
from scalekit.client import ScalekitClient

load_dotenv()

# Must match the Connection name you create in Scalekit dashboard
# (AgentKit -> Connections -> Create Connection -> Google Calendar).
# Override via the CALENDAR_CONNECTION_NAME env var if your dashboard uses a
# different name.
CONNECTOR_NAME = os.environ.get("CALENDAR_CONNECTION_NAME", "meeting-prep-google-calendar")

client = ScalekitClient(
    env_url=os.environ["SCALEKIT_ENVIRONMENT_URL"],
    client_id=os.environ["SCALEKIT_CLIENT_ID"],
    client_secret=os.environ["SCALEKIT_CLIENT_SECRET"],
)

USER_ID = os.environ["SCALEKIT_USER_ID"]
# Anything not matching the user's own email domain is treated as "external".
INTERNAL_DOMAIN = USER_ID.rsplit("@", 1)[-1].lower()


def _ensure_active_account():
    """Return the connected_account_id, or print an auth link and exit."""
    resp = client.actions.get_or_create_connected_account(
        connection_name=CONNECTOR_NAME,
        identifier=USER_ID,
    )
    account = resp.connected_account
    if account.status != "ACTIVE":
        link = client.actions.get_authorization_link(
            connection_name=CONNECTOR_NAME,
            identifier=USER_ID,
        ).link
        raise SystemExit(
            f"\nGoogle Calendar is not connected for {USER_ID}.\n"
            f"Authorize at:\n  {link}\n"
            f"Then re-run: python main.py\n"
        )
    return account.id


def _is_external_meeting(event):
    attendees = event.get("attendees", [])
    if not attendees:
        return False

    emails = [a.get("email", "") for a in attendees if a.get("email")]
    if not any(e.rsplit("@", 1)[-1].lower() != INTERNAL_DOMAIN for e in emails):
        return False  # everyone is internal

    if any("noreply" in e or "calendar.google.com" in e for e in emails):
        return False  # calendar bot, not a person

    start = event.get("start", {})
    if "dateTime" not in start:
        return False  # all-day event

    start_dt = datetime.fromisoformat(start["dateTime"])
    now = datetime.now(timezone.utc)
    return now <= start_dt <= now + timedelta(hours=48)


def get_external_meetings():
    """Return meetings in the next 48 hours that have at least one external attendee."""
    account_id = _ensure_active_account()

    now = datetime.now(timezone.utc)
    time_min = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    time_max = (now + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")

    events = []
    page_token = None
    while True:
        tool_input = {
            "time_min": time_min,
            "time_max": time_max,
            "max_results": 50,
        }
        if page_token:
            tool_input["page_token"] = page_token

        resp = client.actions.execute_tool(
            tool_name="googlecalendar_list_events",
            identifier=USER_ID,
            connected_account_id=account_id,
            tool_input=tool_input,
        )
        data = resp.data or {}
        events.extend(data.get("events", []))

        page_token = data.get("next_page_token")
        if not page_token:
            break

    external = []
    for e in events:
        if not _is_external_meeting(e):
            continue
        emails = [
            a["email"]
            for a in e.get("attendees", [])
            if a.get("email")
            and a["email"].rsplit("@", 1)[-1].lower() != INTERNAL_DOMAIN
        ]
        external.append({
            "title": e.get("summary", "(No title)"),
            "start": e["start"]["dateTime"],
            "external_attendees": emails,
        })
    return external


if __name__ == "__main__":
    import json

    meetings = get_external_meetings()
    print(f"Found {len(meetings)} external meeting(s):")
    print(json.dumps(meetings, indent=2))
