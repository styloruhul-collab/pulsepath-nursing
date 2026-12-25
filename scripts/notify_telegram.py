#!/usr/bin/env python3
"""Zero-dependency Telegram Channel Auto-Poster for PulsePath.

Reads newly added nursing jobs (and optionally newly published daily notes)
from ./data and sends formatted alerts with inline Apply / Official PDF buttons
to your Telegram channel.

Required environment variables (set as GitHub Actions Secrets — never hardcode):
  TELEGRAM_BOT_TOKEN   Bot token from @BotFather
  TELEGRAM_CHAT_ID     Channel username (e.g. @pulsepathnursing) or numeric -100... ID

Flags:
  --include-notes   Also announce newly published daily exam notes
  --seed-existing   Mark all current items as already posted (run once on setup)
  --dry-run         Print formatted Telegram messages without sending or saving
"""

from __future__ import annotations

import argparse
import html
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from dedup_utils import is_clean_nursing_job, story_fingerprint

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
HISTORY_FILE = DATA_DIR / "posted_history.json"


def load_json(name: str, default=None):
    path = DATA_DIR / name
    if not path.exists():
        return default if default is not None else []
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(name: str, data) -> None:
    (DATA_DIR / name).write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def send_telegram_message(token: str, chat_id: str, text: str, reply_markup: dict | None = None) -> dict:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload: dict = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup

    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def format_job_alert(job: dict, base_url: str) -> tuple[str, dict]:
    title = html.escape(job.get("title", "New Nursing Notification"))
    org = html.escape(job.get("organization", "Official Portal"))
    emp = html.escape(job.get("employment_type") or job.get("category", "Govt"))
    state = html.escape(job.get("state", "All India"))
    posted = html.escape((job.get("posted_date") or "")[:10])
    summary = html.escape((job.get("summary") or "")[:260])

    page_url = f"{base_url}/jobs/{job['slug']}.html" if base_url else ""
    apply_url = job.get("apply_url") or job.get("official_url") or page_url
    pdf_url = job.get("notification_pdf_url") or job.get("official_url") or page_url

    is_wb = bool(job.get("priority")) or (job.get("state") or "").lower() == "west bengal"
    is_fake = bool(job.get("is_fake_alert")) or "fake" in (job.get("verified_label") or "").lower()
    if is_fake:
        header = "⚠️ <b>FAKE NOTICE / FACT-CHECK WARNING</b>"
    elif is_wb:
        header = "🔥 <b>WEST BENGAL PRIORITY NURSING ALERT</b>"
    else:
        header = "🚨 <b>NEW NURSING ALERT</b>"

    vlabel = job.get("verified_label")
    vscore = job.get("verified_score")
    verify_line = f"🛡 <b>Verified:</b> {html.escape(str(vlabel))} ({vscore}/100)\n" if vlabel else ""

    text = (
        f"{header}\n"
        f"<b>{title}</b>\n\n"
        f"🏥 <b>Org:</b> {org}\n"
        f"🏷 <b>Type:</b> {emp}\n"
        f"📍 <b>State:</b> {state}\n"
        f"📅 <b>Date:</b> {posted}\n"
        f"{verify_line}\n"
        f"{summary}\n\n"
        f"<i>Verify final eligibility & closing date on the official PDF.</i>"
    )

    buttons = []
    row1 = []
    if apply_url.startswith(("https://", "http://")) and len(apply_url) <= 200:
        row1.append({"text": "Apply Online ↗", "url": apply_url})
    if pdf_url.startswith(("https://", "http://")) and pdf_url != apply_url and len(pdf_url) <= 200:
        btn_lbl = "Official PDF ↗" if ".pdf" in pdf_url.lower() else "Official Notices ↗"
        row1.append({"text": btn_lbl, "url": pdf_url})
    if row1:
        buttons.append(row1)
    if page_url.startswith(("https://", "http://")) and len(page_url) <= 200:
        buttons.append([{"text": "View Details on PulsePath →", "url": page_url}])

    return text, {"inline_keyboard": buttons} if buttons else {}


def format_note_alert(note: dict, base_url: str) -> tuple[str, dict]:
    title = html.escape(note.get("title", "Daily Nursing Note"))
    subject = html.escape(note.get("subject", "Nursing"))
    summary = html.escape((note.get("summary") or "")[:260])
    mcq_n = len(note.get("mcqs", []))
    page_url = f"{base_url}/notes/{note['slug']}.html" if base_url else ""

    text = (
        f"📚 <b>DAILY EXAM NOTE — {subject.upper()}</b>\n"
        f"<b>{title}</b>\n\n"
        f"{summary}\n\n"
        f"✅ Includes reference table, memory hook & {mcq_n} practice MCQ(s)."
    )
    markup = {"inline_keyboard": [[{"text": "Read Note & Practice MCQ →", "url": page_url}]]} if page_url else {}
    return text, markup


