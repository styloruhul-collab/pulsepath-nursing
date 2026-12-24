#!/usr/bin/env python3
"""PulsePath Research Agent — Direct Official Govt Portal Monitor (Zero Dependencies).

Polls official government and autonomous institute recruitment HTML pages directly
to catch nursing officer, staff nurse, GNM, ANM, CHO & CMOH PDF notices before
news websites even cover them.

Safety & politeness:
- Normal browser-independent bot User-Agent, strict 10s timeout.
- Never attempts to bypass CAPTCHAs, logins, or anti-bot walls; unreachable pages
  are skipped cleanly and logged.
- Stores raw discoveries in data/pending_candidates.json so the Verify Agent
  scores, validates, and deduplicates them before anything is published or posted.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import ssl
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
USER_AGENT = "PulsePathResearchAgent/1.0 (+https://pulsepath-nursing.netlify.app)"

OFFICIAL_WATCHLIST = [
    {
        "id": "wbhealth-career",
        "name": "WB Health Career & CMOH (Swasthya Bhawan)",
        "url": "https://www.wbhealth.gov.in/pages/career",
        "state": "West Bengal",
        "priority": True,
        "employment_type": "Contractual Govt",
    },
    {
        "id": "aiims-exams-recruitments",
        "name": "AIIMS Exams Recruitments",
        "url": "https://www.aiimsexams.ac.in/info/Recruitments_new.html",
        "state": "All India",
        "priority": False,
        "employment_type": "Semi-Govt / Autonomous",
    },
    {
        "id": "jipmer-jobs",
        "name": "JIPMER Puducherry Jobs",
        "url": "https://jipmer.edu.in/announcement/jobs",
        "state": "Puducherry / Tamil Nadu",
        "priority": False,
        "employment_type": "Semi-Govt / Autonomous",
    },
    {
        "id": "esic-recruitments",
        "name": "ESIC Recruitments",
        "url": "https://www.esic.gov.in/recruitments",
        "state": "All India",
        "priority": False,
        "employment_type": "Permanent Govt",
    },
    {
        "id": "tn-mrb-notifications",
        "name": "Tamil Nadu MRB Notifications",
        "url": "https://www.mrb.tn.gov.in/notifications.html",
        "state": "Tamil Nadu",
        "priority": False,
        "employment_type": "Contractual Govt",
    },
]

NURSING_KEYWORDS = (
    "nurse", "nursing", "norcet", "gnm", "anm", "cho",
    "community health officer", "midwif", "staff nurse", "sister",
    "paramedical", "nursing tutor", "matron", "cmoh", "dhfws",
)

CAPTCHA_MARKERS = ("captcha", "cloudflare", "cf-turnstile", "verify you are human")


class LinkExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            ad = dict(attrs)
            href = (ad.get("href") or "").strip()
            if href and not href.startswith(("#", "javascript:", "mailto:", "tel:")):
                self._href = href
                self._buf = []

    def handle_data(self, data):
        if self._href is not None:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            text = re.sub(r"\s+", " ", html.unescape("".join(self._buf))).strip()
            self.links.append((self._href, text))
            self._href = None
            self._buf = []


def load_json(name: str, default):
    p = DATA_DIR / name
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def save_json(name: str, data) -> None:
    (DATA_DIR / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def fetch_page(url: str, timeout: int = 10) -> tuple[str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*"})
    # Keep normal strict TLS verification; never disable certificate validation silently.
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        raw = resp.read(750_000)
        return raw.decode("utf-8", "replace"), resp.geturl()


def main() -> int:
    parser = argparse.ArgumentParser(description="PulsePath Direct Official Portal Research Agent")
    parser.add_argument("--dry-run", action="store_true", help="Report findings without writing pending queue")
    args = parser.parse_args()

    now_utc = datetime.now(timezone.utc)
    today_str = now_utc.strftime("%Y-%m-%d")

    existing_jobs = load_json("jobs.json", [])
    pending = load_json("pending_candidates.json", [])
    known_urls = {j.get("official_url", "").lower() for j in existing_jobs} | {
        j.get("notification_pdf_url", "").lower() for j in existing_jobs
    } | {c.get("url", "").lower() for c in pending}

    discovered = 0
    portal_results = []

    for site in OFFICIAL_WATCHLIST:
        entry = {"id": site["id"], "name": site["name"], "status": "ok", "found": 0, "note": ""}
        try:
            body, final_url = fetch_page(site["url"])
        except (urllib.error.URLError, TimeoutError, ssl.SSLError, OSError) as exc:
            entry["status"] = "skipped"
            entry["note"] = str(exc)[:140]
            portal_results.append(entry)
            continue

        low_body = body[:12000].lower()
        if any(m in low_body for m in CAPTCHA_MARKERS):
            entry["status"] = "blocked_captcha"
            entry["note"] = "Bot/CAPTCHA gate detected — skipped politely."
            portal_results.append(entry)
            continue

        parser_html = LinkExtractor()
        parser_html.feed(body)

        for raw_href, text in parser_html.links:
            if len(text) < 12:
                continue
            low_text = f"{text} {raw_href}".lower()
            if not any(kw in low_text for kw in NURSING_KEYWORDS):
                continue

            full_url = urljoin(final_url, raw_href)
            if not full_url.startswith(("https://", "http://")):
                continue
            if full_url.lower() in known_urls:
                continue

            # Ignore tiny generic navigation links
            if text.lower() in {"home", "nursing", "staff nurse", "recruitment", "notifications", "careers"}:
                continue

            is_pdf = ".pdf" in full_url.lower()
            digest = hashlib.sha1(full_url.encode("utf-8")).hexdigest()[:8]
            pending.append({
                "id": f"gov-{digest}",
                "title": text[:160],
                "url": full_url,
                "source_portal_url": site["url"],
                "source_name": site["name"],
                "state": site["state"],
                "priority": site["priority"],
                "employment_type": site["employment_type"],
                "is_pdf": is_pdf,
                "discovered_date": today_str,
                "origin": "research_agent_direct_gov",
            })
            known_urls.add(full_url.lower())
            entry["found"] += 1
            discovered += 1
            if entry["found"] >= 8:
                break

        portal_results.append(entry)

    print(f"[RESEARCH AGENT] Checked {len(OFFICIAL_WATCHLIST)} official portal(s), discovered {discovered} new candidate(s).")
    for pr in portal_results:
        print(f"  - {pr['id']}: {pr['status']} (found={pr['found']}) {pr['note']}")

    if not args.dry_run:
        save_json("pending_candidates.json", pending[-120:])
        report = load_json("verification_report.json", {})
        report["last_research_utc"] = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        report["portals_checked"] = portal_results
        report["candidates_queued"] = len(pending[-120:])
        save_json("verification_report.json", report)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
