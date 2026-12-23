#!/usr/bin/env python
"""Lead-magnet funnel server — stdlib only, no dependencies.

Serves the opt-in page + ebook from public/ and captures submitted emails
to the hub's canonical funnel store (data/funnel/subscribers.jsonl) so all
leads live in one place next to funnel_data.py's leads.json.

Run:  ~/RM-Que-AI-AutoBot/.venv/bin/python server.py [port]
      (default port 8040)
"""
import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PUBLIC = HERE / "public"
SUBSCRIBERS = Path(
    os.path.expanduser("~/RM-Que-AI-AutoBot/data/funnel/subscribers.jsonl")
)

# Anna's listing analyzer lives in the hub's seller_copilot package. Importing
# `analyzer` only pulls re + safety + schemas (pydantic) — no DB, no network,
# so the public audit never touches the business data.
sys.path.insert(0, os.path.expanduser("~/RM-Que-AI-AutoBot"))
from seller_copilot import analyzer as anna_analyzer  # noqa: E402

MIME = {
    ".html": "text/html; charset=utf-8",
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
}

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def now_iso():
    return datetime.now(timezone.utc).isoformat()


class Handler(BaseHTTPRequestHandler):
    server_version = "RMQueLeadMagnet/1.0"

    # ── static files ──────────────────────────────────────────────────────
    # A client who copies the link with any typo, truncation, or extra
    # characters must never hit a dead 404: unknown paths bounce to the
    # opt-in page, and /guide is the short link to the ebook download.
    SHORTCUTS = {"/guide", "/ebook", "/download"}
    # Pretty paths -> real files in public/
    PAGES = {"/audit": "/audit.html"}

    def _redirect(self, location):
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _serve(self, path):
        if path in ("", "/"):
            path = "/index.html"
        safe = Path(path).as_posix().lstrip("/")
        target = (PUBLIC / safe).resolve()
        if not str(target).startswith(str(PUBLIC.resolve())) or not target.is_file():
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"404 Not Found")
            return
        mime = MIME.get(target.suffix.lower(), "application/octet-stream")
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-cache")  # CF edge: never hold a stale copy
        self.send_header("Content-Length", str(len(data)))
        if target.suffix.lower() == ".pdf":
            self.send_header(
                "Content-Disposition",
                "attachment; filename=\"The-Front-Office-Tandem.pdf\"",
            )
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/") or "/"
        if path in self.SHORTCUTS:
            self._serve("/ebook.pdf")  # short link serves the guide directly
            return
        if path in self.PAGES:
            self._serve(self.PAGES[path])
            return
        if path != "/":
            target = (PUBLIC / Path(path).as_posix().lstrip("/")).resolve()
            if not (str(target).startswith(str(PUBLIC.resolve())) and target.is_file()):
                self._redirect("/")  # mangled/truncated link → opt-in page
                return
        self._serve(path)

    # ── email capture + free listing audit ────────────────────────────────
    def do_POST(self):
        route = self.path.split("?")[0]
        if route == "/api/audit":
            self._handle_audit()
            return
        if route != "/api/subscribe":
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"404 Not Found")
            return
        try:
            payload = self._read_json_body()
        except (ValueError, json.JSONDecodeError):
            self._json(400, {"ok": False, "error": "Bad request body."})
            return
        email = str(payload.get("email", "")).strip().lower()[:120]
        ref = str(payload.get("ref", "unknown")).strip()[:80] or "unknown"
        source = str(payload.get("source", "lead-magnet")).strip()[:80]
        if not EMAIL_RE.match(email):
            self._json(400, {"ok": False, "error": "Please enter a valid email address."})
            return
        record = {
            "id": uuid.uuid4().hex[:12],
            "email": email,
            "ref": ref,
            "source": source,
            "status": "new",
            "at": now_iso(),
        }
        SUBSCRIBERS.parent.mkdir(parents=True, exist_ok=True)
        with SUBSCRIBERS.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        total = sum(1 for _ in SUBSCRIBERS.open(encoding="utf-8"))
        self._json(
            200,
            {"ok": True, "id": record["id"], "subscribers": total,
             "download": "/guide"},
        )

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw.decode("utf-8") or "{}")

    def _handle_audit(self):
        """Free listing audit: Anna's real analyzer, pure — no DB, no storage.

        Mirrors anna_tools.audit_listing's paste path (first line = name,
        first ₱/PHP amount = price) without creating any workspace record.
        """
        try:
            payload = self._read_json_body()
        except (ValueError, json.JSONDecodeError):
            self._json(400, {"ok": False, "error": "Bad request body."})
            return
        listing = str(payload.get("listing", ""))[:8000]
        if len(listing.strip()) < 10:
            self._json(400, {"ok": False, "error": "Paste the listing text — Anna needs the title or description to audit it."})
            return
        lines = [ln.strip() for ln in listing.strip().splitlines() if ln.strip()]
        name = lines[0][:200] if lines else "Untitled product"
        description = "\n".join(lines[1:])[:8000] if len(lines) > 1 else ""
        price = None
        m = re.search(r"(?:₱|php\s?|p)\s?([0-9][0-9,]*(?:\.[0-9]{1,2})?)",
                      listing, re.IGNORECASE)
        if m:
            try:
                price = float(m.group(1).replace(",", ""))
            except ValueError:
                price = None
        result = anna_analyzer.analyze_listing(
            name=name, category="general", description=description,
            attributes={}, price=price, shipping_policy=None,
            returns_policy=None, warranty_policy=None,
        )
        checks = [c for c in result.get("checks", []) if c.status != "pass"]
        checks.sort(key=lambda c: 0 if c.status == "fail" else 1)
        top_fixes = [{"check": c.label, "status": c.status, "detail": c.detail}
                     for c in checks][:5]
        self._json(200, {
            "ok": True,
            "score": result.get("score", 0),
            "verdict": ("strong" if result["score"] >= 80
                        else "decent" if result["score"] >= 60
                        else "needs work" if result["score"] >= 40
                        else "weak"),
            "product_name": name,
            "top_fixes": top_fixes,
            "strengths": result.get("strengths", []),
        })

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        sys.stdout.write("[lead-magnet] " + (fmt % args) + "\n")


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8040
    print(f"Serving {PUBLIC} on http://127.0.0.1:{port}")
    print(f"Emails -> {SUBSCRIBERS}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
