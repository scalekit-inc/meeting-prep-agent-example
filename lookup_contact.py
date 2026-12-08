"""Look up a meeting attendee in HubSpot. Falls back to company-by-domain."""

import os

from dotenv import load_dotenv
from scalekit.client import ScalekitClient

load_dotenv()

# Must match the Connection name in Scalekit (AgentKit -> Connections -> HubSpot).
# Override via the HUBSPOT_CONNECTION_NAME env var if your dashboard uses a
# different name.
CONNECTOR_NAME = os.environ.get("HUBSPOT_CONNECTION_NAME", "meeting-prep-hubspot")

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
            f"\nHubSpot is not connected for {USER_ID}.\n"
            f"Authorize at:\n  {link}\n"
            f"Then re-run: python main.py\n"
        )
    return account.id


def _company_by_domain(account_id, domain):
    resp = client.actions.execute_tool(
        tool_name="hubspot_companies_search",
        identifier=USER_ID,
        connected_account_id=account_id,
        tool_input={"query": domain},
    )
    data = resp.data or {}
    if data.get("total", 0) > 0:
        return data["results"][0].get("properties", {}).get("name", "") or ""
    return ""


def lookup_contact(email):
    """
    Returns a dict describing the attendee, keyed by `source`:
      - "contact"    : matched a HubSpot contact by email
      - "company"    : no contact match, but matched a company by email domain
      - "not_found"  : neither matched
    """
    account_id = _ensure_active_account()
    domain = email.rsplit("@", 1)[-1]

    contact_resp = client.actions.execute_tool(
        tool_name="hubspot_contacts_search",
        identifier=USER_ID,
        connected_account_id=account_id,
        tool_input={
            "query": email,
            "properties": ["firstname", "lastname", "email", "company", "hs_object_id"],
        },
    )
    data = contact_resp.data or {}

    if data.get("total", 0) > 0:
        props = data["results"][0].get("properties", {}) or {}
        hs_id = props.get("hs_object_id", "") or ""
        company = props.get("company") or _company_by_domain(account_id, domain)

        return {
            "source": "contact",
            "firstname": props.get("firstname", "") or "",
            "lastname": props.get("lastname", "") or "",
            "email": props.get("email", "") or email,
            "company": company,
            "hubspot_url": f"https://app.hubspot.com/contacts/{hs_id}" if hs_id else "",
        }

    company = _company_by_domain(account_id, domain)
    if company:
        return {"source": "company", "company": company, "domain": domain}

    return {"source": "not_found", "domain": domain}


if __name__ == "__main__":
    import json
    import sys

    email = sys.argv[1] if len(sys.argv) > 1 else "jane@example.com"
    print(json.dumps(lookup_contact(email), indent=2))
