"""Find a Slack channel whose name matches the company, then return its recent messages."""

import os
import re

from dotenv import load_dotenv
from scalekit.client import ScalekitClient

load_dotenv()

# Must match the Connection name in Scalekit (AgentKit -> Connections -> Slack).
# Override via the SLACK_CONNECTION_NAME env var if your dashboard uses a
# different name.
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


def _normalize(name):
    return name.lower().replace(" ", "").replace("-", "").replace("_", "")


def _strip_user_mentions(text):
    return re.sub(r"<@U[A-Z0-9]+>", "@user", text or "")


def find_company_in_slack(company_name):
    """
    Find the first Slack channel whose name contains `company_name`,
    return the last 20 messages from it. Returns None if no match.
    """
    if not company_name:
        return None

    account_id = _ensure_active_account()
    needle = _normalize(company_name)

    channels_resp = client.actions.execute_tool(
        tool_name="slack_list_channels",
        identifier=USER_ID,
        connected_account_id=account_id,
        tool_input={"types": "private_channel,public_channel", "limit": 1000},
    )
    channels = (channels_resp.data or {}).get("channels", [])

    match = next(
        (ch for ch in channels if needle in _normalize(ch.get("name", ""))),
        None,
    )
    if not match:
        return None

    history_resp = client.actions.execute_tool(
        tool_name="slack_fetch_conversation_history",
        identifier=USER_ID,
        connected_account_id=account_id,
        tool_input={"channel": match["id"], "limit": 20},
    )
    messages = (history_resp.data or {}).get("messages", [])

    return {
        "channel_name": match.get("name", ""),
        "messages": [_strip_user_mentions(m.get("text", "")) for m in messages],
    }


if __name__ == "__main__":
    import json
    import sys

    company = sys.argv[1] if len(sys.argv) > 1 else "acme"
    print(json.dumps(find_company_in_slack(company), indent=2))
