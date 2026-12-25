#!/usr/bin/env python3
"""Zero-dependency static site generator for PulsePath (3D AI Nursing Hub).

Reads JSON files from ./data + open-access PDFs from ./library and outputs ./dist.
"""

from __future__ import annotations

import html
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
ASSETS_DIR = ROOT / "assets"
LIB_DIR = ROOT / "library"
DIST_DIR = ROOT / "dist"


def load_json(name: str):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def esc(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def write_file(rel_path: str, content: str) -> None:
    target = DIST_DIR / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def format_date(date_str: str) -> str:
    if not date_str:
        return "Ongoing"
    try:
        dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
        return dt.strftime("%d %b %Y")
    except ValueError:
        return date_str


def status_badge_class(status: str) -> str:
    s = (status or "").lower()
    if "expired" in s or "closed" in s:
        return "badge-expired"
    if "closing" in s:
        return "badge-warn"
    if "portal" in s or "open" in s:
        return "badge-open"
    return "badge-neutral"


def emp_badge_class(emp: str) -> str:
    e = (emp or "").lower()
    if "contract" in e or "nhm" in e:
        return "badge-warn"
    if "semi" in e or "psu" in e or "autonomous" in e:
        return "badge-violet"
    if "permanent" in e:
        return "badge-teal"
    return "badge-neutral"


def ad_slot_html(config: dict, slot_key: str) -> str:
    mon = config.get("monetization", {})
    if not mon.get("ads_enabled"):
        return ""
    client = mon.get("adsense_client", "").strip()
    slot_id = mon.get("adsense_slots", {}).get(slot_key, "").strip()
    if not client or not slot_id:
        return ""
    return f"""
    <div class="ad-slot no-print" aria-label="Advertisement">
      <div class="ad-slot-label">Advertisement</div>
      <ins class="adsbygoogle"
           style="display:block"
           data-ad-client="{esc(client)}"
           data-ad-slot="{esc(slot_id)}"
           data-ad-format="auto"
           data-full-width-responsive="true"></ins>
      <script>(adsbygoogle = window.adsbygoogle || []).push({{}});</script>
    </div>
    """


def adsense_head_script(config: dict) -> str:
    mon = config.get("monetization", {})
    if not mon.get("ads_enabled") or not mon.get("adsense_client"):
        return ""
    client = esc(mon["adsense_client"].strip())
    return (
        f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
        f'?client={client}" crossorigin="anonymous"></script>'
    )


def book_link(book: dict, config: dict) -> str:
    if book.get("url"):
        return book["url"]
    query = quote_plus(book.get("amazon_query") or book.get("title", "nursing book"))
    tag = (config.get("monetization", {}).get("amazon_affiliate_tag") or "").strip()
    if tag:
        return f"https://www.amazon.in/s?k={query}&tag={quote_plus(tag)}"
    return f"https://www.amazon.in/s?k={query}"


def build_lookup_index(prefix: str, jobs: list, notes: list, queue: list, books: list) -> list[dict]:
    items = []
    for j in jobs:
        items.append({
            "kind": j.get("employment_type") or "Job",
            "title": j["title"],
            "sub": f"{j.get('state', 'India')} · {j.get('organization', '')}",
            "url": f"{prefix}jobs/{j['slug']}.html",
        })
    for n in notes:
        items.append({
            "kind": "Note",
            "title": n["title"],
            "sub": f"{n.get('subject', '')} · {n.get('read_time', '')}",
            "url": f"{prefix}notes/{n['slug']}.html",
        })
    for q in queue[:20]:
        items.append({
            "kind": "Quiz",
            "title": q["title"],
            "sub": "Practice MCQs & rationales in Quiz",
            "url": f"{prefix}quiz/index.html",
        })
    for b in books:
        items.append({
            "kind": "PDF Book" if b.get("access_type") == "local_pdf" else "Book",
            "title": b["title"],
            "sub": b.get("author", ""),
            "url": f"{prefix}books/index.html",
        })
    for title, sub in (
        ("IV Drip Rate & Infusion Calculator", "Calculate gtt/min and mL/hr for macro/microdrip sets"),
        ("Drug Dosage Calculator", "Desired / Have × Volume safe dose math"),
        ("BMI & Ideal Body Weight Calculator", "WHO BMI category + Devine IBW estimate"),
        ("Pregnancy EDD & Gestational Age", "Naegele's Rule from LMP + trimester"),
        ("Parkland Burns Fluid Calculator", "24-hr LR volume, 1st 8-hr & next 16-hr rates"),
        ("Glasgow Coma Scale (GCS) Scorer", "Interactive E+V+M neuro score & severity"),
        ("ABG Interpreter (ROME Method)", "Acid-base disorder & compensation check"),
        ("APGAR Newborn Score Calculator", "Instant 0–10 score & clinical guide"),
    ):
        items.append({"kind": "Tool", "title": title, "sub": sub, "url": f"{prefix}tools/index.html"})
    return items


def layout(
    *,
    config: dict,
    log: dict,
    title: str,
    description: str,
    prefix: str,
    active_nav: str,
    body_html: str,
    lookup_index: list[dict],
    canonical_path: str = "",
    json_ld: dict | None = None,
    extra_scripts: str = "",
) -> str:
    site_name = config["site_name"]
    site_sub = config.get("site_subtitle", "Nursing AI Hub")
    full_title = title if site_name in title else f"{title} — {site_name}"
    base_url = (config.get("base_url") or "").rstrip("/")
    canonical_tag = (
        f'<link rel="canonical" href="{esc(base_url + canonical_path)}">'
        if base_url and canonical_path is not None
        else ""
    )
    ld_tag = (
        f'<script type="application/ld+json">{json.dumps(json_ld, ensure_ascii=False)}</script>'
        if json_ld
        else ""
    )

    last_run = format_date((log.get("last_run_utc") or "")[:10])
    schedule_label = config.get("automation", {}).get("schedule_label", "Daily")

    nav_items = [
        ("home", "Home", f"{prefix}index.html"),
        ("jobs", "Jobs", f"{prefix}jobs/index.html"),
        ("notes", "Daily Notes", f"{prefix}notes/index.html"),
        ("quiz", "Quiz", f"{prefix}quiz/index.html"),
        ("tools", "Tools", f"{prefix}tools/index.html"),
        ("books", "PDF Books", f"{prefix}books/index.html"),
        ("about", "About", f"{prefix}about/index.html"),
    ]
    nav_html = "\n".join(
        f'<a href="{href}" class="{"active" if active_nav == key else ""}">{label}</a>'
        for key, label, href in nav_items
    )

    # Custom animated PulsePath SVG emblem
    favicon_data = (
        "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 36 36'%3E"
        "%3Cdefs%3E%3ClinearGradient id='g' x1='0' y1='0' x2='1' y2='1'%3E"
        "%3Cstop offset='0%25' stop-color='%230d6e6e'/%3E%3Cstop offset='100%25' stop-color='%23505fd4'/%3E"
        "%3C/linearGradient%3E%3C/defs%3E"
        "%3Crect width='36' height='36' rx='10' fill='url(%23g)'/%3E"
        "%3Cpath d='M6 20h6l3-8 4 14 3-9 2 3h6' stroke='%2319f0d8' stroke-width='2.8' fill='none' stroke-linecap='round' stroke-linejoin='round'/%3E"
        "%3C/svg%3E"
    )

    index_script = f"<script>window.PULSEPATH_INDEX = {json.dumps(lookup_index, ensure_ascii=False)};</script>"

    tg_url = (config.get("social", {}).get("telegram") or "").strip()
    tg_live_link = f'<a href="{esc(tg_url)}" target="_blank" rel="noopener noreferrer">Join Telegram Alerts ↗</a> · ' if tg_url else ""
    tg_footer_item = f'<li><a href="{esc(tg_url)}" target="_blank" rel="noopener noreferrer">Telegram Job Alerts ↗</a></li>' if tg_url else ""

    return f"""<!DOCTYPE html>
<html lang="{esc(config.get("language", "en-IN"))}" data-theme="dark">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(full_title)}</title>
  <meta name="description" content="{esc(description)}">
  <meta property="og:title" content="{esc(full_title)}">
  <meta property="og:description" content="{esc(description)}">
  <meta property="og:type" content="website">
  {canonical_tag}
  <link rel="icon" type="image/svg+xml" href="{favicon_data}">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600;700&family=Source+Serif+4:ital,wght@0,400;0,600;1,400&display=swap" rel="stylesheet">
  <link rel="alternate" type="application/rss+xml" title="{esc(site_name)} RSS Feed" href="{prefix}feed.xml">
  <link rel="stylesheet" href="{prefix}assets/styles.css">
  {adsense_head_script(config)}
  {ld_tag}
</head>
<body>
  <canvas id="ai-canvas" aria-hidden="true"></canvas>
  <div class="aurora-bg" aria-hidden="true"></div>
  <a class="skip-link" href="#main-content">Skip to content</a>

  <header class="site-header">
    <div class="container header-inner">
      <a class="brand" href="{prefix}index.html">
        <span class="brand-mark" aria-hidden="true">
          <svg width="24" height="24" viewBox="0 0 28 28" fill="none">
            <path class="brand-pulse-line" d="M2 15h5l3-8 4 14 3-9 2 3h7" stroke="#22f5dc" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
        </span>
        <span>
          {esc(site_name)}
          <span class="brand-sub">{esc(site_sub)}</span>
        </span>
      </a>

      <nav class="nav-links" aria-label="Primary" data-nav-links>
        {nav_html}
      </nav>

      <div class="header-actions">
        <button class="icon-btn" type="button" data-open-lookup title="Smart Study Lookup (Ctrl+K)">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>
          <span class="theme-label">Ctrl+K</span>
        </button>
        <button class="icon-btn" type="button" data-theme-toggle aria-label="Toggle theme">☀️ <span class="theme-label">Light</span></button>
        <button class="icon-btn nav-toggle" type="button" aria-label="Toggle menu" aria-expanded="false" data-nav-toggle>
          <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round">
            <path d="M4 7h16M4 12h16M4 17h16"/>
          </svg>
        </button>
      </div>
    </div>
  </header>

  <main id="main-content">
    {body_html}
  </main>

  <footer class="site-footer">
    <div class="container">
      <div class="footer-grid">
        <div>
          <h4>{esc(site_name)} · {esc(site_sub)}</h4>
          <p>{esc(config["description"])}</p>
        </div>
        <div>
          <h4>Explore</h4>
          <ul class="footer-links">
            <li><a href="{prefix}jobs/index.html">State & Govt Jobs</a></li>
            <li><a href="{prefix}notes/index.html">Daily Exam Notes</a></li>
            <li><a href="{prefix}quiz/index.html">Practice MCQs</a></li>
            <li><a href="{prefix}tools/index.html">Clinical Calculators</a></li>
            <li><a href="{prefix}books/index.html">PDF Handbooks</a></li>
            {tg_footer_item}
          </ul>
        </div>
        <div>
          <h4>Trust & Legal</h4>
          <ul class="footer-links">
            <li><a href="{prefix}about/index.html">About Us</a></li>
            <li><a href="{prefix}about/index.html#editorial">Editorial Standards</a></li>
            <li><a href="{prefix}about/index.html#privacy">Privacy Policy</a></li>
            <li><a href="{prefix}about/index.html#disclaimer">Medical & Jobs Disclaimer</a></li>
          </ul>
        </div>
      </div>
      <div class="footer-bottom">
        <span>© {datetime.now(timezone.utc).year} {esc(site_name)}. All rights reserved.</span>
        <span>Always verify final dates & PDFs on official government portals.</span>
      </div>
    </div>
  </footer>

  <!-- Floating Smart Lookup Orb -->
  <button class="ai-fab no-print" type="button" data-open-lookup aria-label="Open Smart Study Lookup">
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3z"/></svg>
    <span class="fab-label">Smart Lookup</span>
  </button>

  <!-- Built-in PDF Viewer Modal -->
  <div id="pdf-modal" class="modal-backdrop hidden no-print" role="dialog" aria-modal="true" aria-labelledby="pdf-modal-title">
    <div class="modal-panel">
      <div class="modal-head">
        <h3 id="pdf-modal-title">PDF Reader</h3>
        <div class="btn-row" style="gap:7px;">
          <a id="pdf-open-tab" class="btn btn-ghost btn-sm" href="#" target="_blank" rel="noopener noreferrer">Full Tab ↗</a>
          <a id="pdf-download" class="btn btn-secondary btn-sm" href="#" download>Download</a>
          <button class="btn btn-secondary btn-sm" type="button" data-close-modal>Close ✕</button>
        </div>
      </div>
      <iframe id="pdf-frame" class="pdf-frame" src="about:blank" title="PulsePath PDF Document Viewer"></iframe>
    </div>
  </div>

  <!-- Smart Study Lookup Modal -->
  <div id="lookup-modal" class="modal-backdrop hidden no-print" role="dialog" aria-modal="true" aria-label="Smart Study Lookup">
    <div class="modal-panel modal-panel-sm">
      <div class="modal-head">
        <h3>⚡ Smart Study & Job Lookup</h3>
        <button class="btn btn-secondary btn-sm" type="button" data-close-modal>Esc</button>
      </div>
      <div style="padding:14px 18px 4px;">
        <input id="lookup-input" name="lookup-input" class="search-input" style="width:100%;" type="search" placeholder="Search NORCET, UP, Bihar, ABG, Lithium, Burns, PDF, PGIMER..." aria-label="Quick search">
      </div>
      <div id="lookup-results" class="lookup-results"></div>
    </div>
  </div>

  {index_script}
  {extra_scripts}
  <script src="{prefix}assets/app.js"></script>
</body>
</html>
"""


def render_job_card(job: dict, prefix: str) -> str:
    status_cls = status_badge_class(job.get("status", ""))
    emp = job.get("employment_type") or job.get("category", "Govt")
    emp_cls = emp_badge_class(emp)
    state = job.get("state", "All India")
    pdf_url = job.get("notification_pdf_url") or job.get("official_url", "#")
    apply_url = job.get("apply_url") or job.get("official_url", "#")

    search_blob = " ".join([
        job.get("title", ""),
        job.get("organization", ""),
        job.get("category", ""),
        emp,
        state,
        job.get("location", ""),
        job.get("qualification", ""),
    ])
    is_direct_pdf = ".pdf" in (pdf_url or "").lower()
    pdf_btn_label = "Official PDF ↗" if is_direct_pdf else ("Official Notices ↗" if job.get("is_portal_tracker") else "Read Notice ↗")
    is_wb = bool(job.get("priority")) or state.lower() == "west bengal"
    wb_badge = '<span class="badge badge-warn">⭐ WB Priority</span>' if is_wb else ""
    cat_attr = f"{emp} {job.get('category', '')} {'west-bengal wb-priority' if is_wb else ''}".lower()
    return f"""
    <article class="card" data-item data-id="job-{esc(job['id'])}" data-category="{esc(cat_attr)}" data-state="{esc(state.lower())}" data-search="{esc(search_blob)}">
      <div class="card-top">
        {wb_badge}
        <span class="badge {emp_cls}">{esc(emp)}</span>
        <span class="badge {status_cls}">{esc(job.get("status", "Open"))}</span>
      </div>
      <h3><a href="{prefix}jobs/{esc(job['slug'])}.html">{esc(job['title'])}</a></h3>
      <p>{esc(job.get("summary", ""))}</p>
      <div class="card-meta">
        <span>📍 {esc(state)}</span>
        <span>Updated: {esc(format_date(job.get("posted_date", "")))}</span>
      </div>
      <div class="card-footer">
        <div class="btn-row" style="gap:6px;">
          <a class="btn btn-primary btn-sm" href="{esc(apply_url)}" target="_blank" rel="noopener noreferrer">Apply ↗</a>
          <a class="btn btn-violet btn-sm" href="{esc(pdf_url)}" target="_blank" rel="noopener noreferrer">{pdf_btn_label}</a>
          <a class="btn btn-ghost btn-sm" href="{prefix}jobs/{esc(job['slug'])}.html">Details</a>
        </div>
        <button class="bookmark-btn" type="button" data-bookmark="job-{esc(job['id'])}">☆ Save</button>
      </div>
    </article>
    """


def render_note_card(note: dict, prefix: str) -> str:
    tags = "".join(f'<span class="tag">{esc(t)}</span>' for t in note.get("tags", [])[:4])
    search_blob = " ".join([
        note.get("title", ""),
        note.get("subject", ""),
        note.get("summary", ""),
        " ".join(note.get("tags", [])),
    ])
    return f"""
    <article class="card" data-item data-id="note-{esc(note['id'])}" data-category="{esc(note.get('subject', '').lower())}" data-search="{esc(search_blob)}">
      <div class="card-top">
        <span class="badge badge-teal">{esc(note.get("subject", "Nursing"))}</span>
        <span class="badge badge-neutral">{esc(note.get("read_time", "5 min read"))}</span>
      </div>
      <h3><a href="{prefix}notes/{esc(note['slug'])}.html">{esc(note['title'])}</a></h3>
      <p>{esc(note.get("summary", ""))}</p>
      <div class="tag-list">{tags}</div>
      <div class="card-footer">
        <a class="btn btn-ghost btn-sm" href="{prefix}notes/{esc(note['slug'])}.html">Read Note & MCQ →</a>
        <span style="font-size:0.76rem;color:var(--ink-muted);font-weight:600;">{esc(format_date(note.get("date", "")))}</span>
      </div>
    </article>
    """


def render_book_card(book: dict, config: dict, prefix: str) -> str:
    atype = book.get("access_type", "recommended")
    is_local_pdf = atype == "local_pdf"
    is_free = atype in ("free_open", "local_pdf")
    badge_cls = "badge-open" if is_local_pdf else ("badge-teal" if is_free else "badge-indigo")
    badge_lbl = "Free PDF" if is_local_pdf else ("Free Open Access" if is_free else "Recommended Print")
    tags = "".join(f'<span class="tag">{esc(t)}</span>' for t in book.get("exam_tags", [])[:4])
    cat_attr = "local_pdf" if is_local_pdf else ("free" if is_free else "recommended")
    search_blob = " ".join([
        book.get("title", ""),
        book.get("author", ""),
        book.get("category", ""),
        " ".join(book.get("exam_tags", [])),
    ])

    if is_local_pdf:
        pdf_href = f"{prefix}{book['pdf_path']}"
        action_html = (
            f'<div class="btn-row" style="gap:6px;">'
            f'<button class="btn btn-primary btn-sm" type="button" data-open-pdf="{esc(pdf_href)}" data-pdf-title="{esc(book["title"])}">📖 Open PDF Here</button>'
            f'<a class="btn btn-ghost btn-sm" href="{esc(pdf_href)}" download>Download</a>'
            f'</div>'
        )
    else:
        url = book_link(book, config)
        rel = "noopener noreferrer" if is_free else "nofollow sponsored noopener noreferrer"
        action_html = f'<a class="btn {"btn-ghost" if is_free else "btn-secondary"} btn-sm" href="{esc(url)}" target="_blank" rel="{rel}">{esc(book.get("cta_label", "Open Link"))} ↗</a>'

    return f"""
    <article class="card" data-item data-id="book-{esc(book['id'])}" data-category="{esc(cat_attr)}" data-search="{esc(search_blob)}">
      <div class="card-top">
        <span class="badge {badge_cls}">{esc(badge_lbl)}</span>
        <span class="badge badge-neutral">{esc(book.get("edition", ""))}</span>
      </div>
      <h3>{esc(book['title'])}</h3>
      <p style="font-weight:700;color:var(--ink);font-size:0.84rem;">By {esc(book.get("author", ""))}</p>
      <p>{esc(book.get("description", ""))}</p>
      <div class="tag-list">{tags}</div>
      <div class="card-footer">
        {action_html}
        <button class="bookmark-btn" type="button" data-bookmark="book-{esc(book['id'])}">☆ Save</button>
      </div>
    </article>
    """


def build_home(config, log, jobs, notes, queue, books, sources, all_mcqs, lookup_index):
    featured_note = notes[0] if notes else None
    urgent_jobs = jobs[:4]
    recent_notes = notes[:3]
    featured_books = [b for b in books if b.get("access_type") == "local_pdf"][:3]
    pdf_count = sum(1 for b in books if b.get("access_type") == "local_pdf")

    holo_html = ""
    if featured_note:
        mcq_count = len(featured_note.get("mcqs", []))
        mcq_label = f"{mcq_count} Practice MCQ" if mcq_count == 1 else f"{mcq_count} Practice MCQs"
        holo_html = f"""
        <div class="holo-stage" data-holo-stage>
          <div class="holo-orbit" aria-hidden="true"></div>
          <div class="holo-deck" data-holo-deck>
            <div class="holo-chip holo-chip-1">📚 Daily Exam Prep</div>
            <div class="holo-chip holo-chip-2">📄 {pdf_count} Free PDF Handbooks</div>
            <div class="spotlight-card">
              <div class="spotlight-label">
                <span>Today's High-Yield Note</span>
                <span class="badge badge-teal">{esc(featured_note['subject'])}</span>
              </div>
              <h2><a style="color:var(--ink);" href="notes/{esc(featured_note['slug'])}.html">{esc(featured_note['title'])}</a></h2>
              <p>{esc(featured_note['summary'])}</p>
              <div class="card-meta" style="margin-bottom:16px;">
                <span>{esc(format_date(featured_note.get('date', '')))}</span>
                <span>{esc(featured_note.get('read_time', '5 min read'))}</span>
                <span>{mcq_label}</span>
              </div>
              <div class="btn-row">
                <a class="btn btn-primary btn-sm" href="notes/{esc(featured_note['slug'])}.html">Read Now →</a>
                <a class="btn btn-ghost btn-sm" href="quiz/index.html">MCQ Bank ({len(all_mcqs)})</a>
              </div>
            </div>
          </div>
        </div>
        """

    portal_links = "\n".join(
        f'<a class="portal-link" href="{esc(p["url"])}" target="_blank" rel="noopener noreferrer">'
        f'<span>{esc(p["name"])}<small>{esc(p["category"])}</small></span><span>↗</span></a>'
        for p in sources.get("official_portals", [])
    )

    tg_url = (config.get("social", {}).get("telegram") or "").strip()
    tg_hero_btn = (
        f'<a class="btn btn-secondary" href="{esc(tg_url)}" target="_blank" rel="noopener noreferrer">Join Telegram ↗</a>'
        if tg_url else ""
    )

    body = f"""
    <section class="hero">
      <div class="container">
        <div class="hero-grid">
          <div>
            <span class="eyebrow">India's Daily Nursing Career & Exam Hub</span>
            <h1>Master <span class="grad-text">Nursing Jobs, Exam Notes & PDFs</span> in One Place</h1>
            <p class="lead">Browse permanent, contractual & semi-government nursing jobs across Indian states with official notice and apply links. Revise high-yield NORCET, CHO & GNM notes and read free nursing PDF handbooks directly on your device.</p>
            <div class="btn-row">
              <a class="btn btn-primary" href="jobs/index.html">Browse Nursing Jobs</a>
              <a class="btn btn-secondary" href="books/index.html">PDF Handbooks</a>
              <a class="btn btn-violet" href="quiz/index.html">Practice MCQs</a>
              <a class="btn btn-ghost" href="tools/index.html">Clinical Tools</a>
              {tg_hero_btn}
            </div>
          </div>
          {holo_html}
        </div>

        <div class="stat-strip">
          <div class="stat-box">
            <div class="stat-value">{len(jobs)}</div>
            <div class="stat-label">Jobs & Official Trackers</div>
          </div>
          <div class="stat-box">
            <div class="stat-value">{len(notes)}</div>
            <div class="stat-label">Study Notes</div>
          </div>
          <div class="stat-box">
            <div class="stat-value">{len(all_mcqs)}</div>
            <div class="stat-label">Practice MCQs</div>
          </div>
          <div class="stat-box">
            <div class="stat-value">{pdf_count}</div>
            <div class="stat-label">Free PDF Handbooks</div>
          </div>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>Latest Jobs: Permanent, Contractual & Semi-Govt</h2>
            <p>Direct links to official notification PDF archives and verified application portals.</p>
          </div>
          <a class="btn btn-secondary btn-sm" href="jobs/index.html">Filter by State →</a>
        </div>
        <div class="grid-2">
          {''.join(render_job_card(j, '') for j in urgent_jobs)}
        </div>
        {ad_slot_html(config, "home_mid")}
      </div>
    </section>

    <section class="section section-alt">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>Free Nursing PDF Handbooks</h2>
            <p>Read, zoom, print, or download PulsePath study handbooks right inside your browser.</p>
          </div>
          <a class="btn btn-secondary btn-sm" href="books/index.html">Full Library →</a>
        </div>
        <div class="grid-3">
          {''.join(render_book_card(b, config, '') for b in featured_books)}
        </div>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>Latest Daily Exam Prep Notes</h2>
            <p>NORCET, ESIC, RRB, CHO & GNM structured tables, mnemonics, and bedside MCQs.</p>
          </div>
          <a class="btn btn-secondary btn-sm" href="notes/index.html">All Notes →</a>
        </div>
        <div class="grid-3">
          {''.join(render_note_card(n, '') for n in recent_notes)}
        </div>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>Healthcare & Clinical Calculators</h2>
            <p>Instant bedside & exam-prep tools: IV drip rate, drug math, ABG ROME, GCS, APGAR, BMI, Parkland burns & pregnancy EDD.</p>
          </div>
          <a class="btn btn-primary btn-sm" href="tools/index.html">Open All 8 Tools →</a>
        </div>
        <div class="grid-3">
          <div class="card"><h3>💧 IV Drip & Drug Math</h3><p>Calculate exact gtt/min, mL/hr, and Desire/Have × Volume medication doses safely.</p><div class="card-footer"><a class="btn btn-ghost btn-sm" href="tools/index.html#iv-drip">Open Tool →</a></div></div>
          <div class="card"><h3>🫁 ABG & GCS Scorers</h3><p>Instant ROME acid-base interpretation and interactive Glasgow Coma Scale scoring.</p><div class="card-footer"><a class="btn btn-ghost btn-sm" href="tools/index.html#abg">Open Tool →</a></div></div>
          <div class="card"><h3>🤰 EDD, APGAR & Burns</h3><p>Naegele's pregnancy due date, newborn APGAR 0–10, and Parkland LR burn resuscitation.</p><div class="card-footer"><a class="btn btn-ghost btn-sm" href="tools/index.html#edd">Open Tool →</a></div></div>
        </div>
      </div>
    </section>

    <section class="section section-alt">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>Verified Official Recruitment Portals</h2>
            <p>Always verify final PDFs and fees directly on primary government websites.</p>
          </div>
        </div>
        <div class="portal-grid">{portal_links}</div>
      </div>
    </section>
    """

    write_file(
        "index.html",
        layout(
            config=config,
            log=log,
            title=f"{config['site_name']} — Nursing Jobs, Daily Notes & PDF Books",
            description=config["description"],
            prefix="",
            active_nav="home",
            lookup_index=lookup_index,
            canonical_path="/",
            body_html=body,
        ),
    )


def build_jobs(config, log, jobs, sources, lookup_index):
    states = sorted({j.get("state", "All India") for j in jobs})
    state_options = ['<option value="all">All States & India</option>'] + [
        f'<option value="{esc(s.lower())}">{esc(s)}</option>' for s in states
    ]

    pills = [
        '<button class="pill active" type="button" data-filter-pill="all">All Types</button>',
        '<button class="pill" type="button" data-filter-pill="wb-priority">⭐ West Bengal</button>',
        '<button class="pill" type="button" data-filter-pill="permanent">Permanent Govt</button>',
        '<button class="pill" type="button" data-filter-pill="contractual">Contractual / NHM</button>',
        '<button class="pill" type="button" data-filter-pill="semi-govt">Semi-Govt / Autonomous</button>',
        '<button class="pill" type="button" data-filter-pill="saved">Saved (<span data-saved-count>0</span>)</button>',
    ]

    portal_links = "\n".join(
        f'<a class="portal-link" href="{esc(p["url"])}" target="_blank" rel="noopener noreferrer">'
        f'<span>{esc(p["name"])}<small>{esc(p["category"])}</small></span><span>↗</span></a>'
        for p in sources.get("official_portals", [])
    )

    tg_url = (config.get("social", {}).get("telegram") or "").strip()
    tg_hero_btn = (
        f'<a class="btn btn-secondary" href="{esc(tg_url)}" target="_blank" rel="noopener noreferrer">Join Telegram ↗</a>'
        if tg_url else ""
    )

    body = f"""
    <section class="page-banner">
      <div class="container">
        <div class="breadcrumb"><a href="../index.html">Home</a> / <span>Jobs</span></div>
        <h1>State-Wise, Contractual & Semi-Govt Nursing Jobs</h1>
        <p>Filter {len(jobs)} active official trackers covering Permanent Govt, Contractual NHM/CHO, Autonomous (AIIMS, PGIMER, JIPMER, NIMHANS), PSU Hospitals, and state recruitment boards — each with Official Notice PDF & Apply links.</p>
      </div>
    </section>

    <section class="section">
      <div class="container">
        {ad_slot_html(config, "jobs_top")}
        <div class="toolbar">
          <input class="search-input" id="jobs-search" name="jobs-search" type="search" placeholder="Search AIIMS, UP NHM, Bihar, PGIMER, PSU, RRB, CHO..." data-search-input aria-label="Search jobs">
          <select class="select-input" id="state-filter" name="state-filter" data-state-select aria-label="Filter by state">
            {''.join(state_options)}
          </select>
          <div class="filter-pills" style="width:100%;">{''.join(pills)}</div>
        </div>
        <p style="font-size:0.84rem;color:var(--ink-muted);margin:0 0 14px;font-weight:600;" data-result-count>{len(jobs)} shown</p>
        <div class="grid-2" data-filter-grid>
          {''.join(render_job_card(j, '../') for j in jobs)}
          <div class="empty-state hidden" data-empty-state>No jobs match this state/type filter. Try selecting "All States & India".</div>
        </div>

        <div class="notice-box" style="margin-top:26px;">
          <strong>Applicant Notice:</strong> Always verify final eligibility, application fees, and closing dates on the hiring authority's official notification PDF before applying.
        </div>
      </div>
    </section>

    <section class="section section-alt">
      <div class="container">
        <div class="section-head"><div><h2>Direct Official Recruitment Portals</h2></div></div>
        <div class="portal-grid">{portal_links}</div>
      </div>
    </section>
    """

    write_file(
        "jobs/index.html",
        layout(
            config=config,
            log=log,
            title="State, Contractual & Semi-Govt Nursing Jobs",
            description="State-wise nursing job trackers covering Permanent Govt, Contractual NHM/CHO, Semi-Govt, Autonomous, and PSU hospitals with official PDF & apply links.",
            prefix="../",
            active_nav="jobs",
            lookup_index=lookup_index,
            canonical_path="/jobs/",
            body_html=body,
        ),
    )

    for job in jobs:
        emp = job.get("employment_type") or job.get("category", "Govt")
        pdf_url = job.get("notification_pdf_url") or job.get("official_url", "#")
        apply_url = job.get("apply_url") or job.get("official_url", "#")
        highlights_html = "".join(f"<li>{esc(h)}</li>" for h in job.get("highlights", []))
        other_jobs = [j for j in jobs if j["id"] != job["id"]][:5]
        sidebar_jobs = "".join(
            f'<li><a href="{esc(o["slug"])}.html">{esc(o["title"])}<span>{esc(o.get("state", "India"))} · {esc(o.get("employment_type", ""))}</span></a></li>'
            for o in other_jobs
        )
        json_ld = {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": job["title"],
            "description": job.get("summary", ""),
            "datePublished": job.get("posted_date", ""),
            "author": {"@type": "Organization", "name": config["site_name"]},
        }
        detail_body = f"""
        <section class="page-banner">
          <div class="container">
            <div class="breadcrumb"><a href="../index.html">Home</a> / <a href="index.html">Jobs</a> / <span>{esc(job.get('state', 'India'))}</span></div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px;">
              <span class="badge {emp_badge_class(emp)}">{esc(emp)}</span>
              <span class="badge {status_badge_class(job.get('status', ''))}">{esc(job.get('status', 'Open'))}</span>
              <span class="badge badge-neutral">📍 {esc(job.get('state', 'All India'))}</span>
            </div>
            <h1>{esc(job['title'])}</h1>
            <p>{esc(job.get('organization', ''))} · Source: {esc(job.get('source_name', 'Official Portal'))}</p>
          </div>
        </section>

        <section class="section">
          <div class="container">
            <div class="article-layout">
              <article class="article-body">
                <p class="article-prose" style="margin-top:0;">{esc(job.get('summary', ''))}</p>

                <div class="btn-row" style="margin:20px 0;">
                  <a class="btn btn-primary" href="{esc(apply_url)}" target="_blank" rel="noopener noreferrer">Apply Online Portal ↗</a>
                  <a class="btn btn-violet" href="{esc(pdf_url)}" target="_blank" rel="noopener noreferrer">{"Official PDF ↗" if ".pdf" in (pdf_url or "").lower() else ("Official Notices Archive ↗" if job.get("is_portal_tracker") else "Read Source Notice ↗")}</a>
                  <button class="btn btn-secondary" type="button" data-copy-link>Copy Link</button>
                  <button class="bookmark-btn" type="button" data-bookmark="job-{esc(job['id'])}">☆ Save</button>
                </div>

                <div class="info-grid">
                  <div class="info-item"><div class="label">Organization</div><div class="value">{esc(job.get('organization', '—'))}</div></div>
                  <div class="info-item"><div class="label">State / Region</div><div class="value">{esc(job.get('state', 'All India'))}</div></div>
                  <div class="info-item"><div class="label">Employment Type</div><div class="value">{esc(emp)}</div></div>
                  <div class="info-item"><div class="label">Qualification</div><div class="value">{esc(job.get('qualification', 'Check notice'))}</div></div>
                  <div class="info-item"><div class="label">Pay Scale</div><div class="value">{esc(job.get('pay_scale', 'As per notice'))}</div></div>
                  <div class="info-item"><div class="label">Updated / Cycle</div><div class="value">{esc(format_date(job.get('posted_date', '')))} → {esc(format_date(job.get('last_date', '')))}</div></div>
                </div>

                <h2>Key Details & Checklist</h2>
                <ul class="key-points">{highlights_html}</ul>

                <div class="notice-box" style="margin-top:24px;">
                  <strong>Applicant Safety:</strong> Always read the complete official PDF advertisement on the organization's own domain before submitting fees or personal documents.
                </div>
                {ad_slot_html(config, "article_bottom")}
              </article>

              <aside class="sidebar-col">
                <div class="sidebar-box">
                  <h3>More Job Trackers</h3>
                  <ul class="sidebar-list">{sidebar_jobs}</ul>
                </div>
                <div class="sidebar-box">
                  <h3>Prep for This Exam</h3>
                  <div class="btn-row">
                    <a class="btn btn-primary btn-sm" href="../quiz/index.html">MCQ Bank</a>
                    <a class="btn btn-ghost btn-sm" href="../books/index.html">Open PDFs</a>
                  </div>
                </div>
              </aside>
            </div>
          </div>
        </section>
        """
        write_file(
            f"jobs/{job['slug']}.html",
            layout(
                config=config,
                log=log,
                title=job["title"],
                description=job.get("summary", ""),
                prefix="../",
                active_nav="jobs",
                lookup_index=lookup_index,
                canonical_path=f"/jobs/{job['slug']}.html",
                body_html=detail_body,
                json_ld=json_ld,
            ),
        )


def build_notes(config, log, notes, queue, lookup_index):
    subjects = sorted({n.get("subject", "General") for n in notes})
    pills = ['<button class="pill active" type="button" data-filter-pill="all">All Subjects</button>'] + [
        f'<button class="pill" type="button" data-filter-pill="{esc(s.lower())}">{esc(s)}</button>'
        for s in subjects
    ]

    upcoming_rows = "".join(
        f'<tr><td>Day {i}</td><td><strong>{esc(q["title"])}</strong></td>'
        f'<td><span class="badge badge-violet">{esc(q["subject"])}</span></td>'
        f'<td>{len(q.get("mcqs", []))} MCQ</td></tr>'
        for i, q in enumerate(queue, 1)
    )

    tg_url = (config.get("social", {}).get("telegram") or "").strip()
    tg_hero_btn = (
        f'<a class="btn btn-secondary" href="{esc(tg_url)}" target="_blank" rel="noopener noreferrer">Join Telegram ↗</a>'
        if tg_url else ""
    )

    body = f"""
    <section class="page-banner">
      <div class="container">
        <div class="breadcrumb"><a href="../index.html">Home</a> / <span>Daily Notes</span></div>
        <h1>Daily Nursing Exam Notes</h1>
        <p>Concise, high-yield revision notes with clinical tables, memory hooks, and self-test MCQs for NORCET, CHO, ESIC, RRB & GNM preparation.</p>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <div class="toolbar">
          <input class="search-input" id="notes-search" name="notes-search" type="search" placeholder="Search ABG, lab values, ECG, immunization, PPH, antidotes..." data-search-input aria-label="Search notes">
          <div class="filter-pills">{''.join(pills)}</div>
        </div>
        <p style="font-size:0.84rem;color:var(--ink-muted);margin:0 0 14px;font-weight:600;" data-result-count>{len(notes)} shown</p>
        <div class="grid-3" data-filter-grid>
          {''.join(render_note_card(n, '../') for n in notes)}
          <div class="empty-state hidden" data-empty-state>No notes match your search. Try another nursing keyword.</div>
        </div>
      </div>
    </section>
    """

    write_file(
        "notes/index.html",
        layout(
            config=config,
            log=log,
            title="Daily Nursing Notes — Exam Revision",
            description="Daily high-yield nursing exam notes with tables, mnemonics, and MCQs covering NORCET, CHO, ESIC, RRB & GNM.",
            prefix="../",
            active_nav="notes",
            lookup_index=lookup_index,
            canonical_path="/notes/",
            body_html=body,
        ),
    )

    for note in notes:
        points_html = "".join(f"<li>{esc(p)}</li>" for p in note.get("key_points", []))
        table_html = ""
        if note.get("table"):
            t = note["table"]
            th = "".join(f"<th>{esc(h)}</th>" for h in t.get("headers", []))
            rows = "".join(
                f"<tr>{''.join(f'<td>{esc(c)}</td>' for c in r)}</tr>"
                for r in t.get("rows", [])
            )
            table_html = f"""
            <h2>{esc(t.get('caption', 'Quick Reference Table'))}</h2>
            <div class="table-wrap">
              <table class="data-table"><thead><tr>{th}</tr></thead><tbody>{rows}</tbody></table>
            </div>
            """

        mnemonic_html = ""
        if note.get("mnemonic"):
            m = note["mnemonic"]
            mnemonic_html = f"""
            <div class="mnemonic-box">
              <strong>{esc(m.get('title', 'Memory Hook'))}</strong>
              <p>{esc(m.get('text', ''))}</p>
            </div>
            """

        mcqs_html = ""
        if note.get("mcqs"):
            blocks = []
            for idx, q in enumerate(note["mcqs"], 1):
                opts = "".join(
                    f'<button type="button" class="quiz-opt">{chr(65 + i)}. {esc(opt)}</button>'
                    for i, opt in enumerate(q.get("options", []))
                )
                blocks.append(f"""
                <div class="quiz-card" data-inline-mcq data-answer="{int(q.get('answer_index', 0))}">
                  <p class="quiz-q">Q{idx}. {esc(q.get('question', ''))}</p>
                  <div class="quiz-options">{opts}</div>
                  <div class="quiz-explanation hidden"><strong>Rationale:</strong> {esc(q.get('explanation', ''))}</div>
                </div>
                """)
            mcqs_html = f"<h2>Practice Check (Self-Test)</h2>{''.join(blocks)}"

        related = [n for n in notes if n["id"] != note["id"]][:4]
        sidebar_notes = "".join(
            f'<li><a href="{esc(r["slug"])}.html">{esc(r["title"])}<span>{esc(r["subject"])} · {esc(r.get("read_time", ""))}</span></a></li>'
            for r in related
        )

        json_ld = {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": note["title"],
            "description": note.get("summary", ""),
            "datePublished": note.get("date", ""),
            "articleSection": note.get("subject", "Nursing"),
            "author": {"@type": "Organization", "name": config["site_name"]},
        }

        detail_body = f"""
        <section class="page-banner">
          <div class="container">
            <div class="breadcrumb"><a href="../index.html">Home</a> / <a href="index.html">Daily Notes</a> / <span>{esc(note['subject'])}</span></div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px;">
              <span class="badge badge-teal">{esc(note['subject'])}</span>
              <span class="badge badge-neutral">{esc(note.get('read_time', '5 min read'))}</span>
              <span class="badge badge-open">{esc(note.get('difficulty', 'High-Yield'))}</span>
            </div>
            <h1>{esc(note['title'])}</h1>
            <p>Published {esc(format_date(note.get('date', '')))} · {esc(note.get('summary', ''))}</p>
          </div>
        </section>

        <section class="section">
          <div class="container">
            <div class="article-layout">
              <article class="article-body">
                <div class="btn-row no-print" style="margin-bottom:18px;">
                  <button class="btn btn-primary btn-sm" type="button" data-print-page>Print / Save PDF</button>
                  <button class="btn btn-secondary btn-sm" type="button" data-copy-link>Copy Link</button>
                  <button class="bookmark-btn" type="button" data-bookmark="note-{esc(note['id'])}">☆ Save Note</button>
                </div>

                <h2>Key Exam Takeaways</h2>
                <div class="article-prose"><ul class="key-points">{points_html}</ul></div>
                {table_html}
                {mnemonic_html}
                {mcqs_html}

                <div class="notice-box" style="margin-top:24px;">
                  <strong>Educational Note:</strong> Summaries are for exam revision only and do not replace clinical judgment, physician orders, or institutional protocols.
                </div>
                {ad_slot_html(config, "article_bottom")}
              </article>

              <aside class="sidebar-col">
                <div class="sidebar-box">
                  <h3>More Daily Notes</h3>
                  <ul class="sidebar-list">{sidebar_notes}</ul>
                </div>
                <div class="sidebar-box">
                  <h3>Prefer PDFs?</h3>
                  <p style="font-size:0.86rem;color:var(--ink-soft);margin:0 0 12px;">Open our bundled open-access nursing handbooks directly in your browser.</p>
                  <a class="btn btn-primary btn-sm" href="../books/index.html">Open PDF Library →</a>
                </div>
              </aside>
            </div>
          </div>
        </section>
        """
        write_file(
            f"notes/{note['slug']}.html",
            layout(
                config=config,
                log=log,
                title=note["title"],
                description=note.get("summary", ""),
                prefix="../",
                active_nav="notes",
                lookup_index=lookup_index,
                canonical_path=f"/notes/{note['slug']}.html",
                body_html=detail_body,
                json_ld=json_ld,
            ),
        )


def build_quiz(config, log, all_mcqs, lookup_index):
    subjects = sorted({q["subject"] for q in all_mcqs})
    pub_count = sum(1 for q in all_mcqs if q.get("published"))
    pills = ['<button class="pill active" type="button" data-quiz-subject="all">All Subjects</button>'] + [
        f'<button class="pill" type="button" data-quiz-subject="{esc(s.lower())}">{esc(s)}</button>'
        for s in subjects
    ]

    tg_url = (config.get("social", {}).get("telegram") or "").strip()
    tg_hero_btn = (
        f'<a class="btn btn-secondary" href="{esc(tg_url)}" target="_blank" rel="noopener noreferrer">Join Telegram ↗</a>'
        if tg_url else ""
    )

    body = f"""
    <section class="page-banner">
      <div class="container">
        <div class="breadcrumb"><a href="../index.html">Home</a> / <span>Quiz</span></div>
        <h1>Nursing MCQ Practice Quiz</h1>
        <p>Practice {len(all_mcqs)} high-yield exam MCQs with instant clinical rationales across Fundamentals, Medical-Surgical, Pharmacology, OBG, Pediatrics & Community Health.</p>
      </div>
    </section>

    <section class="section">
      <div class="container" data-quiz-app>
        <div class="quiz-hud">
          <div class="quiz-hud-stats">
            <span>Score: <strong data-quiz-score>0 / 0</strong></span>
            <span data-quiz-progress>0 answered</span>
          </div>
          <div class="btn-row" style="gap:7px;">
            <button class="pill active" type="button" data-quiz-bank="all">All Questions ({len(all_mcqs)})</button>
            <button class="pill" type="button" data-quiz-bank="published">Quick Set ({pub_count})</button>
            <button class="btn btn-secondary btn-sm" type="button" data-quiz-reset>Restart</button>
          </div>
        </div>

        <div class="filter-pills" style="margin-bottom:20px;">{''.join(pills)}</div>
        <div data-quiz-list></div>
      </div>
    </section>
    """
    extra = f"<script>window.PULSEPATH_QUIZ = {json.dumps(all_mcqs, ensure_ascii=False)};</script>"
    write_file(
        "quiz/index.html",
        layout(
            config=config,
            log=log,
            title="Nursing MCQ Practice Quiz — Full 30-Day Bank",
            description="Practice high-yield nursing MCQs with rationales across Fundamentals, Med-Surg, Pharmacology, OBG, Pediatrics, Community Health & Psychiatry.",
            prefix="../",
            active_nav="quiz",
            lookup_index=lookup_index,
            canonical_path="/quiz/",
            body_html=body,
            extra_scripts=extra,
        ),
    )


def build_books(config, log, books, lookup_index):
    tg_url = (config.get("social", {}).get("telegram") or "").strip()
    tg_hero_btn = (
        f'<a class="btn btn-secondary" href="{esc(tg_url)}" target="_blank" rel="noopener noreferrer">Join Telegram ↗</a>'
        if tg_url else ""
    )

    body = f"""
    <section class="page-banner">
      <div class="container">
        <div class="breadcrumb"><a href="../index.html">Home</a> / <span>PDF Books</span></div>
        <h1>Nursing Books & Free PDF Handbooks</h1>
        <p>Read and download free PulsePath study handbooks right in your browser, explore official WHO, CDC & OpenStax manuals, or browse recommended standard textbooks.</p>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <div class="toolbar">
          <input class="search-input" id="books-search" name="books-search" type="search" placeholder="Search PDF handbooks, Saunders, Target High, PR Yadav, OpenStax..." data-search-input aria-label="Search books">
          <div class="filter-pills">
            <button class="pill active" type="button" data-filter-pill="all">All ({len(books)})</button>
            <button class="pill" type="button" data-filter-pill="local_pdf">Free PDFs</button>
            <button class="pill" type="button" data-filter-pill="free">Official Open</button>
            <button class="pill" type="button" data-filter-pill="recommended">Print Textbooks</button>
            <button class="pill" type="button" data-filter-pill="saved">Saved (<span data-saved-count>0</span>)</button>
          </div>
        </div>
        <p style="font-size:0.84rem;color:var(--ink-muted);margin:0 0 14px;font-weight:600;" data-result-count>{len(books)} shown</p>
        <div class="grid-3" data-filter-grid>
          {''.join(render_book_card(b, config, '../') for b in books)}
          <div class="empty-state hidden" data-empty-state>No books match your search. Try another title or filter.</div>
        </div>

        <div class="notice-box" style="margin-top:26px;">
          <strong>Note:</strong> Commercial textbook links direct to official storefronts. Free handbooks and open manuals link directly to PulsePath PDFs, OpenStax, WHO, and CDC.
        </div>
      </div>
    </section>
    """
    write_file(
        "books/index.html",
        layout(
            config=config,
            log=log,
            title="Nursing Books & In-Browser Open PDF Handbooks",
            description="Open free PulsePath nursing exam PDF handbooks directly inside the browser plus curated OpenStax, WHO, CDC, and recommended nursing textbooks.",
            prefix="../",
            active_nav="books",
            lookup_index=lookup_index,
            canonical_path="/books/",
            body_html=body,
        ),
    )


def build_about(config, log, lookup_index):
    history_rows = "".join(
        f'<tr><td>{esc(format_date(h.get("timestamp_utc", "")[:10]))}</td>'
        f'<td><span class="badge badge-open">{esc(h.get("status", "ok"))}</span></td>'
        f'<td>{esc(h.get("summary", ""))}</td></tr>'
        for h in (log.get("history") or [])[:8]
    )

    tg_url = (config.get("social", {}).get("telegram") or "").strip()
    tg_hero_btn = (
        f'<a class="btn btn-secondary" href="{esc(tg_url)}" target="_blank" rel="noopener noreferrer">Join Telegram ↗</a>'
        if tg_url else ""
    )

    body = f"""
    <section class="page-banner">
      <div class="container">
        <div class="breadcrumb"><a href="../index.html">Home</a> / <span>About & Policies</span></div>
        <h1>About {esc(config['site_name'])}</h1>
        <p>A clear, dependable resource built for nursing students and registered nurses across India.</p>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <div class="article-layout">
          <div class="article-body">
            <h2 style="margin-top:0;">Our Mission</h2>
            <p class="article-prose">{esc(config['site_name'])} brings together <strong>state-wise permanent, contractual & semi-government nursing job updates</strong>, <strong>high-yield daily exam notes with MCQs</strong>, and <strong>free downloadable PDF study handbooks</strong> in one fast, distraction-free website.</p>

            <h2 id="editorial">Editorial Standards</h2>
            <ul class="key-points">
              <li>Every recruitment listing links directly to the hiring authority's official portal or original news source for verification.</li>
              <li>Study notes and MCQ rationales focus on standard NORCET, ESIC, RRB, NHM, CHO, and GNM exam topics.</li>
              <li>We share only original open-access PDF handbooks and legitimate official publisher resources.</li>
            </ul>

            <h2 id="disclaimer">Medical & Jobs Disclaimer</h2>
            <p class="article-prose">Study notes, MCQs, and handbooks are strictly for educational exam preparation and do not replace clinical judgment, institutional protocols, or physician orders. {esc(config['site_name'])} is an independent educational portal not affiliated with AIIMS, ESIC, RRB, NHM, PGIMER, JIPMER, NIMHANS, or INC.</p>

            <h2 id="privacy">Privacy Policy</h2>
            <p class="article-prose">No login or server account is required. Theme preference and saved bookmarks stay locally in your browser's <code>localStorage</code>. If display ads (such as Google AdSense) are enabled later, standard cookie disclosures will be updated on this page.</p>
          </div>

          <aside class="sidebar-col">
            <div class="sidebar-box">
              <h3>Contact</h3>
              <p style="font-size:0.88rem;color:var(--ink-soft);margin:0;">Spot an outdated link or want a topic added?<br><strong style="display:inline-block;margin-top:8px;">{esc(config.get('contact_email', ''))}</strong></p>
            </div>
            <div class="sidebar-box">
              <h3>Quick Links</h3>
              <ul class="sidebar-list">
                <li><a href="../jobs/index.html">State & Govt Jobs</a></li>
                <li><a href="../notes/index.html">Daily Notes</a></li>
                <li><a href="../quiz/index.html">Full MCQ Bank</a></li>
                <li><a href="../books/index.html">Open PDF Library</a></li>
              </ul>
            </div>
          </aside>
        </div>
      </div>
    </section>
    """
    write_file(
        "about/index.html",
        layout(
            config=config,
            log=log,
            title=f"About & Policies — {config['site_name']}",
            description="About PulsePath, automation log, copyright policy, privacy policy, and official-source disclaimer.",
            prefix="../",
            active_nav="about",
            lookup_index=lookup_index,
            canonical_path="/about/",
            body_html=body,
        ),
    )


def build_tools(config, log, lookup_index):
    body = """
    <section class="page-banner">
      <div class="container">
        <div class="breadcrumb"><a href="../index.html">Home</a> / <span>Clinical Tools</span></div>
        <h1>Healthcare & Nursing Clinical Calculators</h1>
        <p>8 fast, interactive nursing calculators for exam prep and quick clinical reference — works offline right in your browser.</p>
      </div>
    </section>

    <section class="section" data-tools-app>
      <div class="container">
        <div class="grid-2">
          <div class="tool-card" id="iv-drip">
            <div class="card-top"><span class="badge badge-teal">IV Therapy</span><span class="badge badge-neutral">gtt/min & mL/hr</span></div>
            <h3>💧 IV Drip Rate & Infusion Calculator</h3>
            <p class="tool-desc">Compute manual drop rate and infusion pump rate quickly.</p>
            <div class="tool-row-3">
              <div class="tool-field"><label for="iv-vol">Volume (mL)</label><input id="iv-vol" name="iv-vol" class="tool-input" type="number" min="1" value="1000"></div>
              <div class="tool-field"><label for="iv-hrs">Time (hr)</label><input id="iv-hrs" name="iv-hrs" class="tool-input" type="number" min="0.25" step="0.25" value="8"></div>
              <div class="tool-field"><label for="iv-drop">Drop Factor</label><select id="iv-drop" name="iv-drop" class="tool-select"><option value="10">10 gtt/mL</option><option value="15" selected>15 gtt/mL</option><option value="20">20 gtt/mL</option><option value="60">60 (Micro)</option></select></div>
            </div>
            <div class="tool-result" id="iv-out"></div>
          </div>

          <div class="tool-card" id="dosage">
            <div class="card-top"><span class="badge badge-teal">Pharmacology</span><span class="badge badge-neutral">D / H × V</span></div>
            <h3>💊 Drug Dosage Calculator</h3>
            <p class="tool-desc">Enter desired and available strengths in matching units (e.g. both mg).</p>
            <div class="tool-row-3">
              <div class="tool-field"><label for="dose-desired">Desired</label><input id="dose-desired" name="dose-desired" class="tool-input" type="number" min="0" step="any" value="500"></div>
              <div class="tool-field"><label for="dose-have">Have</label><input id="dose-have" name="dose-have" class="tool-input" type="number" min="0" step="any" value="250"></div>
              <div class="tool-field"><label for="dose-vol">Volume (mL/tab)</label><input id="dose-vol" name="dose-vol" class="tool-input" type="number" min="0" step="any" value="5"></div>
            </div>
            <div class="tool-result" id="dose-out"></div>
          </div>

          <div class="tool-card" id="bmi">
            <div class="card-top"><span class="badge badge-open">Assessment</span><span class="badge badge-neutral">WHO + Devine</span></div>
            <h3>⚖️ BMI & Ideal Body Weight</h3>
            <p class="tool-desc">Body Mass Index classification and adult Ideal Body Weight estimate.</p>
            <div class="tool-row-3">
              <div class="tool-field"><label for="bmi-wt">Weight (kg)</label><input id="bmi-wt" name="bmi-wt" class="tool-input" type="number" min="1" step="0.1" value="64"></div>
              <div class="tool-field"><label for="bmi-ht">Height (cm)</label><input id="bmi-ht" name="bmi-ht" class="tool-input" type="number" min="60" step="0.5" value="165"></div>
              <div class="tool-field"><label for="bmi-sex">Sex</label><select id="bmi-sex" name="bmi-sex" class="tool-select"><option value="male">Male</option><option value="female">Female</option></select></div>
            </div>
            <div class="tool-result" id="bmi-out"></div>
          </div>

          <div class="tool-card" id="edd">
            <div class="card-top"><span class="badge badge-violet">OBG / Midwifery</span><span class="badge badge-neutral">Naegele's Rule</span></div>
            <h3>🤰 Pregnancy EDD & Gestational Age</h3>
            <p class="tool-desc">Calculate Estimated Due Date (LMP + 280 days), weeks, and trimester.</p>
            <div class="tool-field"><label for="edd-lmp">First Day of Last Menstrual Period (LMP)</label><input id="edd-lmp" name="edd-lmp" class="tool-input" type="date"></div>
            <div class="tool-result" id="edd-out"></div>
          </div>

          <div class="tool-card" id="parkland">
            <div class="card-top"><span class="badge badge-warn">Emergency</span><span class="badge badge-neutral">4 mL × kg × %</span></div>
            <h3>🔥 Parkland Burns Fluid Calculator</h3>
            <p class="tool-desc">24-hour Lactated Ringer's resuscitation for adult partial/full-thickness burns.</p>
            <div class="tool-row-3">
              <div class="tool-field"><label for="burn-wt">Weight (kg)</label><input id="burn-wt" name="burn-wt" class="tool-input" type="number" min="1" value="70"></div>
              <div class="tool-field"><label for="burn-tbsa">% TBSA</label><input id="burn-tbsa" name="burn-tbsa" class="tool-input" type="number" min="1" max="100" value="30"></div>
              <div class="tool-field"><label for="burn-delay">Delay (hr)</label><input id="burn-delay" name="burn-delay" class="tool-input" type="number" min="0" max="7" step="0.5" value="0"></div>
            </div>
            <div class="tool-result" id="burn-out"></div>
          </div>

          <div class="tool-card" id="abg">
            <div class="card-top"><span class="badge badge-teal">Critical Care</span><span class="badge badge-neutral">ROME Method</span></div>
            <h3>🫁 ABG Interpretation Checker</h3>
            <p class="tool-desc">Identify primary acid-base disorder and compensation status instantly.</p>
            <div class="tool-row-3">
              <div class="tool-field"><label for="abg-ph">pH</label><input id="abg-ph" name="abg-ph" class="tool-input" type="number" step="0.01" value="7.28"></div>
              <div class="tool-field"><label for="abg-co2">PaCO₂ (mmHg)</label><input id="abg-co2" name="abg-co2" class="tool-input" type="number" step="1" value="54"></div>
              <div class="tool-field"><label for="abg-hco3">HCO₃⁻ (mEq/L)</label><input id="abg-hco3" name="abg-hco3" class="tool-input" type="number" step="1" value="24"></div>
            </div>
            <div class="tool-result" id="abg-out"></div>
          </div>

          <div class="tool-card" id="gcs">
            <div class="card-top"><span class="badge badge-indigo">Neurology</span><span class="badge badge-neutral">E4 + V5 + M6</span></div>
            <h3>🧠 Glasgow Coma Scale (GCS) Scorer</h3>
            <p class="tool-desc">Select best observed Eye, Verbal, and Motor responses.</p>
            <div class="tool-row-3">
              <div class="tool-field"><label for="gcs-e">Eye (E)</label><select id="gcs-e" name="gcs-e" class="tool-select"><option value="4" selected>4 Spontaneous</option><option value="3">3 To speech</option><option value="2">2 To pain</option><option value="1">1 None</option></select></div>
              <div class="tool-field"><label for="gcs-v">Verbal (V)</label><select id="gcs-v" name="gcs-v" class="tool-select"><option value="5" selected>5 Oriented</option><option value="4">4 Confused</option><option value="3">3 Words</option><option value="2">2 Sounds</option><option value="1">1 None</option></select></div>
              <div class="tool-field"><label for="gcs-m">Motor (M)</label><select id="gcs-m" name="gcs-m" class="tool-select"><option value="6" selected>6 Obeys</option><option value="5">5 Localizes</option><option value="4">4 Withdraws</option><option value="3">3 Flexion</option><option value="2">2 Extension</option><option value="1">1 None</option></select></div>
            </div>
            <div class="tool-result" id="gcs-out"></div>
          </div>

          <div class="tool-card" id="apgar">
            <div class="card-top"><span class="badge badge-open">Pediatrics / OBG</span><span class="badge badge-neutral">0–10 Score</span></div>
            <h3>👶 APGAR Newborn Score Calculator</h3>
            <p class="tool-desc">Score Appearance, Pulse, Grimace, Activity & Respiration at 1 and 5 min.</p>
            <div class="tool-row">
              <div class="tool-field"><label for="apg-a">Appearance</label><select id="apg-a" name="apg-a" class="tool-select"><option value="2" selected>2 Completely pink</option><option value="1">1 Acrocyanosis</option><option value="0">0 Blue / pale</option></select></div>
              <div class="tool-field"><label for="apg-p">Pulse (HR)</label><select id="apg-p" name="apg-p" class="tool-select"><option value="2" selected>2 ≥100 bpm</option><option value="1">1 <100 bpm</option><option value="0">0 Absent</option></select></div>
              <div class="tool-field"><label for="apg-g">Grimace</label><select id="apg-g" name="apg-g" class="tool-select"><option value="2" selected>2 Cry / sneeze</option><option value="1">1 Grimace</option><option value="0">0 No response</option></select></div>
              <div class="tool-field"><label for="apg-ac">Activity</label><select id="apg-ac" name="apg-ac" class="tool-select"><option value="2" selected>2 Active motion</option><option value="1">1 Some flexion</option><option value="0">0 Limp / flaccid</option></select></div>
            </div>
            <div class="tool-field"><label for="apg-r">Respiration</label><select id="apg-r" name="apg-r" class="tool-select"><option value="2" selected>2 Strong cry</option><option value="1">1 Slow / weak</option><option value="0">0 Absent</option></select></div>
            <div class="tool-result" id="apg-out"></div>
          </div>
        </div>

        <div class="notice-box" style="margin-top:24px;">
          <strong>Clinical Safety Disclaimer:</strong> All calculators are provided strictly for nursing education and exam preparation. Always verify medication doses, fluid orders, and emergency scores with a qualified clinician and institutional protocol before patient care.
        </div>
      </div>
    </section>
    """
    write_file(
        "tools/index.html",
        layout(
            config=config,
            log=log,
            title="Healthcare & Nursing Clinical Calculators",
            description="8 free nursing clinical calculators: IV drip rate, drug dosage, BMI & IBW, pregnancy EDD, Parkland burns formula, ABG ROME interpreter, GCS scorer, and APGAR score.",
            prefix="../",
            active_nav="tools",
            lookup_index=lookup_index,
            canonical_path="/tools/",
            body_html=body,
        ),
    )


def build_seo_files(config, jobs, notes):
    base = (config.get("base_url") or "https://example.pages.dev").rstrip("/")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = ["/", "/jobs/", "/notes/", "/quiz/", "/tools/", "/books/", "/about/"]
    urls += [f"/jobs/{j['slug']}.html" for j in jobs]
    urls += [f"/notes/{n['slug']}.html" for n in notes]

    url_entries = "\n".join(
        f"  <url><loc>{esc(base + u)}</loc><lastmod>{today}</lastmod></url>" for u in urls
    )
    write_file(
        "sitemap.xml",
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{url_entries}\n</urlset>\n',
    )
    write_file("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n")

    items = []
    for n in notes[:10]:
        link = f"{base}/notes/{n['slug']}.html"
        items.append(
            f"  <item><title>[Daily Note] {esc(n['title'])}</title>"
            f"<link>{esc(link)}</link><guid>{esc(n['id'])}</guid>"
            f"<description>{esc(n.get('summary', ''))}</description></item>"
        )
    for j in jobs[:12]:
        link = f"{base}/jobs/{j['slug']}.html"
        items.append(
            f"  <item><title>[Job] {esc(j['title'])}</title>"
            f"<link>{esc(link)}</link><guid>{esc(j['id'])}</guid>"
            f"<description>{esc(j.get('summary', ''))}</description></item>"
        )
    write_file(
        "feed.xml",
        f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0">\n<channel>\n'
        f'  <title>{esc(config["site_name"])}</title>\n  <link>{esc(base)}</link>\n'
        f'  <description>{esc(config["description"])}</description>\n'
        f'{chr(10).join(items)}\n</channel>\n</rss>\n',
    )


def main():
    config = load_json("site_config.json")
    sources = load_json("sources.json")
    jobs = load_json("jobs.json")
    notes = load_json("notes.json")
    queue = load_json("daily_queue.json")
    books = load_json("books.json")
    log = load_json("automation_log.json")

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR, ignore_errors=True)
    (DIST_DIR / "assets").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ASSETS_DIR / "styles.css", DIST_DIR / "assets" / "styles.css")
    shutil.copy2(ASSETS_DIR / "app.js", DIST_DIR / "assets" / "app.js")

    # Copy legally free PulsePath PDF handbooks into dist/library/
    if LIB_DIR.exists():
        (DIST_DIR / "library").mkdir(parents=True, exist_ok=True)
        for pdf in LIB_DIR.glob("*.pdf"):
            shutil.copy2(pdf, DIST_DIR / "library" / pdf.name)

    write_file(".nojekyll", "")

    jobs_sorted = sorted(
        jobs,
        key=lambda x: (0 if (x.get("priority") or (x.get("state") or "").lower() == "west bengal") else 1, -(int((x.get("posted_date") or "0000-00-00")[:10].replace("-", "") or 0))),
    )
    notes_sorted = sorted(notes, key=lambda x: x.get("date", ""), reverse=True)

    all_mcqs = []
    for n in notes_sorted:
        for q in n.get("mcqs", []):
            all_mcqs.append({
                "subject": n.get("subject", "General"),
                "published": True,
                "question": q["question"],
                "options": q["options"],
                "answer_index": q["answer_index"],
                "explanation": q["explanation"],
            })
    for n in queue:
        for q in n.get("mcqs", []):
            all_mcqs.append({
                "subject": n.get("subject", "General"),
                "published": False,
                "question": q["question"],
                "options": q["options"],
                "answer_index": q["answer_index"],
                "explanation": q["explanation"],
            })

    build_home(config, log, jobs_sorted, notes_sorted, queue, books, sources, all_mcqs, build_lookup_index("", jobs_sorted, notes_sorted, queue, books))
    sub_index = build_lookup_index("../", jobs_sorted, notes_sorted, queue, books)
    build_jobs(config, log, jobs_sorted, sources, sub_index)
    build_notes(config, log, notes_sorted, queue, sub_index)
    build_quiz(config, log, all_mcqs, sub_index)
    build_tools(config, log, sub_index)
    build_books(config, log, books, sub_index)
    build_about(config, log, sub_index)
    build_seo_files(config, jobs_sorted, notes_sorted)

    page_count = sum(1 for _ in DIST_DIR.rglob("*.html"))
    pdf_count = sum(1 for _ in (DIST_DIR / "library").glob("*.pdf")) if (DIST_DIR / "library").exists() else 0
    print(f"Built {config['site_name']} -> {DIST_DIR} ({page_count} HTML pages, {len(all_mcqs)} MCQs, {pdf_count} PDFs)")


if __name__ == "__main__":
    main()
