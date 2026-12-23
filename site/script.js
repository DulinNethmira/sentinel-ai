// SENTINEL AI GitHub Pages — progressive enhancement interactions
(() => {
  document.documentElement.classList.add("js-enabled");
  // Exact copy grounded in src/sentinel_ai/coaching/rank_adaptive.py (MECH_WIDE_EXPOSE)
  const RANK_EXAMPLES = {
    iron_bronze: {
      badge: "Iron & Bronze",
      diff: "Beginner drill",
      observation:
        "You are stepping far past cover and exposing yourself to multiple angles at once. Clear one corner at a time while keeping your crosshair at head level.",
      fix: "Slice one common angle at a time from behind hard cover before committing further.",
      focus: "Basic head-level crosshair placement & stopping before firing",
      expectation: "Focus on clean stops, head height, and playing near hard cover.",
    },
    silver_gold: {
      badge: "Silver & Gold",
      diff: "Intermediate drill",
      observation:
        "Wide swinging past the first angle left you exposed to a second crossfire before your first duel resolved.",
      fix: "Isolate the first defender cleanly with a shorter jiggle or shoulder peek first.",
      focus: "Isolating 1v1 angles & trading teammates promptly",
      expectation: "Convert 50/50 duels into isolated 1v1s and stay within trade range.",
    },
    platinum_diamond: {
      badge: "Platinum & Diamond",
      diff: "Intermediate drill",
      observation:
        "Your initial crosshair height is reasonable, but the wide exposure gives defenders too much space to punish or double-swing your peek.",
      fix: "Tighten your angle isolation and step closer to cover so you only fight one line at a time.",
      focus: "Mid-round macro decisions & trade spacing",
      expectation: "Tighten exposure slices and align positioning with teammate utility.",
    },
    ascendant: {
      badge: "Ascendant",
      diff: "Advanced drill",
      observation:
        "Over-stepping the cover line surrendered angle isolation and gave the defending crossfire a low-risk trade window.",
      fix: "Re-anchor your peek geometry so you contest space sequentially or pair it with utility.",
      focus: "Conditional aggression & denying free space",
      expectation: "Reduce unforced throws in advantage and sharpen space-control timing.",
    },
    immortal: {
      badge: "Immortal",
      diff: "Advanced drill",
      observation:
        "Your angle isolation concept is sound, but stepping out at predictable rhythm gave the holder an easy pre-aim timing.",
      fix: "Vary engagement timing, force utility first, or snap-jiggle for info before committing.",
      focus: "Micro-timing variation & adapting to opponent habits",
      expectation: "Eliminate readable timing patterns and optimize adaptation mid-half.",
    },
    radiant: {
      badge: "Radiant",
      diff: "Advanced drill",
      observation:
        "Predictable wide clearance without a teammate flash or late lurk timing let the anchor convert an unfavorable crossfire.",
      fix: "Synchronize swing timing with teammate utility or delay contact to break defender rhythm.",
      focus: "Sub-second utility sync & repeatable execution",
      expectation: "Optimize micro-timing margins and execution repeatability.",
    },
  };

  const rankBtns = document.querySelectorAll(".rank-tab");
  const rankBadge = document.getElementById("rank-badge");
  const rankDiff = document.getElementById("rank-diff");
  const rankObs = document.getElementById("rank-observation");
  const rankFix = document.getElementById("rank-fix");
  const rankFocus = document.getElementById("rank-focus");
  const rankExp = document.getElementById("rank-expectation");

  rankBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.dataset.rank;
      const entry = RANK_EXAMPLES[key];
      if (!entry) return;
      rankBtns.forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
      if (rankBadge) rankBadge.textContent = entry.badge;
      if (rankDiff) rankDiff.textContent = entry.diff;
      if (rankObs) rankObs.textContent = entry.observation;
      if (rankFix) rankFix.textContent = entry.fix;
      if (rankFocus) rankFocus.textContent = entry.focus;
      if (rankExp) rankExp.textContent = entry.expectation;
    });
  });

  // Interactive workflow screenshot switcher
  const SHOTS = {
    recording: {
      src: "assets/app-recording.png",
      alt: "SENTINEL AI Recording Studio showing monitor selection, Performance Mode preset, and local capture controls",
      caption:
        "Recording Studio: Performance Mode (1080p, 30 FPS, hardware encoding) runs locally with zero real-time AI analysis.",
    },
    analysis: {
      src: "assets/app-analysis-panel.png",
      alt: "SENTINEL AI 8-stage Gemini post-match analysis progress tracker",
      caption:
        "Match Analysis: Real 8-stage post-match pipeline with progress mapping and safe cancellation.",
    },
    competitive: {
      src: "assets/app-competitive.png",
      alt: "SENTINEL AI Competitive Profile showing Riot RSO opt-in status, Disconnect and Purge button, and manual rank editor",
      caption:
        "Competitive Profile: Official RSO browser opt-in, data purge controls, and unverified manual rank fallback.",
    },
    dashboard: {
      src: "assets/app-dashboard.png",
      alt: "SENTINEL AI v1.0.0 Dashboard displaying clean honest empty states before matches are analyzed",
      caption:
        "Dashboard: Honest empty states with zero fabricated metrics and clear app-metric labelling.",
    },
    splash: {
      src: "assets/app-splash.png",
      alt: "SENTINEL AI frameless Obsidian Glass startup splash screen",
      caption:
        "Startup Experience: Real 5-phase local initialization (settings, SQLite quick check, core services, workspace).",
    },
  };

  const wfBtns = document.querySelectorAll(".wf-btn");
  const wfImg = document.getElementById("wf-img");
  const wfCaption = document.getElementById("wf-caption");

  wfBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const entry = SHOTS[btn.dataset.shot];
      if (!entry || !wfImg) return;
      wfBtns.forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
      wfImg.src = entry.src;
      wfImg.alt = entry.alt;
      if (wfCaption) wfCaption.textContent = entry.caption;
    });
  });

  // Mobile nav toggle
  const toggle = document.querySelector(".nav-toggle");
  const nav = document.querySelector(".nav-links");
  if (toggle && nav) {
    toggle.addEventListener("click", () => {
      const open = nav.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", String(open));
    });
  }

  // Subtle scroll reveals and shutter zoom settle
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const targets = document.querySelectorAll(".shutter-img, [data-reveal]");
  if (reduced || !("IntersectionObserver" in window)) {
    targets.forEach((el) => el.classList.add("is-visible"));
    return;
  }
  const io = new IntersectionObserver(
    (entries) => {
      entries.forEach((e) => {
        if (e.isIntersecting) {
          e.target.classList.add("is-visible");
          io.unobserve(e.target);
        }
      });
    },
    { threshold: 0.12 }
  );
  targets.forEach((el) => io.observe(el));
})();
