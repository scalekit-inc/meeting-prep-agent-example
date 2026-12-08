"""Find recent Gmail threads with a contact or their domain."""

import os

from dotenv import load_dotenv
from scalekit.client import ScalekitClient

load_dotenv()

# Must match the Connection name in Scalekit (AgentKit -> Connections -> Gmail).
# Override via the GMAIL_CONNECTION_NAME env var if your dashboard uses a
# different name.
CONNECTOR_NAME = os.environ.get("GMAIL_CONNECTION_NAME", "meeting-prep-gmail")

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
            f"\nGmail is not connected for {USER_ID}.\n"
            f"Authorize at:\n  {link}\n"
            f"Then re-run: python main.py\n"
        )
    return account.id


def _header(headers, name):
    for h in headers:
        if h.get("name", "").lower() == name.lower():
            return h.get("value", "")
    return ""


def lookup_gmail_threads(email, domain):
    """Return up to 10 recent threads from the contact or their domain."""
    account_id = _ensure_active_account()

    resp = client.actions.execute_tool(
        tool_name="gmail_fetch_mails",
        identifier=USER_ID,
        connected_account_id=account_id,
        tool_input={
            "query": f"from:{email} OR from:{domain}",
            "max_results": 10,
        },
    )
    messages = (resp.data or {}).get("messages", [])

    seen = set()
    threads = []
    for msg in messages:
        thread_id = msg.get("threadId", "")
        if not thread_id or thread_id in seen:
            continue
        seen.add(thread_id)

        headers = msg.get("payload", {}).get("headers", [])
        subject = _header(headers, "Subject")
        sender = _header(headers, "From")
        date = _header(headers, "Date")

        thread_resp = client.actions.execute_tool(
            tool_name="gmail_get_thread_by_id",
            identifier=USER_ID,
            connected_account_id=account_id,
            tool_input={"thread_id": thread_id},
        )
        thread_messages = (thread_resp.data or {}).get("messages", [])

        threads.append({
            "subject": subject,
            "sender": sender,
            "date": date,
            "snippets": [m.get("snippet", "") for m in thread_messages],
        })

    return threads


if __name__ == "__main__":
    import json
    import sys

    email = sys.argv[1] if len(sys.argv) > 1 else "jane@example.com"
    print(json.dumps(lookup_gmail_threads(email, email.rsplit("@", 1)[-1]), indent=2))