def main() -> int:
    parser = argparse.ArgumentParser(description="Post new PulsePath alerts to Telegram")
    parser.add_argument("--include-notes", action="store_true", help="Also post newly published daily notes")
    parser.add_argument("--seed-existing", action="store_true", help="Mark current items posted without sending")
    parser.add_argument("--dry-run", action="store_true", help="Preview messages without sending or saving")
    parser.add_argument("--max-posts", type=int, default=5, help="Max messages per run to prevent channel spam")
    args = parser.parse_args()

    config = load_json("site_config.json", {})
    base_url = (config.get("base_url") or "").rstrip("/")
    jobs = load_json("jobs.json", [])
    notes = load_json("notes.json", [])
    history = load_json("posted_history.json", {"jobs": [], "notes": [], "fingerprints": [], "last_posted_utc": None})

    posted_jobs = set(history.get("jobs", []))
    posted_notes = set(history.get("notes", []))
    posted_fps = set(history.get("fingerprints", []))

    if args.seed_existing:
        history["jobs"] = sorted(posted_jobs | {j["id"] for j in jobs})
        history["notes"] = sorted(posted_notes | {n["id"] for n in notes})
        history["fingerprints"] = sorted(posted_fps | {j.get("fingerprint") or story_fingerprint(j.get("title", "")) for j in jobs})
        history["last_posted_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if not args.dry_run:
            save_json("posted_history.json", history)
        print(f"Seeded posted_history.json ({len(history['jobs'])} jobs, {len(history['fingerprints'])} fingerprints, {len(history['notes'])} notes marked sent).")
        return 0

    candidates_sorted = sorted(
        [j for j in jobs if j["id"] not in posted_jobs and j.get("status") != "Expired"],
        key=lambda x: (0 if (x.get("priority") or (x.get("state") or "").lower() == "west bengal") else 1, -(int((x.get("posted_date") or "0000-00-00")[:10].replace("-", "") or 0))),
    )
    new_jobs = []
    batch_fps = set(posted_fps)
    for j in candidates_sorted:
        if j.get("is_automated") and not is_clean_nursing_job(j.get("title", ""), j.get("summary", "")):
            posted_jobs.add(j["id"])  # skip permanently so noise never retries
            continue
        fp = j.get("fingerprint") or story_fingerprint(j.get("title", ""))
        if fp and not fp.startswith("generic:notice:") and fp in batch_fps:
            posted_jobs.add(j["id"])  # mark duplicate as suppressed permanently
            continue
        new_jobs.append((j, fp))
        if fp:
            batch_fps.add(fp)
    new_notes = [n for n in notes if args.include_notes and n["id"] not in posted_notes]

    pending: list[tuple[str, str, str, str, dict]] = []
    for j, fp in new_jobs:
        text, markup = format_job_alert(j, base_url)
        pending.append(("job", j["id"], fp, text, markup))
    for n in new_notes:
        text, markup = format_note_alert(n, base_url)
        pending.append(("note", n["id"], "", text, markup))

    if not pending:
        print("No new notifications to post.")
        return 0

    pending = pending[: args.max_posts]

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

    if not args.dry_run and (not token or not chat_id):
        print("Skipping send: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set in environment.")
        return 0
    if not args.dry_run and not (chat_id.startswith("@") or chat_id.startswith("-")):
        print("NOTE: TELEGRAM_CHAT_ID usually starts with '@' (public channel) or '-100' (private channel ID).", file=sys.stderr)

    sent_count = 0
    for kind, item_id, fp, text, markup in pending:
        if args.dry_run:
            print(f"\n--- [DRY-RUN {kind.upper()}: {item_id} ({fp})] ---\n{text}\nButtons: {markup}")
            sent_count += 1
            continue

        try:
            res = send_telegram_message(token, chat_id, text, markup)
            if not res.get("ok"):
                print(f"WARN: Telegram API returned ok=false for {item_id}: {res.get('description', 'unknown')}", file=sys.stderr)
                continue
            if kind == "job":
                posted_jobs.add(item_id)
                if fp:
                    posted_fps.add(fp)
            else:
                posted_notes.add(item_id)
            sent_count += 1
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_json = json.loads(exc.read().decode("utf-8", "replace"))
                err_body = err_json.get("description", "")
            except Exception:
                pass
            print(f"WARN: Failed to post {item_id}: HTTP {exc.code} — {err_body or exc.reason}", file=sys.stderr)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"WARN: Failed to post {item_id}: {exc}", file=sys.stderr)

    if not args.dry_run and (sent_count > 0 or len(posted_jobs) > len(history.get("jobs", []))):
        history["jobs"] = sorted(posted_jobs)
        history["notes"] = sorted(posted_notes)
        history["fingerprints"] = sorted(posted_fps)
        if sent_count > 0:
            history["last_posted_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        save_json("posted_history.json", history)

    print(f"Done: {sent_count} notification(s) {'previewed' if args.dry_run else 'posted to Telegram'}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
