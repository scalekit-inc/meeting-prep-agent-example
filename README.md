# Meeting Prep Agent

A Python agent that scans your Google Calendar for upcoming external meetings, pulls relevant context from HubSpot, Gmail, and Slack, then generates a pre-meeting brief with Claude and posts it to Slack. Built on the [Scalekit Python SDK](https://pypi.org/project/scalekit-sdk-python/) so you never write OAuth code yourself.

This is a reference implementation with six small modules you can read end-to-end and adapt to your own stack.

## How it works

```
main.py
  -> filter_meetings.py     # Google Calendar: external meetings in next 48h
  -> for each meeting:
       -> lookup_contact.py # HubSpot: contact by email, fallback to company by domain
       -> lookup_gmail.py   # Gmail: recent threads from contact/domain
       -> lookup_slack.py   # Slack: find channel by company name, fetch last 20 messages
       -> generate_brief.py # Anthropic SDK call (claude-sonnet-4-6)
       -> deliver_brief.py  # Print to terminal + send Slack notification
```

Meetings run one at a time. No database, no scheduler, no background process. Just run `python main.py` whenever you want a fresh brief.

## Architecture

```mermaid
flowchart TD
    User(["$ python main.py"])

    subgraph pipeline["Agent pipeline"]
        A["filter_meetings.py\nExternal meetings in next 48 h"]
        B["lookup_contact.py · lookup_gmail.py · lookup_slack.py\nHubSpot contact · Gmail threads · Slack messages"]
        C["generate_brief.py\nMarkdown brief via claude-sonnet-4-6"]
        D["deliver_brief.py\nFormat & send"]
    end

    subgraph sk["Scalekit"]
        oauth["OAuth token store\nPer-user · auto-refresh · no secrets in code"]
    end

    GCal[("Google Calendar")]
    HS[("HubSpot")]
    GM[("Gmail")]
    SL[("Slack")]
    ANT[("Anthropic API")]

    Term[/"Terminal output"/]
    SlackCh[/"Slack channel"/]

    User --> A --> B --> C --> D
    A <--> oauth <--> GCal
    B <--> oauth
    oauth <--> HS & GM & SL
    C <--> ANT
    D --> Term
    D <--> oauth
    oauth --> SlackCh
```

## Prerequisites

Before you start, make sure you have:

- A [Scalekit account](https://app.scalekit.com): free to sign up
- Python 3.11+
- An [Anthropic API key](https://console.anthropic.com/account/keys)
- Access to authorize apps in Google Calendar, Gmail, HubSpot, and Slack

## 1. Set up your Scalekit connectors

Open the [Scalekit dashboard](https://app.scalekit.com) and grab your API credentials from **Developers → Settings → API Credentials**. You'll need:

- `SCALEKIT_ENVIRONMENT_URL`
- `SCALEKIT_CLIENT_ID`
- `SCALEKIT_CLIENT_SECRET`

Next, create a connection for each service. Go to **AgentKit → Connections → Create Connection**, pick a provider, and give it a name. The agent looks up connections by name, so the name you set in the dashboard needs to match what's in your `.env`. The defaults are:

| Provider        | Default connection name        | Env var to override        | Used in                               |
| --------------- | ------------------------------ | -------------------------- | ------------------------------------- |
| Google Calendar | `meeting-prep-google-calendar` | `CALENDAR_CONNECTION_NAME` | `filter_meetings.py`                  |
| HubSpot         | `meeting-prep-hubspot`         | `HUBSPOT_CONNECTION_NAME`  | `lookup_contact.py`                   |
| Gmail           | `meeting-prep-gmail`           | `GMAIL_CONNECTION_NAME`    | `lookup_gmail.py`                     |
| Slack           | `meeting-prep-slack`           | `SLACK_CONNECTION_NAME`    | `lookup_slack.py`, `deliver_brief.py` |

Here's what to configure for each one:

1. **Google Calendar**: choose Google Calendar. Scalekit pre-configures the `calendar.readonly` scope. Save.
2. **HubSpot**: choose HubSpot. Scalekit sets up the OAuth app. `contacts` and `companies` read access is enough. Save.
3. **Gmail**: choose Gmail. The default `gmail.readonly` scope is all you need. Save.
4. **Slack**: choose Slack. Set scopes: `channels:read`, `groups:read`, `channels:history`, `groups:history`, `chat:write`. Save.

You don't need to authorize any of these yet: the first run will print a link for each one.

## 2. Install and configure

```bash
git clone https://github.com/scalekit-inc/meeting-prep-agent-example.git
cd meeting-prep-agent-example

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt

cp .env.example .env
```

Now open `.env` and fill in your values:

| Variable                        | What to put here                                                   |
| ------------------------------- | ------------------------------------------------------------------ |
| `SCALEKIT_ENVIRONMENT_URL`      | Your Scalekit environment URL (from API Credentials)               |
| `SCALEKIT_CLIENT_ID`            | Scalekit client ID                                                 |
| `SCALEKIT_CLIENT_SECRET`        | Scalekit client secret                                             |
| `SCALEKIT_USER_ID`              | Your work email: this is how Scalekit ties tokens to you          |
| `ANTHROPIC_API_KEY`             | Your Anthropic API key                                             |
| `SLACK_NOTIFICATION_CHANNEL_ID` | The channel ID where briefs get posted (starts with `C` or `G`)   |

> **Tip:** The agent treats any meeting attendee whose email domain doesn't match yours as "external". So if you set `SCALEKIT_USER_ID=you@yourcompany.com`, anyone from outside `yourcompany.com` triggers a brief.

If your Scalekit dashboard connection names are different from the defaults above, add the optional overrides too:

| Variable                   | Default                        |
| -------------------------- | ------------------------------ |
| `CALENDAR_CONNECTION_NAME` | `meeting-prep-google-calendar` |
| `HUBSPOT_CONNECTION_NAME`  | `meeting-prep-hubspot`         |
| `GMAIL_CONNECTION_NAME`    | `meeting-prep-gmail`           |
| `SLACK_CONNECTION_NAME`    | `meeting-prep-slack`           |

## 3. Run it

```bash
python main.py
```

### First run: authorize each service

The first time you run it, the agent checks whether each connector is authorized. If any aren't, it prints a link for each one and exits:

```
The following connectors need authorization. Open each link, authorize, then re-run `python main.py`.

  Google Calendar:
    https://auth.<your-env>.scalekit.dev/sso/v1/oauth/.../authorize?...

  HubSpot:
    https://auth.<your-env>.scalekit.dev/sso/v1/oauth/.../authorize?...

  Gmail:
    https://auth.<your-env>.scalekit.dev/sso/v1/oauth/.../authorize?...

  Slack:
    https://auth.<your-env>.scalekit.dev/sso/v1/oauth/.../authorize?...
```

Open each URL, complete the OAuth flow, then run `python main.py` again. Scalekit stores the refresh tokens, so you only have to do this once.

## 4. What you'll see

### Terminal output

```
[2026-05-21 18:02:11 UTC] Checking Scalekit connector status...
[2026-05-21 18:02:13 UTC] Fetching external meetings in the next 48 hours...
[2026-05-21 18:02:13 UTC] Found 1 external meeting(s).
[2026-05-21 18:02:13 UTC] START Acme - Discovery
[2026-05-21 18:02:13 UTC]   HubSpot lookup for jane@acme.com...
[2026-05-21 18:02:14 UTC]   Gmail thread search...
[2026-05-21 18:02:16 UTC]   Slack channel search for 'Acme Inc'...
[2026-05-21 18:02:18 UTC]   Generating brief...
[2026-05-21 18:02:23 UTC]   Delivering brief...

============================================================
Brief for Acme Inc - Jane Doe - May 22
============================================================
## Quick Facts
- Role: VP Engineering at Acme Inc
- HubSpot: https://app.hubspot.com/contacts/12345
- Relationship signal: Existing contact

## Email History
- Jane raised a question about SSO pricing in last week's thread "Re: Acme - Q3 rollout".
- Open commitment: send revised quote by Friday (thread "Quote follow-up", May 18).

## Slack Context
- Internal channel #acme-deal: solutions team flagged Acme's IdP is Okta; integration ~3 days.
- Contract length discussion: Acme pushed for 1-yr term over 2-yr.

## Talking Points
- Walk through the revised SSO + SCIM bundle pricing.
- Confirm Okta integration timeline and blockers.
- Reopen the 2-yr vs 1-yr term discussion.
- Ask about Acme's Q3 rollout calendar.
============================================================

[2026-05-21 18:02:24 UTC] DONE Acme - Discovery
[2026-05-21 18:02:24 UTC] All meetings processed.
```

### Slack notification

The same brief lands in whatever channel you set as `SLACK_NOTIFICATION_CHANNEL_ID`:

> **Meeting brief: Acme - Discovery (May 22)**
> _Contact: Jane Doe · Company: Acme Inc_
>
> ## Quick Facts
> ...

## Adapting it to your stack

- **Add a new connector.** Create the connection in Scalekit, then add a `lookup_*.py` that mirrors the existing ones (`get_or_create_connected_account` → `execute_tool` → read `resp.data`). Wire it into `process_meeting()` in `main.py`. The [Scalekit connector catalog](https://docs.scalekit.com/agentkit/connectors/) has all the tool names.
- **Change the brief format.** Edit `PROMPT_TEMPLATE` in `generate_brief.py`. It returns plain markdown, so nothing else needs to change.
- **Swap the LLM.** `generate_brief.py` uses the Anthropic SDK. Replace the client with OpenAI or any other provider; the rest of the pipeline doesn't care.
- **Run on a schedule.** Point `cron` or a GitHub Actions workflow at `python main.py`. It's safe to run repeatedly within a 48-hour window, but it doesn't deduplicate across runs. Add a simple state file if you only want each meeting briefed once.

## Troubleshooting

| Symptom | What to do |
| ------- | ---------- |
| `KeyError: 'SCALEKIT_ENVIRONMENT_URL'` | You haven't filled in `.env` yet: copy `.env.example` to `.env` and add your values. |
| `ConnectionError` on startup | The Scalekit client connects at startup. Double-check `SCALEKIT_ENVIRONMENT_URL` for typos and make sure your environment is reachable. |
| Connector keeps showing "not active" | Open the authorization link in the same browser where you're logged into your Scalekit account, complete the flow, then run again. |
| No external meetings found | The agent only looks 48 hours ahead and skips meetings where everyone shares your email domain. Try adding an external attendee to a test calendar event. |
| Slack notification didn't arrive | The Slack bot needs to be a member of the target channel. Re-invite it from inside Slack if needed. |
| `SLACK_NOTIFICATION_CHANNEL_ID` error | The value needs to start with `C` (public channel) or `G` (private channel), not `U` (user) or `D` (DM). Open the channel in Slack → About → scroll to the bottom to find the right ID. |

