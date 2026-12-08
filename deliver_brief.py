"""Print the brief to the terminal and notify a Slack channel."""

import os

from dotenv import load_dotenv
from scalekit.client import ScalekitClient

load_dotenv()

# Re-use the Slack connection set up for lookups.
CONNECTOR_NAME = os.environ.get("SLACK_CONNECTION_NAME", "meeting-prep-slack")

client = ScalekitClient(
    env_url=os.environ["SCALEKIT_ENVIRONMENT_URL"],
    client_id=os.environ["SCALEKIT_CLIENT_ID"],
    client_secret=os.environ["SCALEKIT_CLIENT_SECRET"],
)

USER_ID = os.environ["SCALEKIT_USER_ID"]


def _ensure_active_account():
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
            f"\nSlack is not connected for {USER_ID}.\n"
            f"Authorize at:\n  {link}\n"
            f"Then re-run: python main.py\n"
        )
    return account.id


def deliver_brief(meeting_title, brief, contact_name, company_name, meeting_date):
    """Print the brief and post it to Slack."""
    slack_channel_id = os.environ["SLACK_NOTIFICATION_CHANNEL_ID"]
    # Slack channel IDs start with C (public) or G (private). User IDs (U), DM
    # IDs (D), and bot/workflow IDs would silently route the brief to the wrong place.
    if not slack_channel_id.startswith(("C", "G")):
        raise ValueError(
            f"SLACK_NOTIFICATION_CHANNEL_ID must start with C or G (got {slack_channel_id!r})"
        )

    header = f"Brief for {company_name} - {contact_name} - {meeting_date}"
    divider = "=" * max(len(header), 60)

    print("\n" + divider)
    print(header)
    print(divider)
    print(brief)
    print(divider + "\n")

    account_id = _ensure_active_account()
    slack_text = (
        f"*Meeting brief:* {meeting_title} ({meeting_date})\n"
        f"_Contact: {contact_name} · Company: {company_name}_\n\n"
        f"{brief}"
    )
    client.actions.execute_tool(
        tool_name="slack_send_message",
        identifier=USER_ID,
        connected_account_id=account_id,
        tool_input={"channel": slack_channel_id, "text": slack_text},
    )
