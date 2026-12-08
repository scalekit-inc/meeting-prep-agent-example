"""Orchestrator: pull external meetings, gather context, generate and deliver a brief."""

import os
from datetime import datetime, timezone

from dotenv import load_dotenv
load_dotenv()

from dateutil import parser as dateutil_parser
from scalekit.client import ScalekitClient

from deliver_brief import deliver_brief
from filter_meetings import CONNECTOR_NAME as CALENDAR_CONNECTOR
from filter_meetings import get_external_meetings
from generate_brief import generate_brief
from lookup_contact import CONNECTOR_NAME as HUBSPOT_CONNECTOR
from lookup_contact import lookup_contact
from lookup_gmail import CONNECTOR_NAME as GMAIL_CONNECTOR
from lookup_gmail import lookup_gmail_threads
from lookup_slack import CONNECTOR_NAME as SLACK_CONNECTOR
from lookup_slack import find_company_in_slack

_scalekit = ScalekitClient(
    env_url=os.environ["SCALEKIT_ENVIRONMENT_URL"],
    client_id=os.environ["SCALEKIT_CLIENT_ID"],
    client_secret=os.environ["SCALEKIT_CLIENT_SECRET"],
)
_USER_ID = os.environ["SCALEKIT_USER_ID"]

CONNECTORS = [
    ("Google Calendar", CALENDAR_CONNECTOR),
    ("HubSpot", HUBSPOT_CONNECTOR),
    ("Gmail", GMAIL_CONNECTOR),
    ("Slack", SLACK_CONNECTOR),
]


def log(msg):
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    print(f"[{ts}] {msg}")


def check_all_connectors():
    """Check every connector up front. If any need auth, print all links and exit."""
    missing = []
    for label, connector_name in CONNECTORS:
        resp = _scalekit.actions.get_or_create_connected_account(
            connection_name=connector_name,
            identifier=_USER_ID,
        )
        if resp.connected_account.status != "ACTIVE":
            link = _scalekit.actions.get_authorization_link(
                connection_name=connector_name,
                identifier=_USER_ID,
            ).link
            missing.append((label, link))

    if missing:
        print("\nThe following connectors need authorization. Open each link, authorize, then re-run `python main.py`.\n")
        for label, link in missing:
            print(f"  {label}:\n    {link}\n")
        raise SystemExit(1)


def _derive_company_name(contact, domain):
    """Pick the cleanest company label we have for this attendee."""
    return (
        contact.get("company")
        or contact.get("company_name")
        or domain.split(".")[0].capitalize()
    )


def _derive_contact_name(contact, email):
    name = f"{contact.get('firstname', '')} {contact.get('lastname', '')}".strip()
    return name or email


def process_meeting(meeting):
    title = meeting["title"]
    start = meeting["start"]
    if not meeting.get("external_attendees"):
        log(f"SKIP {title} — no external attendees found")
        return
    email = meeting["external_attendees"][0]
    domain = email.rsplit("@", 1)[-1]

    log(f"START {title}")

    log(f"  HubSpot lookup for {email}...")
    contact = lookup_contact(email)

    log("  Gmail thread search...")
    gmail_threads = lookup_gmail_threads(email, domain)

    company_name = _derive_company_name(contact, domain)
    log(f"  Slack channel search for '{company_name}'...")
    slack_messages = find_company_in_slack(company_name)

    log("  Generating brief...")
    brief = generate_brief({
        "meeting": meeting,
        "contact": contact,
        "gmail_threads": gmail_threads,
        "slack_messages": slack_messages,
    })

    contact_name = _derive_contact_name(contact, email)
    meeting_date = dateutil_parser.parse(start).strftime("%b %d")

    log("  Delivering brief...")
    deliver_brief(
        meeting_title=title,
        brief=brief,
        contact_name=contact_name,
        company_name=company_name,
        meeting_date=meeting_date,
    )

    log(f"DONE {title}")


def main():
    log("Checking Scalekit connector status...")
    check_all_connectors()

    log("Fetching external meetings in the next 48 hours...")
    meetings = get_external_meetings()

    if not meetings:
        log("No external meetings found. Exiting.")
        return

    log(f"Found {len(meetings)} external meeting(s).")
    for meeting in meetings:
        try:
            process_meeting(meeting)
        except Exception as e:
            log(f"ERROR processing '{meeting.get('title', '?')}': {e}")

    log("All meetings processed.")


if __name__ == "__main__":
    main()
