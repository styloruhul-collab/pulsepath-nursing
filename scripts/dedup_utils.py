"""Shared strict nursing-relevance filter & story fingerprinting for PulsePath.

Used by update_daily.py, agent_verify.py, and notify_telegram.py so the website
and Telegram channel NEVER receive off-topic items or duplicate alerts for the
same recruitment/exam event covered by multiple news outlets.
"""

from __future__ import annotations

import re

EXCLUDE_WORDS = (
    "dies", "died", "death", "accident", "murder", "killed", "arrested",
    "assault", "suicide", "obituary", "rape", "crime", "injured", "crashes",
    "draft page", "eoffice", "sl. no.", "sl no", "cancellation of the interview",
    "frequently asked", ".xlsx", "ntpc", "senior resident", "junior resident",
    "teaching faculty", "professors", "audiologist", "mts exam",
    "project technical support", "project research scientist", "pharmacist",
)

NURSING_TITLE_WORDS = (
    "nurse", "nursing", "norcet", "gnm", "anm", "cho",
    "community health officer", "midwif", "staff nurse", "nursing officer",
    "nursing superintendent", "nursing tutor", "mns", "military nursing",
    "paramedical",
)

JOB_SIGNAL_WORDS = (
    "recruit", "vacancy", "vacancies", "notification", "apply", "application",
    "exam", "admit card", "result", "answer key", "allotment", "allocation",
    "counsel", "walk-in", "hiring", "posts", "opening", "merit list", "cutoff",
    "cut-off", "syllabus", "registration", "shortlist", "interview", "fake",
    "debunk", "hoax",
)

STOP_WORDS = {
    "the", "and", "for", "with", "from", "out", "new", "here", "link", "check",
    "download", "pdf", "at", "in", "of", "to", "on", "is", "by", "this", "direct",
    "india", "today", "times", "economic", "jagran", "josh", "careers360", "mirror",
    "adda247", "freejobalert", "com", "career", "power", "pw", "factly", "flip",
    "latest", "updates", "update", "expected", "schedule", "details", "marks",
    "official", "released", "starts", "online", "offline", "apply", "multiple",
    "various", "posts", "post", "vacancy", "vacancies", "recruitment", "notification",
    "notice", "advertisement", "advt", "format", "2024", "2025", "2026", "2027",
    "all", "institute", "medical", "sciences", "dept", "department",
    "nursing", "nurse", "staff", "officer", "government", "govt", "jobs", "job",
}

ORG_PATTERNS = (
    ("norcet12", ("norcet 12", "norcet-12")),
    ("norcet11", ("norcet 11", "norcet-11")),
    ("norcet10", ("norcet 10", "norcet-10")),
    ("norcet", ("norcet",)),
    ("aiims_kalyani", ("aiims kalyani", "aiimskalyani", "aiims), kalyani")),
    ("aiims_delhi", ("aiims new delhi", "ansari nagar", "aiims delhi")),
    ("pgimer", ("pgimer",)),
    ("jipmer", ("jipmer",)),
    ("nimhans", ("nimhans",)),
    ("sgpgi", ("sgpgi",)),
    ("esic", ("esic", "esi nursing")),
    ("rrb", ("rrb", "railway")),
    ("nlc", ("nlc",)),
    ("sail", ("sail",)),
    ("bhel", ("bhel",)),
    ("ntpc", ("ntpc",)),
    ("ongc", ("ongc",)),
    ("gims", ("gims",)),
    ("skau", ("skau",)),
    ("jrhms", ("jrhms",)),
    ("wbhrb", ("wbhrb",)),
    ("kmc", ("kmc", "kolkata municipal")),
    ("mns_army", ("military nursing", "indian army", "army debunks", "army recruiting", "mns", "8959")),
    ("purulia", ("purulia",)),
    ("murshidabad", ("murshidabad",)),
    ("howrah", ("howrah",)),
    ("hooghly", ("hooghly",)),
    ("nadia", ("nadia",)),
    ("malda", ("malda",)),
    ("bankura", ("bankura",)),
    ("birbhum", ("birbhum",)),
    ("bilaspur", ("bilaspur",)),
    ("mp_nhm", ("mp nhm", "nhmmp")),
    ("up_nhm", ("up nhm", "upnrhm")),
    ("dsssb", ("dsssb",)),
    ("uppsc", ("uppsc",)),
)

