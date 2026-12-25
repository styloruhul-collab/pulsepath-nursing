#!/usr/bin/env python3
"""Daily automated updater for NursePrep Daily (zero external dependencies).

Actions performed on each run:
1. Checks configured RSS/Atom feeds in data/sources.json for nursing-related job & health news.
2. Deduplicates items and adds safe, validated entries to data/jobs.json.
3. Updates job statuses ("Closing Soon" / "Expired") based on last_date.
4. Publishes 1 queued daily exam note from data/daily_queue.json (if none published today).
5. Records run summary in data/automation_log.json.

Flags:
  --skip-feeds    Skip network RSS checks (useful for offline testing)
  --force-note    Publish the next queued note even if a note already has today's date
  --dry-run       Report what would change without writing JSON files
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from dedup_utils import is_clean_nursing_job, is_duplicate_story, story_fingerprint

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
USER_AGENT = "NursePrepDailyBot/1.0 (+https://github.com/)"
IST = timezone(timedelta(hours=5, minutes=30))


def load_json(name: str):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def save_json(name: str, data) -> None:
    (DATA_DIR / name).write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def slugify(text: str, max_len: int = 64) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (slug[:max_len].rstrip("-")) or "item"


def safe_url(url: str) -> str:
    u = (url or "").strip()
    if u.startswith(("https://", "http://")):
        return u
    return ""


def parse_feed_date(raw: str, fallback: str) -> str:
    if not raw:
        return fallback
    try:
        return parsedate_to_datetime(raw).astimezone(IST).strftime("%Y-%m-%d")
    except Exception:
        pass
    match = re.search(r"(\d{4}-\d{2}-\d{2})", raw)
    return match.group(1) if match else fallback


def fetch_feed_items(url: str, timeout: int = 12) -> list[dict]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()

    root = ET.fromstring(data)
    items: list[dict] = []

    # RSS 2.0
    for node in root.findall(".//item"):
        title = strip_html(node.findtext("title") or "")
        link = safe_url(node.findtext("link") or "")
        desc = strip_html(node.findtext("description") or "")
        pub = node.findtext("pubDate") or ""
        if title and link:
            items.append({"title": title, "link": link, "summary": desc, "pub": pub})

    # Atom fallback
    if not items:
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for entry in root.findall(".//a:entry", ns):
            title = strip_html(entry.findtext("a:title", default="", namespaces=ns))
            link_el = entry.find("a:link", ns)
            link = safe_url(link_el.attrib.get("href", "") if link_el is not None else "")
            summary = strip_html(
                entry.findtext("a:summary", default="", namespaces=ns)
                or entry.findtext("a:content", default="", namespaces=ns)
            )
            pub = entry.findtext("a:updated", default="", namespaces=ns)
            if title and link:
                items.append({"title": title, "link": link, "summary": summary, "pub": pub})

    return items


EXCLUDE_NEWS_WORDS = (
    "dies", "died", "death", "accident", "murder", "killed", "arrested",
    "assault", "suicide", "obituary", "rape", "crime", "injured", "crashes",
)

JOB_SIGNAL_WORDS = (
    "recruit", "vacancy", "vacancies", "notification", "apply", "application",
    "exam", "admit card", "result", "answer key", "allotment", "counsel",
    "walk-in", "hiring", "posts", "opening", "merit list", "cutoff", "cut-off",
    "syllabus", "registration", "shortlist", "interview",
)


STOP_WORDS = {
    "the", "and", "for", "with", "from", "out", "new", "here", "link", "check",
    "download", "pdf", "at", "in", "of", "to", "on", "is", "by", "this", "direct",
    "india", "today", "times", "economic", "jagran", "josh", "careers360", "mirror",
}


def title_tokens(text: str) -> set[str]:
    clean = re.sub(r"\s*[-|–]\s*[^-|–]+$", "", text or "")  # drop trailing "- Publisher"
    words = re.findall(r"[a-z0-9]{3,}", clean.lower())
    return {w for w in words if w not in STOP_WORDS}


def is_near_duplicate(title: str, existing_token_sets: list[set[str]], threshold: float = 0.55) -> bool:
    toks = title_tokens(title)
    if len(toks) < 3:
        return False
    for prev in existing_token_sets:
        if not prev:
            continue
        inter = len(toks & prev)
        union = len(toks | prev)
        if union and (inter / union) >= threshold:
            return True
    return False


WB_DETECT_WORDS = (
    "west bengal", "wbhrb", "wbhealth", "wb health", "swasthya bhawan",
    "kolkata", "kalyani", "cmoh", "dhfws", "sskm", "rg kar", "r.g. kar",
    "nrs medical", "joka", "howrah", "hooghly", "siliguri", "darjeeling",
    "durgapur", "asansol", "malda", "murshidabad", "nadia", "burdwan",
    "bardhaman", "bankura", "medinipur", "jalpaiguri", "cooch behar",
    "purulia", "birbhum", "kmc", "24 parganas", "alipurduar", "kalimpong",
)


def is_west_bengal(text: str) -> bool:
    low = text.lower()
    return any(w in low for w in WB_DETECT_WORDS)


def matches_keywords(text: str, keywords: list[str], feed_type: str = "") -> bool:
    low = text.lower()
    if any(bad in low for bad in EXCLUDE_NEWS_WORDS):
        return False
    if keywords and not any(k.lower() in low for k in keywords):
        return False
    if feed_type == "job_news" and not any(sig in low for sig in JOB_SIGNAL_WORDS):
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Daily updater for NursePrep Daily")
    parser.add_argument("--skip-feeds", action="store_true", help="Skip external RSS fetches")
    parser.add_argument("--no-note", action="store_true", help="Skip daily note publishing (job-alert mode)")
    parser.add_argument("--force-note", action="store_true", help="Publish next queued note immediately")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without saving")
    args = parser.parse_args()

    now_utc = datetime.now(timezone.utc)
    today_ist = now_utc.astimezone(IST).strftime("%Y-%m-%d")
    today_dt = datetime.strptime(today_ist, "%Y-%m-%d").date()

    config = load_json("site_config.json")
    sources = load_json("sources.json")
    jobs = load_json("jobs.json")
    notes = load_json("notes.json")
    queue = load_json("daily_queue.json")
    log = load_json("automation_log.json")

    existing_urls = {j.get("official_url", "").strip().lower() for j in jobs}
    existing_titles = [j.get("title", "") for j in jobs]
    existing_norm = {re.sub(r"\W+", "", t.lower()) for t in existing_titles}
    existing_fps = {j.get("fingerprint") or story_fingerprint(j.get("title", "")) for j in jobs}

    feeds_checked = 0
    new_jobs_added = 0
    feed_errors: list[str] = []

    if not args.skip_feeds:
        # Process West Bengal / high-priority feeds FIRST
        feeds_sorted = sorted(
            sources.get("feeds", []),
            key=lambda f: 0 if f.get("priority") == "high" else 1,
        )
        for feed in feeds_sorted:
            if not feed.get("enabled", True):
                continue
            feeds_checked += 1
            try:
                items = fetch_feed_items(feed["url"])
            except (urllib.error.URLError, TimeoutError, ET.ParseError, OSError) as exc:
                feed_errors.append(f"{feed.get('id', 'feed')}: {exc}")
                continue

            keywords = feed.get("keywords", [])
            feed_type = feed.get("type", "job_news")
            max_items = int(feed.get("max_items", 5))
            added_from_feed = 0

            for item in items:
                if added_from_feed >= max_items:
                    break
                blob = f"{item['title']} {item['summary']}"
                if not is_clean_nursing_job(item["title"], item["summary"], feed_type):
                    continue
                if not matches_keywords(blob, keywords, feed_type):
                    continue

                norm_title = re.sub(r"\W+", "", item["title"].lower())
                is_dup, fp = is_duplicate_story(item["title"], existing_titles, existing_fps)
                if item["link"].lower() in existing_urls or norm_title in existing_norm or is_dup:
                    continue

                digest = hashlib.sha1(item["link"].encode("utf-8")).hexdigest()[:8]
                posted = parse_feed_date(item["pub"], today_ist)
                posted_dt = datetime.strptime(posted, "%Y-%m-%d").date()
                # Skip stale news items older than 30 days so the jobs board stays fresh
                if (today_dt - posted_dt).days > 30:
                    continue
                # Keep feed news review window 14 days from posted date (or at least 7 days for recent items)
                review_end = max(posted_dt + timedelta(days=14), today_dt + timedelta(days=3)).strftime("%Y-%m-%d")

                clean_summary = item["summary"][:280].strip()
                if not clean_summary:
                    clean_summary = f"Automated update from {feed.get('name', 'RSS feed')}. Open the original link to verify full details."

                category = "Job News" if feed_type == "job_news" else "Health Update"
                wb_hit = feed.get("region") == "West Bengal" or is_west_bengal(blob)
                emp_label = "Contractual Govt" if ("contract" in blob.lower() or "walk-in" in blob.lower() or "cho" in blob.lower() or "cmoh" in blob.lower() or "dhfws" in blob.lower()) else ("Permanent Govt" if ("wbhrb" in blob.lower() or "permanent" in blob.lower() or "rrb" in blob.lower() or "esic" in blob.lower()) else "Job Alert")
                jobs.append({
                    "id": f"auto-{digest}",
                    "slug": f"{slugify(item['title'], 56)}-{digest}",
                    "title": item["title"][:140],
                    "organization": feed.get("name", "News Source"),
                    "category": "West Bengal" if wb_hit else category,
                    "employment_type": emp_label if feed_type == "job_news" else "Official Update",
                    "state": "West Bengal" if wb_hit else ("All India" if feed_type == "job_news" else "Global / Official"),
                    "location": "West Bengal" if wb_hit else ("India" if feed_type == "job_news" else "Global / Official"),
                    "priority": wb_hit,
                    "qualification": "Check original announcement",
                    "pay_scale": "See official notification",
                    "vacancies": "Verify at source",
                    "posted_date": posted,
                    "last_date": review_end,
                    "status": "Open",
                    "notification_pdf_url": item["link"],
                    "apply_url": item["link"],
                    "official_url": item["link"],
                    "source_name": feed.get("name", "Automated Feed"),
                    "is_portal_tracker": False,
                    "is_automated": True,
                    "highlights": [
                        f"Collected automatically from {feed.get('name', 'configured feed')}.",
                        "Always verify exact eligibility, dates, and official PDF on the hiring body's own portal.",
                    ],
                    "summary": clean_summary,
                    "fingerprint": fp,
                })
                existing_urls.add(item["link"].lower())
                existing_norm.add(norm_title)
                existing_titles.append(item["title"])
                existing_fps.add(fp)
                new_jobs_added += 1
                added_from_feed += 1

    # Prune excessive old automated entries while keeping ALL curated & priority WB entries
    max_auto = int(config.get("automation", {}).get("max_auto_jobs_kept", 100))
    keep_always = [j for j in jobs if not j.get("is_automated") or j.get("priority")]
    automated_other = sorted(
        [j for j in jobs if j.get("is_automated") and not j.get("priority")],
        key=lambda x: x.get("posted_date", ""),
        reverse=True,
    )[:max_auto]
    jobs = keep_always + automated_other

    # Update statuses based on last_date
    expired_marked = 0
    for job in jobs:
        if job.get("is_portal_tracker"):
            continue
        raw_end = (job.get("last_date") or "")[:10]
        if not raw_end:
            continue
        try:
            end_dt = datetime.strptime(raw_end, "%Y-%m-%d").date()
        except ValueError:
            continue
        if end_dt < today_dt:
            if job.get("status") != "Expired":
                expired_marked += 1
            job["status"] = "Expired"
        elif (end_dt - today_dt).days <= 3:
            job["status"] = "Closing Soon"
        else:
            job["status"] = "Open"

    # Publish 1 queued daily exam note if enabled and none published today
    note_published = None
    has_today_note = any((n.get("date") or "")[:10] == today_ist for n in notes)
    auto_note_enabled = config.get("automation", {}).get("publish_one_note_per_day", True)

    if not args.no_note and queue and auto_note_enabled and (args.force_note or not has_today_note):
        next_note = queue.pop(0)
        next_note["date"] = today_ist
        existing_note_ids = {n["id"] for n in notes}
        if next_note["id"] not in existing_note_ids:
            notes.insert(0, next_note)
            note_published = next_note["title"]

    summary_parts = [
        f"Checked {feeds_checked} feed(s)",
        f"added {new_jobs_added} item(s)",
        f"expired {expired_marked}",
    ]
    if note_published:
        summary_parts.append(f"published note: {note_published}")
    if feed_errors:
        summary_parts.append(f"warnings: {len(feed_errors)}")

    status = "partial" if feed_errors else "ok"
    summary = ", ".join(summary_parts) + "."

    log["last_run_utc"] = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    log["last_status"] = status
    log["feeds_checked"] = feeds_checked
    log["new_jobs_added"] = new_jobs_added
    log["expired_jobs_marked"] = expired_marked
    log["note_published"] = note_published
    log.setdefault("history", []).insert(0, {
        "timestamp_utc": log["last_run_utc"],
        "status": status,
        "summary": summary,
    })
    log["history"] = log["history"][:30]

    print(f"[{status.upper()}] {summary}")
    for err in feed_errors:
        print(f"  WARN: {err}")

    if not args.dry_run:
        save_json("jobs.json", jobs)
        save_json("notes.json", notes)
        save_json("daily_queue.json", queue)
        save_json("automation_log.json", log)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
