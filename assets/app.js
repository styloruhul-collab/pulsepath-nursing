/* PulsePath — 3D AI Spatial UI, Built-in PDF Viewer, Smart Lookup & Quiz Engine */
(function () {
  "use strict";

  const reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Theme toggle (Dark AI Spatial default / Light Paper reading mode)
  const THEME_KEY = "pulsepath_theme_v1";
  const applyTheme = (t) => {
    document.documentElement.setAttribute("data-theme", t);
    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
      btn.setAttribute("aria-label", t === "light" ? "Switch to Dark AI Mode" : "Switch to Light Paper Mode");
      btn.innerHTML = t === "light" ? '🌙 <span class="theme-label">Dark</span>' : '☀️ <span class="theme-label">Light</span>';
    });
  };
  const savedTheme = localStorage.getItem(THEME_KEY) || "dark";
  applyTheme(savedTheme);
  document.addEventListener("click", (e) => {
    if (!e.target.closest("[data-theme-toggle]")) return;
    const next = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
    localStorage.setItem(THEME_KEY, next);
    applyTheme(next);
  });

  // Mobile nav drawer
  const toggle = document.querySelector("[data-nav-toggle]");
  const nav = document.querySelector("[data-nav-links]");
  if (toggle && nav) {
    toggle.addEventListener("click", () => {
      const open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", String(open));
    });
  }

  // Ambient AI neural/pulse canvas background (lightweight 60fps)
  const canvas = document.getElementById("ai-canvas");
  if (canvas && !reducedMotion) {
    const ctx = canvas.getContext("2d");
    let w = 0, h = 0, pts = [];
    const resize = () => {
      w = canvas.width = window.innerWidth;
      h = canvas.height = window.innerHeight;
      const count = Math.min(46, Math.max(18, Math.floor((w * h) / 36000)));
      pts = Array.from({ length: count }, () => ({
        x: Math.random() * w,
        y: Math.random() * h,
        vx: (Math.random() - 0.5) * 0.35,
        vy: (Math.random() - 0.5) * 0.35,
        r: Math.random() * 1.8 + 0.9,
      }));
    };
    resize();
    window.addEventListener("resize", resize);
    const draw = () => {
      ctx.clearRect(0, 0, w, h);
      const isLight = document.documentElement.getAttribute("data-theme") === "light";
      const dotCol = isLight ? "rgba(11,125,118,0.5)" : "rgba(20,226,200,0.58)";
      for (let i = 0; i < pts.length; i++) {
        const p = pts[i];
        p.x += p.vx;
        p.y += p.vy;
        if (p.x < 0 || p.x > w) p.vx *= -1;
        if (p.y < 0 || p.y > h) p.vy *= -1;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = dotCol;
        ctx.fill();
        for (let j = i + 1; j < pts.length; j++) {
          const q = pts[j];
          const dx = p.x - q.x, dy = p.y - q.y;
          const dist = Math.hypot(dx, dy);
          if (dist < 145) {
            ctx.beginPath();
            ctx.moveTo(p.x, p.y);
            ctx.lineTo(q.x, q.y);
            const alpha = (1 - dist / 145) * (isLight ? 0.16 : 0.22);
            ctx.strokeStyle = isLight ? `rgba(11,125,118,${alpha})` : `rgba(80,215,210,${alpha})`;
            ctx.lineWidth = 0.9;
            ctx.stroke();
          }
        }
      }
      requestAnimationFrame(draw);
    };
    requestAnimationFrame(draw);
  }

  // 3D mouse-tilt interaction for Hero Hologram & Cards (desktop hover devices)
  if (!reducedMotion && window.matchMedia("(pointer: fine)").matches) {
    const deck = document.querySelector("[data-holo-deck]");
    const stage = document.querySelector("[data-holo-stage]");
    if (deck && stage) {
      stage.addEventListener("mousemove", (e) => {
        const r = stage.getBoundingClientRect();
        const x = (e.clientX - r.left) / r.width - 0.5;
        const y = (e.clientY - r.top) / r.height - 0.5;
        deck.style.transform = `rotateY(${x * 16}deg) rotateX(${-y * 12}deg)`;
      });
      stage.addEventListener("mouseleave", () => {
        deck.style.transform = "rotateY(0deg) rotateX(0deg)";
      });
    }

    document.querySelectorAll(".card").forEach((card) => {
      card.addEventListener("mousemove", (e) => {
        const r = card.getBoundingClientRect();
        const px = e.clientX - r.left;
        const py = e.clientY - r.top;
        const rx = ((py / r.height) - 0.5) * -5;
        const ry = ((px / r.width) - 0.5) * 6;
        card.style.setProperty("--mx", `${px}px`);
        card.style.setProperty("--my", `${py}px`);
        card.style.transform = `perspective(820px) rotateX(${rx}deg) rotateY(${ry}deg) translateY(-3px)`;
      });
      card.addEventListener("mouseleave", () => {
        card.style.transform = "";
      });
    });
  }

  // Saved bookmarks (localStorage)
  const STORAGE_KEY = "pulsepath_bookmarks_v1";
  const getBookmarks = () => {
    try { return new Set(JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]")); }
    catch { return new Set(); }
  };
  const setBookmarks = (set) => {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify([...set])); } catch {}
  };

  function syncBookmarkButtons() {
    const saved = getBookmarks();
    document.querySelectorAll("[data-bookmark]").forEach((btn) => {
      const id = btn.getAttribute("data-bookmark");
      const isSaved = saved.has(id);
      btn.classList.toggle("saved", isSaved);
      btn.textContent = isSaved ? "★ Saved" : "☆ Save";
      btn.setAttribute("aria-pressed", String(isSaved));
    });
    const countEl = document.querySelector("[data-saved-count]");
    if (countEl) countEl.textContent = String(saved.size);
  }

  document.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-bookmark]");
    if (!btn) return;
    const id = btn.getAttribute("data-bookmark");
    const saved = getBookmarks();
    if (saved.has(id)) saved.delete(id);
    else saved.add(id);
    setBookmarks(saved);
    syncBookmarkButtons();
    applyFilters();
  });

  // Directory Search + Category Pills + State Dropdown
  let activeFilter = "all";
  let activeState = "all";
  let searchQuery = "";
  const grid = document.querySelector("[data-filter-grid]");
  const emptyState = document.querySelector("[data-empty-state]");
  const resultCount = document.querySelector("[data-result-count]");

  function applyFilters() {
    if (!grid) return;
    const saved = getBookmarks();
    const items = grid.querySelectorAll("[data-item]");
    let visible = 0;

    items.forEach((el) => {
      const cat = (el.getAttribute("data-category") || "").toLowerCase();
      const st = (el.getAttribute("data-state") || "").toLowerCase();
      const text = (el.getAttribute("data-search") || el.textContent || "").toLowerCase();
      const id = el.getAttribute("data-id") || "";

      const matchCat = activeFilter === "all" || (activeFilter === "saved" ? saved.has(id) : cat.includes(activeFilter));
      const matchState = activeState === "all" || st === activeState || st.includes(activeState);
      const matchQuery = !searchQuery || text.includes(searchQuery);

      const show = matchCat && matchState && matchQuery;
      el.classList.toggle("hidden", !show);
      if (show) visible++;
    });

    if (emptyState) emptyState.classList.toggle("hidden", visible > 0);
    if (resultCount) resultCount.textContent = `${visible} shown`;
  }

  document.querySelectorAll("[data-filter-pill]").forEach((pill) => {
    pill.addEventListener("click", () => {
      document.querySelectorAll("[data-filter-pill]").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      activeFilter = (pill.getAttribute("data-filter-pill") || "all").toLowerCase();
      applyFilters();
    });
  });

  const searchInput = document.querySelector("[data-search-input]");
  if (searchInput) {
    searchInput.addEventListener("input", () => {
      searchQuery = searchInput.value.trim().toLowerCase();
      applyFilters();
    });
  }

  const stateSelect = document.querySelector("[data-state-select]");
  if (stateSelect) {
    stateSelect.addEventListener("change", () => {
      activeState = stateSelect.value.trim().toLowerCase();
      applyFilters();
    });
  }

  syncBookmarkButtons();
  applyFilters();

  // Built-in PDF Viewer Modal
  const pdfModal = document.getElementById("pdf-modal");
  const pdfFrame = document.getElementById("pdf-frame");
  const pdfTitle = document.getElementById("pdf-modal-title");
  const pdfOpenTab = document.getElementById("pdf-open-tab");
  const pdfDownload = document.getElementById("pdf-download");

  const closeModal = (el) => {
    if (!el) return;
    el.classList.add("hidden");
    if (el === pdfModal && pdfFrame) pdfFrame.src = "about:blank";
  };

  document.addEventListener("click", (e) => {
    const openBtn = e.target.closest("[data-open-pdf]");
    if (openBtn && pdfModal && pdfFrame) {
      const url = openBtn.getAttribute("data-open-pdf");
      const title = openBtn.getAttribute("data-pdf-title") || "PulsePath PDF Reader";
      pdfTitle.textContent = title;
      pdfFrame.src = url;
      if (pdfOpenTab) pdfOpenTab.href = url;
      if (pdfDownload) pdfDownload.href = url;
      pdfModal.classList.remove("hidden");
      return;
    }
    const closeBtn = e.target.closest("[data-close-modal]");
    if (closeBtn) closeModal(closeBtn.closest(".modal-backdrop"));
    if (e.target.classList && e.target.classList.contains("modal-backdrop")) closeModal(e.target);
  });

  // Smart Study Lookup Modal (Ctrl+K or AI orb button)
  const lookupModal = document.getElementById("lookup-modal");
  const lookupInput = document.getElementById("lookup-input");
  const lookupResults = document.getElementById("lookup-results");

  const escapeHtml = (str) =>
    String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  function renderLookup(q) {
    if (!lookupResults || !window.PULSEPATH_INDEX) return;
    const term = q.trim().toLowerCase();
    const list = !term
      ? window.PULSEPATH_INDEX.slice(0, 10)
      : window.PULSEPATH_INDEX.filter((it) =>
          `${it.title} ${it.kind} ${it.sub}`.toLowerCase().includes(term)
        ).slice(0, 14);
    if (!list.length) {
      lookupResults.innerHTML = `<div class="notice-box">No direct match for "${escapeHtml(q)}". Try NORCET, ABG, AIIMS, CHO, ESIC, PDF, or Lithium.</div>`;
      return;
    }
    lookupResults.innerHTML = list
      .map(
        (it) =>
          `<a class="lookup-item" href="${escapeHtml(it.url)}"><span><strong>${escapeHtml(it.title)}</strong><small>${escapeHtml(it.sub)}</small></span><span class="badge badge-teal">${escapeHtml(it.kind)}</span></a>`
      )
      .join("");
  }

  document.addEventListener("click", (e) => {
    if (!e.target.closest("[data-open-lookup]") || !lookupModal) return;
    lookupModal.classList.remove("hidden");
    renderLookup(lookupInput ? lookupInput.value : "");
    setTimeout(() => lookupInput && lookupInput.focus(), 60);
  });
  if (lookupInput) lookupInput.addEventListener("input", () => renderLookup(lookupInput.value));

  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k" && lookupModal) {
      e.preventDefault();
      lookupModal.classList.remove("hidden");
      renderLookup(lookupInput ? lookupInput.value : "");
      setTimeout(() => lookupInput && lookupInput.focus(), 40);
    }
    if (e.key === "Escape") {
      closeModal(pdfModal);
      closeModal(lookupModal);
    }
  });

  // Share / Copy URL & Print
  document.addEventListener("click", async (e) => {
    const shareBtn = e.target.closest("[data-copy-link]");
    if (shareBtn) {
      const url = shareBtn.getAttribute("data-copy-link") || window.location.href;
      const orig = shareBtn.textContent;
      try { await navigator.clipboard.writeText(url); shareBtn.textContent = "Copied!"; }
      catch { shareBtn.textContent = "Copy from bar"; }
      setTimeout(() => { shareBtn.textContent = orig; }, 1700);
      return;
    }
    if (e.target.closest("[data-print-page]")) window.print();
  });

  // Embedded mini-MCQs on note pages
  document.querySelectorAll("[data-inline-mcq]").forEach((card) => {
    const answerIdx = Number(card.getAttribute("data-answer"));
    const exp = card.querySelector(".quiz-explanation");
    const opts = card.querySelectorAll(".quiz-opt");
    opts.forEach((btn, idx) => {
      btn.addEventListener("click", () => {
        if (card.dataset.answered === "1") return;
        card.dataset.answered = "1";
        opts.forEach((o, i) => {
          o.disabled = true;
          if (i === answerIdx) o.classList.add("correct");
        });
        if (idx !== answerIdx) btn.classList.add("wrong");
        if (exp) exp.classList.remove("hidden");
      });
    });
  });

  // Full Interactive Quiz Engine (Published + 30-Day Full Bank toggle)
  const quizRoot = document.querySelector("[data-quiz-app]");
  if (quizRoot && window.PULSEPATH_QUIZ) {
    let activeBank = "all";
    let currentSubject = "all";
    let answered = 0, correct = 0;

    const listEl = quizRoot.querySelector("[data-quiz-list]");
    const scoreEl = quizRoot.querySelector("[data-quiz-score]");
    const progressEl = quizRoot.querySelector("[data-quiz-progress]");
    const resetBtn = quizRoot.querySelector("[data-quiz-reset]");

    function renderQuiz() {
      const bankPool = activeBank === "published"
        ? window.PULSEPATH_QUIZ.filter((q) => q.published)
        : window.PULSEPATH_QUIZ;
      const pool = currentSubject === "all"
        ? bankPool
        : bankPool.filter((q) => q.subject.toLowerCase() === currentSubject);

      answered = 0;
      correct = 0;
      updateHud(pool.length);
      listEl.innerHTML = "";

      if (!pool.length) {
        listEl.innerHTML = `<div class="empty-state">No questions in this filter yet. Try "All Subjects" or switch bank.</div>`;
        return;
      }

      pool.forEach((item, qNum) => {
        const card = document.createElement("div");
        card.className = "quiz-card";
        card.innerHTML = `<div class="card-top" style="margin-bottom:10px;">
          <span class="badge badge-teal">${escapeHtml(item.subject)}</span>
          <span class="badge badge-neutral">Q${qNum + 1} of ${pool.length}</span>
        </div>`;

        const qTitle = document.createElement("p");
        qTitle.className = "quiz-q";
        qTitle.textContent = item.question;
        card.appendChild(qTitle);

        const optWrap = document.createElement("div");
        optWrap.className = "quiz-options";
        const exp = document.createElement("div");
        exp.className = "quiz-explanation hidden";
        exp.innerHTML = `<strong>Rationale:</strong> ${escapeHtml(item.explanation)}`;

        item.options.forEach((optText, idx) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "quiz-opt";
          btn.textContent = `${String.fromCharCode(65 + idx)}. ${optText}`;
          btn.addEventListener("click", () => {
            if (card.dataset.answered === "1") return;
            card.dataset.answered = "1";
            answered++;
            optWrap.querySelectorAll(".quiz-opt").forEach((b, i) => {
              b.disabled = true;
              if (i === item.answer_index) b.classList.add("correct");
            });
            if (idx === item.answer_index) correct++;
            else btn.classList.add("wrong");
            exp.classList.remove("hidden");
            updateHud(pool.length);
          });
          optWrap.appendChild(btn);
        });

        card.appendChild(optWrap);
        card.appendChild(exp);
        listEl.appendChild(card);
      });
    }

    function updateHud(total) {
      if (scoreEl) scoreEl.textContent = `${correct} / ${answered}`;
      if (progressEl) progressEl.textContent = `${answered} of ${total} answered`;
    }

    quizRoot.querySelectorAll("[data-quiz-subject]").forEach((pill) => {
      pill.addEventListener("click", () => {
        quizRoot.querySelectorAll("[data-quiz-subject]").forEach((p) => p.classList.remove("active"));
        pill.classList.add("active");
        currentSubject = (pill.getAttribute("data-quiz-subject") || "all").toLowerCase();
        renderQuiz();
      });
    });

    quizRoot.querySelectorAll("[data-quiz-bank]").forEach((pill) => {
      pill.addEventListener("click", () => {
        quizRoot.querySelectorAll("[data-quiz-bank]").forEach((p) => p.classList.remove("active"));
        pill.classList.add("active");
        activeBank = pill.getAttribute("data-quiz-bank") || "all";
        renderQuiz();
      });
    });

    if (resetBtn) resetBtn.addEventListener("click", renderQuiz);
    renderQuiz();
  }

  // Healthcare Clinical Calculators (/tools/)
  if (document.querySelector("[data-tools-app]")) {
    const val = (id) => parseFloat(document.getElementById(id)?.value || "");
    const setOut = (id, html) => {
      const el = document.getElementById(id);
      if (el) el.innerHTML = html;
    };

    // 1. IV Drip Rate
    const calcIV = () => {
      const vol = val("iv-vol"), hrs = val("iv-hrs"), drop = val("iv-drop");
      if (!(vol > 0 && hrs > 0 && drop > 0)) { setOut("iv-out", "Enter positive volume, hours, and drop factor."); return; }
      const mlHr = vol / hrs;
      const gttMin = (vol * drop) / (hrs * 60);
      setOut("iv-out", `<strong>${Math.round(gttMin)} gtt/min</strong> · ${mlHr.toFixed(1)} mL/hr<small>Exact: ${gttMin.toFixed(2)} drops/min (${drop} gtt/mL set)</small>`);
    };
    ["iv-vol", "iv-hrs", "iv-drop"].forEach((id) => document.getElementById(id)?.addEventListener("input", calcIV));
    calcIV();

    // 2. Drug Dosage
    const calcDose = () => {
      const d = val("dose-desired"), h = val("dose-have"), v = val("dose-vol");
      if (!(d > 0 && h > 0 && v > 0)) { setOut("dose-out", "Enter positive values in matching units (e.g. all mg)."); return; }
      const res = (d / h) * v;
      setOut("dose-out", `<strong>${res.toFixed(2)} unit(s) / mL</strong><small>Formula: (Desired ${d} ÷ Have ${h}) × Volume ${v}. Double-check units match.</small>`);
    };
    ["dose-desired", "dose-have", "dose-vol"].forEach((id) => document.getElementById(id)?.addEventListener("input", calcDose));
    calcDose();

    // 3. BMI & Ideal Body Weight (Devine)
    const calcBMI = () => {
      const wt = val("bmi-wt"), htCm = val("bmi-ht");
      const sex = document.getElementById("bmi-sex")?.value || "male";
      if (!(wt > 0 && htCm > 50)) { setOut("bmi-out", "Enter valid weight (kg) and height (cm)."); return; }
      const hm = htCm / 100;
      const bmi = wt / (hm * hm);
      let cat = "Normal weight";
      if (bmi < 18.5) cat = "Underweight";
      else if (bmi < 25) cat = "Normal weight";
      else if (bmi < 30) cat = "Overweight";
      else cat = "Obesity";
      const inches = htCm / 2.54;
      const ibw = (sex === "male" ? 50 : 45.5) + 2.3 * Math.max(0, inches - 60);
      setOut("bmi-out", `<strong>BMI ${bmi.toFixed(1)}</strong> · ${cat}<small>Est. Ideal Body Weight (Devine): ${ibw.toFixed(1)} kg</small>`);
    };
    ["bmi-wt", "bmi-ht", "bmi-sex"].forEach((id) => document.getElementById(id)?.addEventListener("input", calcBMI));
    document.getElementById("bmi-sex")?.addEventListener("change", calcBMI);
    calcBMI();

    // 4. Pregnancy EDD & Gestational Age (Naegele's Rule)
    const calcEDD = () => {
      const raw = document.getElementById("edd-lmp")?.value;
      if (!raw) { setOut("edd-out", "Select the first day of the last menstrual period (LMP)."); return; }
      const lmp = new Date(raw + "T00:00:00");
      if (isNaN(lmp.getTime())) return;
      const edd = new Date(lmp.getTime() + 280 * 86400000);
      const today = new Date();
      today.setHours(0, 0, 0, 0);
      const diffDays = Math.floor((today - lmp) / 86400000);
      let gaText = "Future date selected";
      if (diffDays >= 0 && diffDays <= 320) {
        const w = Math.floor(diffDays / 7);
        const d = diffDays % 7;
        const tri = w < 13 ? "1st Trimester" : w < 27 ? "2nd Trimester" : "3rd Trimester";
        gaText = `Gestational Age: ${w}w ${d}d (${tri})`;
      } else if (diffDays > 320) {
        gaText = "Past typical 40-week term window";
      }
      const eddStr = edd.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
      setOut("edd-out", `<strong>EDD: ${eddStr}</strong><small>${gaText} · Naegele's Rule (LMP + 280 days)</small>`);
    };
    document.getElementById("edd-lmp")?.addEventListener("change", calcEDD);
    const lmpEl = document.getElementById("edd-lmp");
    if (lmpEl && !lmpEl.value) {
      const def = new Date(Date.now() - 84 * 86400000).toISOString().slice(0, 10);
      lmpEl.value = def;
    }
    calcEDD();

    // 5. Parkland Burn Fluid Formula
    const calcParkland = () => {
      const wt = val("burn-wt"), tbsa = val("burn-tbsa"), delay = Math.max(0, val("burn-delay") || 0);
      if (!(wt > 0 && tbsa > 0 && tbsa <= 100)) { setOut("burn-out", "Enter valid weight (kg) and %TBSA (1–100)."); return; }
      const total = 4 * wt * tbsa;
      const half = total / 2;
      const remHrs = Math.max(1, 8 - delay);
      const r1 = half / remHrs;
      const r2 = half / 16;
      setOut("burn-out", `<strong>${Math.round(total).toLocaleString()} mL LR / 24 hr</strong><small>1st 8 hr half: ${Math.round(half).toLocaleString()} mL (~${Math.round(r1)} mL/hr over next ${remHrs.toFixed(1)} hr) · Next 16 hr: ~${Math.round(r2)} mL/hr</small>`);
    };
    ["burn-wt", "burn-tbsa", "burn-delay"].forEach((id) => document.getElementById(id)?.addEventListener("input", calcParkland));
    calcParkland();

    // 6. Glasgow Coma Scale (GCS)
    const calcGCS = () => {
      const e = parseInt(document.getElementById("gcs-e")?.value || "4", 10);
      const v = parseInt(document.getElementById("gcs-v")?.value || "5", 10);
      const m = parseInt(document.getElementById("gcs-m")?.value || "6", 10);
      const total = e + v + m;
      const sev = total >= 13 ? "Mild (13–15)" : total >= 9 ? "Moderate (9–12)" : "Severe (3–8) — urgent airway review";
      setOut("gcs-out", `<strong>GCS ${total} / 15</strong> (E${e} V${v} M${m})<small>${sev}</small>`);
    };
    ["gcs-e", "gcs-v", "gcs-m"].forEach((id) => document.getElementById(id)?.addEventListener("change", calcGCS));
    calcGCS();

    // 7. ABG Interpreter (ROME Method)
    const calcABG = () => {
      const ph = val("abg-ph"), co2 = val("abg-co2"), hco3 = val("abg-hco3");
      if (!(ph > 6.5 && ph < 8.0 && co2 > 0 && hco3 > 0)) { setOut("abg-out", "Enter valid pH, PaCO₂ (mmHg), and HCO₃⁻ (mEq/L)."); return; }
      const pHLow = ph < 7.35, pHHigh = ph > 7.45, pHNorm = !pHLow && !pHHigh;
      const co2High = co2 > 45, co2Low = co2 < 35;
      const hco3Low = hco3 < 22, hco3High = hco3 > 26;
      let primary = "Normal / Mixed ABG";
      let comp = "Values within reference ranges.";
      if (pHLow && co2High) {
        primary = "Respiratory Acidosis";
        comp = hco3High ? "Partially compensated (HCO₃⁻ rising)" : "Uncompensated";
      } else if (pHHigh && co2Low) {
        primary = "Respiratory Alkalosis";
        comp = hco3Low ? "Partially compensated (HCO₃⁻ falling)" : "Uncompensated";
      } else if (pHLow && hco3Low) {
        primary = "Metabolic Acidosis";
        comp = co2Low ? "Partially compensated (PaCO₂ dropping)" : "Uncompensated";
      } else if (pHHigh && hco3High) {
        primary = "Metabolic Alkalosis";
        comp = co2High ? "Partially compensated (PaCO₂ rising)" : "Uncompensated";
      } else if (pHNorm && (co2High || co2Low) && (hco3High || hco3Low)) {
        if (ph < 7.40) {
          primary = co2High ? "Compensated Respiratory Acidosis" : "Compensated Metabolic Acidosis";
        } else {
          primary = co2Low ? "Compensated Respiratory Alkalosis" : "Compensated Metabolic Alkalosis";
        }
        comp = "Fully compensated (pH returned to 7.35–7.45)";
      }
      setOut("abg-out", `<strong>${primary}</strong><small>${comp} · Ref: pH 7.35–7.45, PaCO₂ 35–45, HCO₃⁻ 22–26</small>`);
    };
    ["abg-ph", "abg-co2", "abg-hco3"].forEach((id) => document.getElementById(id)?.addEventListener("input", calcABG));
    calcABG();

    // 8. APGAR Score Calculator
    const calcAPGAR = () => {
      const ids = ["apg-a", "apg-p", "apg-g", "apg-ac", "apg-r"];
      const sum = ids.reduce((acc, id) => acc + parseInt(document.getElementById(id)?.value || "2", 10), 0);
      const status = sum >= 7 ? "Reassuring (Normal transition)" : sum >= 4 ? "Moderate depression — stimulate/support" : "Severe depression — urgent resuscitation";
      setOut("apg-out", `<strong>APGAR ${sum} / 10</strong><small>${status}</small>`);
    };
    ["apg-a", "apg-p", "apg-g", "apg-ac", "apg-r"].forEach((id) => document.getElementById(id)?.addEventListener("change", calcAPGAR));
    calcAPGAR();
  }
})();
