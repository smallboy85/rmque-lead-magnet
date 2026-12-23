# rmque-lead-magnet — "The Front Office Tandem" free-guide funnel

Lead magnet: a free 10-page ebook exchanged for the visitor's email.
Self-contained folder — does NOT touch the zero-JS/zero-form marketing sites
(`~/rmque-website`, `~/rmque-agents-website`) or the hub (`:8000`).

## What's here

| File | Role |
|---|---|
| `build_ebook.py` | Designs 10 branded A4 pages with PIL (cosmic bg, pink Sofia / gold Johnny, `agent-avatar.png`) and assembles a real PDF with a dependency-free JPEG writer (no PDF lib needed). Also refreshes `public/ebook-cover.jpg`, `public/agent-avatar.png`, `public/logo.jpg` on every run. |
| `public/index.html` | The opt-in page. Email → `POST /api/subscribe` → success panel with the instant download link. |
| `public/ebook.pdf` | The deliverable (served inline with `Content-Disposition`). |
| `server.py` | stdlib-only server: static files + email capture. Binds `127.0.0.1:8040` (tunnel-only — never expose directly). |

## Run

```bash
~/RM-Que-AI-AutoBot/.venv/bin/python ~/rmque-lead-magnet/build_ebook.py   # rebuild PDF
~/RM-Que-AI-AutoBot/.venv/bin/python ~/rmque-lead-magnet/server.py 8040   # serve
```

Rebuild is idempotent: pages land in `_pages/`, the PDF + cover + assets in `public/`.

## Where the emails go

`~/RM-Que-AI-AutoBot/data/funnel/subscribers.jsonl` — one JSON object per line:

```json
{"id":"…12hex","email":"…","ref":"…referrer or direct","source":"lead-magnet","status":"new","at":"ISO-8601 UTC"}
```

Emails are lowercased, validated (`^[^@\s]+@[^@\s]+\.[^@\s]+$`), truncated to 120 chars.
Invalid → `400` with a friendly message; the page never blocks the download on a third party.

## Public hosting (when wired)

Tunnel pattern, same as the marketing sites:

1. `cloudflared tunnel create <tunnel>` + config yml with ingress → `http://127.0.0.1:8040`
2. `cloudflared tunnel route dns <tunnel> <hostname>` (CF zone side)
3. **Director-side GoDaddy:** A record `<hostname>` → `104.21.45.77` (fallback `172.67.211.58`)
   — see the DNS lessons in `~/AGENTS.md` (never CNAME to `*.cfargotunnel.com`).
4. Verify: `curl --resolve <hostname>:443:104.21.45.77 https://<hostname>/`

## launchd

`com.rmque.leadmagnet.plist` (master copy here; installed copy in `~/Library/LaunchAgents/`)
runs the server at login with KeepAlive. Log: `~/.local/state/lead-magnet/server.log`.

## Guardrails honored (same as all creatives)

No fake testimonials · no invented tandem-bundle price (Sofia's printed tiers only:
₱2,500 Basic / ₱3,000 Cloud; tandem total quoted live by Johnny) · no channel claimed
that isn't live · `→` never typed as a glyph (missing from HelveticaNeue — arrows are
hand-drawn; same rule as `render_pil.py`).
