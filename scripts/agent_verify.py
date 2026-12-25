#!/usr/bin/env python3
"""PulsePath Verify Agent — Source Trust, Link Check & Anti-Fake Classifier.

Reviews candidates inside data/pending_candidates.json, checks domain trust,
HTTP link reachability / PDF status, fake-notice fact-check flags, and duplicates.
Promotes verified candidates (score >= 50) into data/jobs.json so only trusted
alerts reach the website and Telegram channel.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import ssl
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from dedup_utils import is_clean_nursing_job, is_duplicate_story, story_fingerprint

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
USER_AGENT = "PulsePathVerifyAgent/1.0 (+https://pulsepath-nursing.netlify.app)"

OFFICIAL_DOMAINS = (
    ".gov.in", ".nic.in", ".ac.in", ".edu.in", "wbhrb.in", "aiimsexams.ac.in",
    "aiimskalyani.edu.in", "wbhealth.gov.in", "esic.gov.in", "jipmer.edu.in",
    "pgimer.edu.in", "nimhans.ac.in", "kmcgov.in", "mrb.tn.gov.in", "who.int",
)

TRUSTED_NEWS_DOMAINS = (
    "indiatoday.in", "timesofindia.indiatimes.com", "economictimes.indiatimes.com",
    "thehindu.com", "jagranjosh.com", "careers360.com", "factly.in", "pib.gov.in",
    "news.google.com", "bangaloremirror.indiatimes.com", "adda247.com",
)

FAKE_NOTICE_MARKERS = (
    "fake", "debunk", "hoax", "fraud", "scam", "fact check", "pib warns",
    "beware", "bogus", "misleading notice", "false claim",
)

NOISE_MARKERS = (
    "dies", "died", "death", "accident", "murder", "killed", "arrested",
    "assault", "suicide", "obituary", "rape", "crime", "injured",
)

STOP_WORDS = {
    "the", "and", "for", "with", "from", "out", "new", "here", "link", "check",
    "download", "pdf", "at", "in", "of", "to", "on", "is", "by", "this", "direct",
}


def load_json(name: str, default):
    p = DATA_DIR / name
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def save_json(name: str, data) -> None:
    (DATA_DIR / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def slugify(text: str, max_len: int = 56) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:max_len].rstrip("-") or "notice"


def title_tokens(text: str) -> set[str]:
    clean = re.sub(r"\s*[-|–]\s*[^-|–]+$", "", text or "")
    return {w for w in re.findall(r"[a-z0-9]{3,}", clean.lower()) if w not in STOP_WORDS}


def is_duplicate(title: str, existing_sets: list[set[str]]) -> bool:
    toks = title_tokens(title)
    if len(toks) < 3:
        return False
    for prev in existing_sets:
        if not prev:
            continue
        inter = len(toks & prev)
        union = len(toks | prev)
        if union and (inter / union) >= 0.55:
            return True
    return False


def domain_trust_score(url: str) -> tuple[int, str]:
    host = (urlparse(url).hostname or "").lower()
    if any(host.endswith(d) or d in host for d in OFFICIAL_DOMAINS):
        return 65, "Official Gov/Autonomous"
    if any(d in host for d in TRUSTED_NEWS_DOMAINS):
        return 40, "Verified News"
    return 15, "Unverified Secondary"


def check_link_health(url: str, timeout: int = 8) -> tuple[str, bool, str | None]:
    """Safe HEAD check; for HTML pages, also attempts to extract a direct official .pdf URL."""
    direct_pdf: str | None = url if ".pdf" in url.lower() else None
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            is_pdf = "pdf" in ctype or ".pdf" in url.lower()
            if is_pdf:
                direct_pdf = resp.geturl()
            return f"http_{resp.status}", is_pdf, direct_pdf
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403, 405):
            return f"guarded_{exc.code}", (".pdf" in url.lower()), direct_pdf
        return f"http_{exc.code}", False, None
    except Exception:
        return "unreachable", False, None


def try_extract_official_pdf(page_url: str, timeout: int = 8) -> str | None:
    """Best-effort: inspect a news/notice HTML page for a direct .gov.in/.nic.in/.ac.in/.edu.in PDF link."""
    if ".pdf" in page_url.lower():
        return page_url
    try:
        req = urllib.request.Request(page_url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
        with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "pdf" in ctype:
                return resp.geturl()
            if "html" not in ctype:
                return None
            raw = resp.read(300_000).decode("utf-8", "replace")
        matches = re.findall(r'href=["\'](https?://[^"\']+\.pdf(?:\?[^"\']*)?)["\']', raw, flags=re.IGNORECASE)
        for m in matches:
            host = (urlparse(m).hostname or "").lower()
            if any(host.endswith(d) or d in host for d in OFFICIAL_DOMAINS):
                return m
        return None
    except Exception:
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="PulsePath Verify & Anti-Fake Agent")
    parser.add_argument("--dry-run", action="store_true", help="Evaluate without modifying jobs.json")
    args = parser.parse_args()

    now_utc = datetime.now(timezone.utc)
    today_dt = now_utc.date()
    today_str = today_dt.strftime("%Y-%m-%d")
    review_end = (today_dt + timedelta(days=21)).strftime("%Y-%m-%d")

    jobs = load_json("jobs.json", [])
    pending = load_json("pending_candidates.json", [])
    report = load_json("verification_report.json", {})

    existing_urls = {j.get("official_url", "").lower() for j in jobs} | {
        j.get("notification_pdf_url", "").lower() for j in jobs
    }
    existing_titles = [j.get("title", "") for j in jobs]
    existing_fps = {j.get("fingerprint") or story_fingerprint(j.get("title", "")) for j in jobs}

    promoted = 0
    rejected = 0
    remaining = []
    audit_items = []

    for cand in pending:
        title = (cand.get("title") or "").strip()
        url = (cand.get("url") or "").strip()
        low_title = title.lower()

        if not is_clean_nursing_job(title, "", "job_news"):
            rejected += 1
            audit_items.append({"title": title[:90], "result": "rejected_non_nursing_or_noise", "score": 0})
            continue

        is_dup, fp = is_duplicate_story(title, existing_titles, existing_fps)
        if url.lower() in existing_urls or is_dup:
            rejected += 1
            audit_items.append({"title": title[:90], "result": "rejected_duplicate", "score": 0})
            continue

        score, source_tier = domain_trust_score(url)
        is_fake_alert = any(m in low_title for m in FAKE_NOTICE_MARKERS)

        health, is_pdf, direct_pdf = check_link_health(url)
        if not direct_pdf and not is_fake_alert:
            found_pdf = try_extract_official_pdf(url)
            if found_pdf:
                direct_pdf = found_pdf
                is_pdf = True
        if health.startswith("http_2") or health.startswith("http_3"):
            score += 20
        elif health.startswith("guarded_"):
            score += 10
        elif health == "http_404":
            score -= 40

        if is_pdf:
            score += 15
        if cand.get("priority"):
            score += 5

        score = max(0, min(100, score))

        if is_fake_alert:
            verified_label = "Fake-Notice Warning"
        elif source_tier == "Official Gov/Autonomous" and is_pdf:
            verified_label = "Official Gov PDF"
        elif source_tier == "Official Gov/Autonomous":
            verified_label = "Official Portal Notice"
        else:
            verified_label = "Verified News"

        if score >= 50:
            digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:8]
            jobs.append({
                "id": f"ver-{digest}",
                "slug": f"{slugify(title)}-{digest}",
                "title": title[:140],
                "organization": cand.get("source_name", source_tier),
                "category": "West Bengal" if cand.get("priority") else ("Fake-Notice Alert" if is_fake_alert else "Official Notice"),
                "employment_type": "Fact-Check Warning" if is_fake_alert else cand.get("employment_type", "Govt Notice"),
                "state": cand.get("state", "All India"),
                "location": cand.get("state", "All India"),
                "priority": bool(cand.get("priority")),
                "qualification": "Verify inside official PDF",
                "pay_scale": "See official notification",
                "vacancies": "See official PDF",
                "posted_date": cand.get("discovered_date") or today_str,
                "last_date": review_end,
                "status": "Open",
                "notification_pdf_url": direct_pdf or url,
                "apply_url": cand.get("source_portal_url") or url,
                "official_url": url,
                "source_name": cand.get("source_name", source_tier),
                "is_portal_tracker": False,
                "is_automated": True,
                "verification_status": "verified",
                "verified_score": score,
                "verified_label": verified_label,
                "is_fake_alert": is_fake_alert,
                "highlights": [
                    f"Discovered by Research Agent & scored {score}/100 ({verified_label}) by Verify Agent.",
                    f"Link health check: {health}{' (PDF detected)' if is_pdf else ''}.",
                    "Always confirm final eligibility and closing date inside the full official advertisement.",
                ],
                "summary": f"[{verified_label} · {score}/100] {title}. Verified directly from {cand.get('source_name', source_tier)}.",
                "fingerprint": fp,
            })
            existing_urls.add(url.lower())
            existing_titles.append(title)
            existing_fps.add(fp)
            promoted += 1
            audit_items.append({"title": title[:90], "result": f"promoted ({verified_label})", "score": score})
        else:
            rejected += 1
            audit_items.append({"title": title[:90], "result": f"rejected_low_trust ({health})", "score": score})

    print(f"[VERIFY AGENT] Evaluated {len(pending)} candidate(s) -> promoted={promoted}, rejected={rejected}.")
    for a in audit_items[:12]:
        print(f"  - [{a['score']:3d}] {a['result']}: {a['title']}")

    if not args.dry_run:
        save_json("jobs.json", jobs)
        save_json("pending_candidates.json", remaining)
        report["last_verify_utc"] = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        report["last_promoted"] = promoted
        report["last_rejected"] = rejected
        report["recent_decisions"] = (audit_items + report.get("recent_decisions", []))[:40]
        save_json("verification_report.json", report)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
