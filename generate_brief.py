"""Turn the gathered context into a short, four-section meeting brief."""

import json
import os
import time

from anthropic import Anthropic, APIStatusError
from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 1500  # ~350 words of output, well under the cap

# Wait schedule (seconds) between attempts when Anthropic returns 529 overloaded.
# 3 retries total, exponential backoff.
OVERLOAD_BACKOFFS = [10, 20, 40]

PROMPT_TEMPLATE = """You are a meeting prep assistant. Write a tight pre-meeting brief in exactly four sections. Stay under 350 words total.

Use this structure, with these exact section headers:

## Quick Facts
Two or three lines:
- Contact's role and company (from HubSpot or the email signature).
- HubSpot status: include the `hubspot_url` link if present in context; otherwise write "No HubSpot record".
- Relationship signal: "Existing contact" if HubSpot has a record, otherwise "Cold contact".

## Email History
Two or three bullets summarizing recent Gmail threads — themes, open questions, commitments. If there are no threads, write "No emails on file."

## Slack Context
Two or three bullets summarizing recent internal Slack discussion in the matched channel. If no channel matched, write "No Slack channel found."

## Talking Points
Three to five specific, conversation-ready talking points based on the context above. No generic advice.

Rules:
- Be specific. Reference real email subjects, names, dates from the context.
- If a section has no data, say so in one line and move on.
- Do not repeat the contact name, company, or meeting date as a top-level header — they go in the page title.

Context (JSON):
{context_json}
"""


def generate_brief(context):
    """
    Generate a meeting brief from the provided context.

    Args:
        context: dict with keys `meeting`, `contact`, `gmail_threads`, `slack_messages`.

    Returns:
        Brief text as a markdown string.
    """
    # max_retries=0 disables the SDK's built-in retries; we manage the backoff ourselves.
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], max_retries=0)
    context_json = json.dumps(context, indent=2, default=str)
    prompt = PROMPT_TEMPLATE.format(context_json=context_json)

    for attempt in range(len(OVERLOAD_BACKOFFS) + 1):
        try:
            message = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                messages=[{"role": "user", "content": prompt}],
            )
            return message.content[0].text
        except APIStatusError as e:
            if e.status_code != 529 or attempt == len(OVERLOAD_BACKOFFS):
                raise
            wait = OVERLOAD_BACKOFFS[attempt]
            print(
                f"  Anthropic 529 overloaded. Retrying in {wait}s "
                f"(retry {attempt + 1}/{len(OVERLOAD_BACKOFFS)})..."
            )
            time.sleep(wait)


if __name__ == "__main__":
    sample = {
        "meeting": {
            "title": "Acme - Discovery call",
            "start": "2026-05-22T15:00:00Z",
            "external_attendees": ["jane@acme.com"],
        },
        "contact": {
            "source": "contact",
            "firstname": "Jane",
            "lastname": "Doe",
            "email": "jane@acme.com",
            "company": "Acme Inc",
            "hubspot_url": "https://app.hubspot.com/contacts/123",
        },
        "gmail_threads": [],
        "slack_messages": None,
    }
    print(generate_brief(sample))
