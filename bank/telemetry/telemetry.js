/* KYA browser telemetry recorder (PLAN step 1.5, B9, B10).
 * Privacy invariants:
 * - Keystrokes record timing ONLY (dwell_ms, flight_ms, backspace) - NEVER the key.
 * - input_change.value is recorded ONLY on data-traceable="1" fields (server also enforces).
 * - mouse_move batches are capped at 200 points.
 * - Server logs page_view; telemetry attaches device/client to the first event per page (B10).
 */
(function () {
  "use strict";

  const FLUSH_INTERVAL_MS = 1500;
  const MAX_MOUSE_POINTS = 200;
  const MOUSE_SAMPLE_MS = 16;

  let clockOffsetMs = 0;
  let queue = [];
  let mousePoints = [];
  let mouseBatchStartMs = 0;
  let lastMouseSampleMs = 0;
  let sentContextOnPage = false;

  let lastKeyupMs = null;
  const keydownTimes = new Map();
  const lastInputSource = new WeakMap();
  const lastKnownValues = new WeakMap();
  let lastScrollX = window.scrollX || 0;
  let lastScrollY = window.scrollY || 0;
  let scrollTimer = null;

  function serverNow() {
    return Math.round(Date.now() + clockOffsetMs);
  }

  function simpleHash(str) {
    let h = 2166136261;
    for (let i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return (h >>> 0).toString(16).padStart(8, "0");
  }

  function currentPage() {
    const p = window.location.pathname || "/";
    return p.startsWith("/") ? p.slice(0, 200) : "/";
  }

  function detectBrowser(ua) {
    if (ua.includes("Edg/")) return "Edge";
    if (ua.includes("Chrome/")) return "Chrome";
    if (ua.includes("Firefox/")) return "Firefox";
    if (ua.includes("Safari/")) return "Safari";
    return "Other";
  }

  function deviceInfo() {
    const sw = window.screen ? window.screen.width : 0;
    const sh = window.screen ? window.screen.height : 0;
    const plat = navigator.platform || "unknown";
    return {
      os: plat.slice(0, 100),
      screen_width: sw,
      screen_height: sh,
      input_method: "ontouchstart" in window ? "touch" : "mouse",
      device_hash: "dh_" + simpleHash(plat + "|" + sw + "x" + sh),
    };
  }

  function clientInfo() {
    const ua = (navigator.userAgent || "").slice(0, 512);
    let tz = "UTC";
    try {
      tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
    } catch (_) {}
    return {
      user_agent: ua,
      browser: detectBrowser(ua),
      language: (navigator.language || "en").slice(0, 35),
      timezone: tz.slice(0, 64),
      viewport_width: window.innerWidth || 0,
      viewport_height: window.innerHeight || 0,
      automation_flag: typeof navigator.webdriver === "boolean" ? navigator.webdriver : null,
    };
  }

  function enqueue(evt) {
    if (!sentContextOnPage) {
      sentContextOnPage = true;
      evt.device = deviceInfo();
      evt.client = clientInfo();
    }
    queue.push(evt);
  }

  function isAutofilled(el, ev) {
    if (ev && ev.inputType === "insertReplacementText") return true;
    try {
      return el.matches(":autofill") || el.matches(":-webkit-autofill");
    } catch (_) {
      return false;
    }
  }

  function emitInputChange(el, source) {
    if (!el.id) return;
    const isPassword = el instanceof HTMLInputElement && el.type === "password";
    const traceable = !isPassword && el.dataset.traceable === "1";
    const val = String(el.value || "");
    lastKnownValues.set(el, val);
    enqueue({
      event_type: "input_change",
      timestamp_ms: serverNow(),
      page: currentPage(),
      element_id: el.id.slice(0, 200),
      input_change: {
        source: source,
        length: val.length,
        value: traceable ? val.slice(0, 200) : null,
      },
    });
  }

  function checkProgrammaticChanges() {
    const fields = document.querySelectorAll("input[id], select[id], textarea[id]");
    for (const el of fields) {
      if (el instanceof HTMLInputElement && el.type === "hidden") continue;
      const cur = String(el.value || "");
      const prev = lastKnownValues.get(el);
      if (prev !== undefined && cur !== prev) {
        emitInputChange(el, isAutofilled(el, null) ? "autofill" : "programmatic");
      }
    }
  }

  function flushMouseBatch() {
    if (mousePoints.length === 0) return;
    enqueue({
      event_type: "mouse_move",
      timestamp_ms: mouseBatchStartMs,
      page: currentPage(),
      mouse_move: { points: mousePoints.slice(0, MAX_MOUSE_POINTS) },
    });
    mousePoints = [];
    mouseBatchStartMs = 0;
  }

  function flush(useBeacon) {
    flushMouseBatch();
    if (queue.length === 0) return;
    const batch = queue.splice(0, 500);
    const body = JSON.stringify({ events: batch });
    if (useBeacon && navigator.sendBeacon) {
      const blob = new Blob([body], { type: "application/json" });
      navigator.sendBeacon("/events", blob);
      return;
    }
    fetch("/events", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body,
      keepalive: true,
    }).catch(function () {});
  }

  async function initPage() {
    const fields = document.querySelectorAll("input[id], select[id], textarea[id]");
    for (const el of fields) {
      lastKnownValues.set(el, String(el.value || ""));
    }
    try {
      const res = await fetch("/api/time", { cache: "no-store" });
      if (res.ok) {
        const data = await res.json();
        if (typeof data.server_time_ms === "number") {
          clockOffsetMs = data.server_time_ms - Date.now();
        }
      }
    } catch (_) {}
  }

  document.addEventListener("click", function (ev) {
    const target = ev.target instanceof Element ? ev.target.closest("[id]") : null;
    const rect = target ? target.getBoundingClientRect() : null;
    const btnMap = { 0: "left", 1: "middle", 2: "right" };
    const sx = window.scrollX || 0;
    const sy = window.scrollY || 0;
    const evt = {
      event_type: "click",
      timestamp_ms: serverNow(),
      page: currentPage(),
      click: {
        x: Math.round(ev.pageX ?? ev.clientX + sx),
        y: Math.round(ev.pageY ?? ev.clientY + sy),
        button: btnMap[ev.button] || "left",
      },
    };
    if (target && target.id) {
      evt.element_id = target.id.slice(0, 200);
    }
    if (rect) {
      evt.click.target = {
        x: Math.round(rect.left + sx),
        y: Math.round(rect.top + sy),
        width: Math.max(0, Math.round(rect.width)),
        height: Math.max(0, Math.round(rect.height)),
      };
    }
    enqueue(evt);
  }, true);

  document.addEventListener("keydown", function (ev) {
    const el = ev.target;
    if (!(el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement)) return;
    if (!keydownTimes.has(el)) {
      keydownTimes.set(el, serverNow());
    }
    lastInputSource.set(el, "typed");
  }, true);

  document.addEventListener("keyup", function (ev) {
    const el = ev.target;
    if (!(el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement)) return;
    const now = serverNow();
    const downMs = keydownTimes.get(el) ?? now;
    keydownTimes.delete(el);
    const dwell = Math.max(0, now - downMs);
    const flight = lastKeyupMs === null ? null : Math.max(0, downMs - lastKeyupMs);
    lastKeyupMs = now;

    const evt = {
      event_type: "keystroke",
      timestamp_ms: now,
      page: currentPage(),
      keystroke: {
        dwell_ms: dwell,
        flight_ms: flight,
        backspace: ev.key === "Backspace" || ev.key === "Delete",
      },
    };
    if (el.id) evt.element_id = el.id.slice(0, 200);
    enqueue(evt);
  }, true);

  document.addEventListener("paste", function (ev) {
    const el = ev.target;
    if (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) {
      lastInputSource.set(el, "pasted");
    }
  }, true);

  document.addEventListener("input", function (ev) {
    const el = ev.target;
    if (!(el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement)) return;
    let source = lastInputSource.get(el) || "programmatic";
    if (isAutofilled(el, ev)) source = "autofill";
    lastInputSource.delete(el);
    emitInputChange(el, source);
  }, true);

  document.addEventListener("change", function (ev) {
    const el = ev.target;
    if (el instanceof HTMLSelectElement) {
      emitInputChange(el, "typed");
    }
  }, true);

  document.addEventListener("blur", function (ev) {
    const el = ev.target;
    if (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) {
      const cur = String(el.value || "");
      const prev = lastKnownValues.get(el);
      if (prev !== undefined && cur !== prev) {
        emitInputChange(el, isAutofilled(el, null) ? "autofill" : "programmatic");
      }
    }
  }, true);

  document.addEventListener("mousemove", function (ev) {
    const now = serverNow();
    if (now - lastMouseSampleMs < MOUSE_SAMPLE_MS) return;
    lastMouseSampleMs = now;
    if (mousePoints.length === 0) {
      mouseBatchStartMs = now;
    }
    mousePoints.push({
      dt_ms: Math.max(0, now - mouseBatchStartMs),
      x: Math.round(ev.pageX ?? ev.clientX),
      y: Math.round(ev.pageY ?? ev.clientY),
    });
    if (mousePoints.length >= MAX_MOUSE_POINTS) {
      flushMouseBatch();
    }
  }, { passive: true });

  window.addEventListener("scroll", function () {
    if (scrollTimer !== null) return;
    scrollTimer = window.setTimeout(function () {
      scrollTimer = null;
      const sx = window.scrollX || 0;
      const sy = window.scrollY || 0;
      enqueue({
        event_type: "scroll",
        timestamp_ms: serverNow(),
        page: currentPage(),
        scroll: {
          dx: Math.round(sx - lastScrollX),
          dy: Math.round(sy - lastScrollY),
          viewport_top: Math.max(0, Math.round(sy)),
          viewport_height: Math.max(0, Math.round(window.innerHeight || 0)),
        },
      });
      lastScrollX = sx;
      lastScrollY = sy;
    }, 150);
  }, { passive: true });

  document.addEventListener("submit", function (ev) {
    checkProgrammaticChanges();
    const form = ev.target;
    const evt = {
      event_type: "form_submit",
      timestamp_ms: serverNow(),
      page: currentPage(),
    };
    if (form instanceof HTMLFormElement && form.id) {
      evt.element_id = form.id.slice(0, 200);
    }
    enqueue(evt);
    flush(true);
  }, true);

  window.setInterval(function () { flush(false); }, FLUSH_INTERVAL_MS);
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "hidden") flush(true);
  });
  window.addEventListener("pagehide", function () { flush(true); });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initPage);
  } else {
    initPage();
  }
})();
