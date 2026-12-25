#!/usr/bin/env python3
"""Zero-dependency generator for PulsePath original, legally free nursing PDF handbooks.

Outputs crisp A4 PDF 1.4 files into ./library/ so they can be opened directly
inside the website's built-in PDF Reader modal with zero copyright risk.
"""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
LIB_DIR = ROOT / "library"

PAGE_W = 595.28  # A4 points
PAGE_H = 841.89
MARGIN_X = 42


def pdf_escape(text: str) -> str:
    # Normalize common Unicode symbols to clean ASCII/Latin equivalents for standard Helvetica
    replacements = {
        "—": "-",
        "–": "-",
        "→": "->",
        "↔": "<->",
        "≥": ">=",
        "≤": "<=",
        "×": "x",
        "÷": "/",
        "°": " deg ",
        "µ": "u",
        "⁺": "+",
        "⁻": "-",
        "₂": "2",
        "₃": "3",
        "₄": "4",
        "²": "2",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "·": "|",
        "≈": "~=",
    }
    s = str(text or "")
    for k, v in replacements.items():
        s = s.replace(k, v)
    s = s.encode("latin-1", "replace").decode("latin-1")
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class SimplePDF:
    """Minimal, valid PDF 1.4 writer with A4 multi-page support."""

    def __init__(self, title: str, subtitle: str):
        self.title = title
        self.subtitle = subtitle
        self.pages: list[list[str]] = []
        self.current: list[str] = []
        self.y = 0.0
        self.new_page(is_cover=True)

    def _cmd(self, s: str) -> None:
        self.current.append(s)

    def rect(self, x: float, y: float, w: float, h: float, fill_rgb=None, stroke_rgb=None, lw: float = 0.6):
        self._cmd(f"{lw:.2f} w")
        if fill_rgb:
            self._cmd(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
        if stroke_rgb:
            self._cmd(f"{stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG")
        self._cmd(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re")
        if fill_rgb and stroke_rgb:
            self._cmd("B")
        elif fill_rgb:
            self._cmd("f")
        elif stroke_rgb:
            self._cmd("S")

    def text(self, x: float, y: float, txt: str, size: float = 10, bold: bool = False, rgb=(0.08, 0.14, 0.17)):
        font = "F2" if bold else "F1"
        self._cmd(f"{rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} rg")
        self._cmd(f"BT /{font} {size:.1f} Tf {x:.2f} {y:.2f} Td ({pdf_escape(txt)}) Tj ET")

    def new_page(self, is_cover: bool = False) -> None:
        if self.current:
            self.pages.append(self.current)
        self.current = []
        # Subtle white background
        self.rect(0, 0, PAGE_W, PAGE_H, fill_rgb=(1, 1, 1))
        if is_cover:
            # Deep Obsidian-Teal top header band
            self.rect(0, PAGE_H - 135, PAGE_W, 135, fill_rgb=(0.035, 0.14, 0.18))
            self.rect(0, PAGE_H - 139, PAGE_W, 4, fill_rgb=(0.08, 0.72, 0.65))
            self.text(MARGIN_X, PAGE_H - 42, "PULSEPATH  |  OPEN-ACCESS NURSING HANDBOOK", size=9, bold=True, rgb=(0.45, 0.92, 0.85))
            for i, line in enumerate(textwrap.wrap(self.title, width=42)[:2]):
                self.text(MARGIN_X, PAGE_H - 72 - i * 24, line, size=19, bold=True, rgb=(1, 1, 1))
            self.text(MARGIN_X, PAGE_H - 122, self.subtitle, size=10, bold=False, rgb=(0.78, 0.90, 0.90))
            self.y = PAGE_H - 165
        else:
            self.rect(0, PAGE_H - 42, PAGE_W, 42, fill_rgb=(0.045, 0.17, 0.21))
            self.rect(0, PAGE_H - 44, PAGE_W, 2, fill_rgb=(0.08, 0.72, 0.65))
            self.text(MARGIN_X, PAGE_H - 26, f"PulsePath Nursing Hub  |  {self.title}", size=9, bold=True, rgb=(0.88, 0.96, 0.95))
            self.y = PAGE_H - 72

    def ensure_space(self, needed: float) -> None:
        if self.y - needed < 56:
            self.new_page()

    def add_section_from_note(self, note: dict) -> None:
        self.ensure_space(130)
        # Subject badge bar
        self.rect(MARGIN_X, self.y - 6, PAGE_W - 2 * MARGIN_X, 24, fill_rgb=(0.91, 0.96, 0.95), stroke_rgb=(0.76, 0.86, 0.84))
        self.text(MARGIN_X + 10, self.y + 3, f"[{note.get('subject', 'Nursing').upper()}]  {note.get('title', '')}", size=10.5, bold=True, rgb=(0.04, 0.30, 0.31))
        self.y -= 24

        # Summary
        for line in textwrap.wrap(note.get("summary", ""), width=92):
            self.ensure_space(16)
            self.text(MARGIN_X, self.y, line, size=9.2, rgb=(0.28, 0.36, 0.39))
            self.y -= 13
        self.y -= 4

        # Key takeaways
        self.ensure_space(28)
        self.text(MARGIN_X, self.y, "KEY EXAM TAKEAWAYS", size=8.5, bold=True, rgb=(0.04, 0.42, 0.40))
        self.y -= 13
        for pt in note.get("key_points", []):
            lines = textwrap.wrap(f"- {pt}", width=90)
            for idx, line in enumerate(lines):
                self.ensure_space(14)
                self.text(MARGIN_X + (0 if idx == 0 else 8), self.y, line, size=9, rgb=(0.10, 0.16, 0.19))
                self.y -= 12.5
            self.y -= 2

        # Reference table
        table = note.get("table")
        if table:
            headers = table.get("headers", [])
            rows = table.get("rows", [])
            cols = max(1, len(headers))
            usable_w = PAGE_W - 2 * MARGIN_X
            col_w = usable_w / cols
            self.ensure_space(48)
            self.y -= 4
            self.text(MARGIN_X, self.y, table.get("caption", "Quick Reference"), size=8.5, bold=True, rgb=(0.04, 0.42, 0.40))
            self.y -= 14

            # Header row
            self.rect(MARGIN_X, self.y - 4, usable_w, 18, fill_rgb=(0.05, 0.25, 0.28))
            for i, h in enumerate(headers):
                self.text(MARGIN_X + i * col_w + 5, self.y + 2, str(h)[:28], size=7.8, bold=True, rgb=(1, 1, 1))
            self.y -= 18

            for r_idx, row in enumerate(rows):
                wrapped_cols = [textwrap.wrap(str(c), width=max(16, int(col_w / 4.9))) or [""] for c in row]
                max_lines = max(len(w) for w in wrapped_cols)
                row_h = max_lines * 10.5 + 7
                self.ensure_space(row_h + 6)
                fill = (0.97, 0.99, 0.98) if r_idx % 2 == 0 else (1, 1, 1)
                self.rect(MARGIN_X, self.y - row_h + 10, usable_w, row_h, fill_rgb=fill, stroke_rgb=(0.86, 0.90, 0.89), lw=0.4)
                for i, wlines in enumerate(wrapped_cols):
                    for li, wl in enumerate(wlines):
                        self.text(MARGIN_X + i * col_w + 5, self.y - li * 10.5, wl, size=7.7, bold=(i == 0), rgb=(0.12, 0.18, 0.21))
                self.y -= row_h

        # Mnemonic box
        mn = note.get("mnemonic")
        if mn:
            mn_lines = textwrap.wrap(mn.get("text", ""), width=86)
            box_h = 22 + len(mn_lines) * 12
            self.ensure_space(box_h + 12)
            self.y -= 6
            self.rect(MARGIN_X, self.y - box_h + 10, PAGE_W - 2 * MARGIN_X, box_h, fill_rgb=(1.0, 0.96, 0.89), stroke_rgb=(0.86, 0.67, 0.36), lw=0.7)
            self.text(MARGIN_X + 10, self.y - 2, f"MEMORY HOOK: {mn.get('title', '')}", size=8, bold=True, rgb=(0.60, 0.35, 0.04))
            for li, ml in enumerate(mn_lines):
                self.text(MARGIN_X + 10, self.y - 15 - li * 11.5, ml, size=8.5, rgb=(0.24, 0.19, 0.12))
            self.y -= box_h + 4

        # Practice MCQs
        mcqs = note.get("mcqs", [])
        if mcqs:
            self.ensure_space(40)
            self.y -= 4
            self.text(MARGIN_X, self.y, "PRACTICE MCQ(S) WITH RATIONALE", size=8.2, bold=True, rgb=(0.04, 0.42, 0.40))
            self.y -= 13
            for q_idx, q in enumerate(mcqs, 1):
                q_lines = textwrap.wrap(f"Q{q_idx}. {q.get('question', '')}", width=90)
                ans_idx = int(q.get("answer_index", 0))
                ans_text = q["options"][ans_idx] if 0 <= ans_idx < len(q.get("options", [])) else ""
                rat_lines = textwrap.wrap(f"Answer: {chr(65 + ans_idx)}. {ans_text} | Rationale: {q.get('explanation', '')}", width=88)
                needed = (len(q_lines) + len(rat_lines)) * 12 + 16
                self.ensure_space(needed)
                for ql in q_lines:
                    self.text(MARGIN_X, self.y, ql, size=8.5, bold=True, rgb=(0.09, 0.15, 0.18))
                    self.y -= 11.5
                for rl in rat_lines:
                    self.text(MARGIN_X + 8, self.y, rl, size=8.0, rgb=(0.05, 0.40, 0.30))
                    self.y -= 11
                self.y -= 5

        self.y -= 14

    def save(self, out_path: Path) -> None:
        if self.current:
            self.pages.append(self.current)
            self.current = []

        total = len(self.pages)
        # Add clean footer to every page
        for idx, cmds in enumerate(self.pages, 1):
            cmds.append("0.50 w 0.85 0.89 0.88 RG")
            cmds.append(f"{MARGIN_X:.2f} 38.00 m {PAGE_W - MARGIN_X:.2f} 38.00 l S")
            cmds.append("0.40 0.47 0.50 rg")
            cmds.append(f"BT /F1 7.5 Tf {MARGIN_X:.2f} 25.00 Td (PulsePath Open-Access Nursing Study Edition | Educational exam prep only — verify clinical protocols.) Tj ET")
            cmds.append(f"BT /F2 7.8 Tf {PAGE_W - MARGIN_X - 58:.2f} 25.00 Td (Page {idx} of {total}) Tj ET")

        # Assemble PDF objects
        objs: list[bytes] = []

        def add_obj(body: bytes) -> int:
            objs.append(body)
            return len(objs)

        font_reg = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        font_bold = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

        pages_id = len(objs) + 1
        objs.append(b"")  # placeholder for /Pages
        page_ids = []

        for cmds in self.pages:
            stream = "\n".join(cmds).encode("latin-1", "replace")
            content_id = add_obj(f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream")
            pid = add_obj(
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {PAGE_W:.2f} {PAGE_H:.2f}] "
                f"/Resources << /Font << /F1 {font_reg} 0 R /F2 {font_bold} 0 R >> >> "
                f"/Contents {content_id} 0 R >>".encode("ascii")
            )
            page_ids.append(pid)

        kids = " ".join(f"{pid} 0 R" for pid in page_ids)
        objs[pages_id - 1] = f"<< /Type /Pages /Kids [ {kids} ] /Count {len(page_ids)} >>".encode("ascii")
        catalog_id = add_obj(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii"))

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0]
        for i, body in enumerate(objs, 1):
            offsets.append(len(out))
            out.extend(f"{i} 0 obj\n".encode("ascii"))
            out.extend(body)
            out.extend(b"\nendobj\n")

        xref_pos = len(out)
        out.extend(f"xref\n0 {len(objs) + 1}\n".encode("ascii"))
        out.extend(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode("ascii"))

        out.extend(
            f"trailer\n<< /Size {len(objs) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(bytes(out))


def load_all_notes() -> dict[str, dict]:
    published = json.loads((DATA_DIR / "notes.json").read_text(encoding="utf-8"))
    queued = json.loads((DATA_DIR / "daily_queue.json").read_text(encoding="utf-8"))
    return {n["id"]: n for n in (published + queued)}


def build_handbook(filename: str, title: str, subtitle: str, note_ids: list[str], lookup: dict[str, dict]) -> None:
    pdf = SimplePDF(title, subtitle)
    added = 0
    for nid in note_ids:
        note = lookup.get(nid)
        if note:
            pdf.add_section_from_note(note)
            added += 1
    out = LIB_DIR / filename
    pdf.save(out)
    print(f"Generated PDF: {out.name} ({added} chapters, {out.stat().st_size:,} bytes)")


def main():
    lookup = load_all_notes()
    build_handbook(
        "pulsepath-lab-abg-handbook.pdf",
        "Lab Values, ABG & Critical Alerts",
        "PulsePath Original Open Edition | Vol. 1 | NORCET / ESIC / RRB / GNM",
        [
            "normal-lab-values-critical-alerts",
            "fluid-electrolyte-imbalances",
            "abg-interpretation-rome-method",
            "day23-acid-base-dka-vs-hhs",
            "day13-blood-transfusion-reactions",
            "day24-pressure-injury-stages",
        ],
        lookup,
    )
    build_handbook(
        "pulsepath-pharma-antidotes-handbook.pdf",
        "High-Alert Drugs, Antidotes & IV Math",
        "PulsePath Original Open Edition | Vol. 2 | Pharmacology & Calculations",
        [
            "high-alert-pharmacology-antidotes",
            "day06-iv-drip-rate-calculations",
            "day10-insulin-types-peaks",
            "day19-tb-dots-first-line-drugs",
            "day25-mood-stabilizers-lithium",
            "day03-burns-rule-of-nines-parkland",
        ],
        lookup,
    )
    build_handbook(
        "pulsepath-community-immunization-handbook.pdf",
        "UIP Immunization, Cold Chain & BMW Rules",
        "PulsePath Original Open Edition | Vol. 3 | CHO / NHM / Community Health",
        [
            "immunization-schedule-cold-chain",
            "day04-bmw-color-coding-india",
            "day07-isolation-precautions-ppe",
            "day12-national-health-programs-india",
            "day22-epidemiology-incidence-prevalence",
            "day18-vitamin-deficiencies-nutrition",
        ],
        lookup,
    )
    build_handbook(
        "pulsepath-obg-emergency-handbook.pdf",
        "OBG, Pediatrics & Emergency Triage",
        "PulsePath Original Open Edition | Vol. 4 | Clinical Quick Revision",
        [
            "maternal-obstetric-emergencies",
            "day08-stages-of-labor-partograph",
            "day16-preeclampsia-eclampsia-care",
            "day29-antenatal-iron-folic-acid-tt",
            "day05-apgar-scoring-newborn",
            "day17-pediatric-milestones",
            "day28-pediatric-dehydration-ors",
            "day01-ecg-basics-lethal-rhythms",
            "day02-glasgow-coma-scale",
            "day11-shock-types-management",
            "day20-cpr-bls-adult-child-ratios",
            "day27-icp-cushings-triad",
        ],
        lookup,
    )
    build_handbook(
        "pulsepath-mental-health-handbook.pdf",
        "Mental Health & Psychiatric Nursing",
        "PulsePath Study Series | Vol. 5 | Therapeutic Comm & Psych Pharmacology",
        [
            "day09-therapeutic-communication-psych",
            "day25-mood-stabilizers-lithium",
            "day30-nursing-research-management-basics",
            "day16-preeclampsia-eclampsia-care",
        ],
        lookup,
    )
    build_handbook(
        "pulsepath-anatomy-physiology-handbook.pdf",
        "Anatomy & Physiology Quick Atlas",
        "PulsePath Study Series | Vol. 6 | Cranial Nerves, Heart & Body Systems",
        [
            "day14-cranial-nerves-assessment",
            "day26-blood-flow-heart-valves",
            "day15-chest-tube-water-seal",
            "day27-icp-cushings-triad",
        ],
        lookup,
    )
    build_handbook(
        "pulsepath-fundamentals-nutrition-handbook.pdf",
        "Fundamentals, Procedures & Nutrition",
        "PulsePath Study Series | Vol. 7 | Positions, Wounds, Transfusion & Vitamins",
        [
            "day21-positions-in-nursing-procedures",
            "day24-pressure-injury-stages",
            "day13-blood-transfusion-reactions",
            "day18-vitamin-deficiencies-nutrition",
            "day06-iv-drip-rate-calculations",
            "day20-cpr-bls-adult-child-ratios",
        ],
        lookup,
    )
    build_handbook(
        "pulsepath-research-epidemiology-handbook.pdf",
        "Research, Ethics & Public Health",
        "PulsePath Study Series | Vol. 8 | CHO / B.Sc / M.Sc / NORCET Quick Guide",
        [
            "day30-nursing-research-management-basics",
            "day22-epidemiology-incidence-prevalence",
            "day12-national-health-programs-india",
            "day04-bmw-color-coding-india",
            "day07-isolation-precautions-ppe",
        ],
        lookup,
    )


if __name__ == "__main__":
    main()
