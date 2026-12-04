# BestVenue.ai architecture

The same file is kept in both repos, `bestvenue-site` and `bestvenue-api`. Change both together.

## The map

```mermaid
flowchart LR
  subgraph People
    P[Planner]
    V[Venue]
    T[BestVenue.ai team]
  end

  subgraph Site["bestvenue.ai · repo bestvenue-site · Render static site"]
    Q["/us/florida/miami/start/<br/>quiz"]
    M["/m/<br/>planner's venues"]
    VP["/venues/<br/>venue portal"]
    PA["/partners/<br/>list your space"]
    AD["/admin/<br/>team admin"]
    HP["/ and city pages"]
  end

  subgraph API["api.bestvenue.ai · repo bestvenue-api · Render web service (Node)"]
    E["entry: GET ?a= / POST JSON<br/>(same shape as the old Apps Script)"]
    F["features: leads, matching, offers,<br/>accounts, billing, pages, admin, checks"]
    J["timed jobs (inside the service)<br/>inbox 10 min · frequent 15 min<br/>daily 7am · nightly 3am NY"]
    W["/stripe/webhook"]
    H["/health · /health/setup"]
  end

  DB[("Render Postgres<br/>all data")]

  subgraph Outside["Outside services"]
    GM["Gmail API<br/>info@bestvenue.ai"]
    GP["Google Places"]
    AI["Anthropic<br/>match refinement, floor plans, feel tags"]
    ST["Stripe<br/>venue payments"]
    IN["Instantly<br/>cold outreach to unclaimed venues"]
    BN["Bunny<br/>floorplans/ · uploads/"]
  end

  FW["Old Apps Script address<br/>forwarder only, no data"]

  P --> Q & M
  V --> VP & PA
  T --> AD
  Q & M & VP & PA & AD -->|"fetch"| E
  E --> F
  J --> F
  F <--> DB
  F --> GM & GP & AI & BN
  F <-->|"API"| ST
  F <-->|"API, polled every 15 min"| IN
  ST -->|"payment events"| W --> F
  GM -->|"emails with signed links"| P & V
  IN -->|"emails"| V
  FW -->|"old links"| E
```

## Who does what

| Part | Where | What it holds |
| --- | --- | --- |
| Front end | `bestvenue.ai`, repo `bestvenue-site`, branch `main` | Pages only. Built into `public/`; goes live a minute or two after a push. No data, no secrets (the site token in the page is public by design). |
| Backend | `api.bestvenue.ai`, repo `bestvenue-api`, branch `main` | Every rule: matching, offers, claims, billing, emails, timed jobs. |
| Database | Render Postgres, linked to the backend | Leads, matches, venues and profiles, accounts, offers, statements, email templates, settings, activity. |
| Settings and secrets | Render: env group `bestvenue_shared` plus the service's own variables | Keys and switches. Environment wins over the settings table, which the admin edits. |
| Files | Bunny storage zone: `floorplans/`, `uploads/` | Venue floor plans and onboarding uploads. |
| Forwarder | The old Apps Script project | Passes old email links and old page copies to `api.bestvenue.ai`. Code only. |

## Main flows

1. **Planner enquiry:** quiz → `api` saves the lead → matching (scores, then AI refinement) → offers go straight to the top 5 venues → planner gets "We're reaching out to your top N matches" → wave 2 after 24 working hours if needed.
2. **Venue answers:** offer email → portal (`/venues/`) or claim link → interested / not → planner is told.
3. **Billing:** venue saves a card through Stripe Checkout → monthly statement (daily job) → charge → Stripe webhook confirms.
4. **Replies and unsubscribes:** the inbox job reads `info@` through Gmail; the frequent job reads Instantly replies and unsubscribes through its API.
5. **Team:** `/admin/` reads and edits everything through the same `api`.

## Where to change what

| To change | Edit |
| --- | --- |
| Page look or copy | `bestvenue-site/source/templates/*`, run `source/build.py`, commit `public/` |
| Email wording | Admin, Templates (stored in Postgres). Defaults: `bestvenue-api/src/email/defaults.json` |
| Matching rules | `bestvenue-api/src/core/` (`score.js`, `allocate.js`, `constants.js`); tunable numbers in Admin, Settings |
| Timed jobs | `bestvenue-api/src/jobs.js` |
| A key or switch | Render, environment |

## Checks and recovery

- `https://api.bestvenue.ai/health`: database, test mode, each job's last run.
- `https://api.bestvenue.ai/health/setup`: which keys are set (yes or no only) and a live Bunny test.
- `TEST_MODE=on` sends every email to the team inbox and charges nothing.
- Backups: Render keeps 3 days of point-in-time recovery. On top of that, the nightly job writes an encrypted copy of every table to Bunny `backups/` and keeps 35 days. Restore: `node scripts/restore-backup.js`.
- Alerts: Render emails on failed deploys and failed health checks (`/health`). The backend emails `TEAM_EMAIL` when a timed job fails (at most once every 6 hours per job).
- Rollback steps: `bestvenue-api/docs/RUNBOOK.md`.