EVENT_PATTERNS = (
    ("fake_warning", ("fake", "debunk", "hoax", "fraud", "scam", "pib warns", "viral notification")),
    ("answer_key", ("answer key", "response sheet")),
    ("seat_allotment", ("seat allotment", "seat allocation", "merit list", "final list", "final result", "shortlisted")),
    ("admit_card", ("admit card", "hall ticket", "city intimation")),
    ("result", ("result", "scorecard", "cut off", "cutoff")),
    ("exam_date", ("exam date", "exam schedule", "exam analysis")),
    ("vacancy_info", ("total vacancy", "posts offered", "vacancy:")),
    ("recruitment", ("recruitment", "vacancies", "apply online", "walk-in", "hiring", "notification")),
)


def strip_publisher(title: str) -> str:
    return re.sub(r"\s*[-|–]\s*[^-|–]{2,36}$", "", title or "").strip()


def is_clean_nursing_job(title: str, summary: str = "", feed_type: str = "job_news") -> bool:
    """Strict relevance gate: blocks tragedies, generic PDF junk & non-nursing exams."""
    t_low = (title or "").lower()
    full = f"{title} {summary}".lower()

    if len(title.strip()) < 16:
        return False
    if any(bad in t_low for bad in EXCLUDE_WORDS):
        return False
    if feed_type == "health_update":
        return any(k in full for k in ("nurse", "nursing", "midwif", "immunization", "vaccine"))
    # Must mention a nursing/paramedical keyword right inside the TITLE!
    if not any(kw in t_low for kw in NURSING_TITLE_WORDS):
        return False
    if not any(sig in t_low for sig in JOB_SIGNAL_WORDS):
        return False
    return True


def title_tokens(text: str) -> set[str]:
    clean = strip_publisher(text)
    words = re.findall(r"[a-z0-9]{3,}", clean.lower())
    return {w for w in words if w not in STOP_WORDS}


def story_fingerprint(title: str) -> str:
    """Canonical event key like 'mns_army:fake_warning:8959' or 'nlc:recruitment:56'."""
    low = strip_publisher(title).lower()
    low_clean = re.sub(r"[,]", "", low)

    org = "other"
    for key, pats in ORG_PATTERNS:
        if any(p in low_clean for p in pats):
            org = key
            break

    event = "notice"
    for key, pats in EVENT_PATTERNS:
        if any(p in low_clean for p in pats):
            event = key
            break

    # Grab a distinctive vacancy/ref number (ignore years 2020-2030 & common words)
    nums = [n for n in re.findall(r"\b\d{2,5}\b", low_clean) if not (2020 <= int(n) <= 2030)]
    if event == "fake_warning" and org == "mns_army":
        return "mns_army:fake_warning"
    if org == "other":
        toks = sorted(title_tokens(title))[:4]
        return f"generic:{event}:{'-'.join(toks)}"
    if event == "recruitment" and nums:
        return f"{org}:{event}:{nums[0]}"
    return f"{org}:{event}"


def is_duplicate_story(
    title: str,
    existing_titles: list[str],
    existing_fingerprints: set[str],
    overlap_threshold: float = 0.60,
    jaccard_threshold: float = 0.45,
) -> tuple[bool, str]:
    """Returns (is_dup, fingerprint)."""
    fp = story_fingerprint(title)
    if fp and not fp.startswith("generic:notice:") and fp in existing_fingerprints:
        return True, fp

    toks = title_tokens(title)
    if len(toks) >= 2:
        for prev in existing_titles:
            pt = title_tokens(prev)
            if len(pt) < 2:
                continue
            inter = len(toks & pt)
            if inter < 2:
                continue
            overlap = inter / min(len(toks), len(pt))
            jaccard = inter / len(toks | pt)
            if overlap >= overlap_threshold or jaccard >= jaccard_threshold:
                return True, fp

    return False, fp
