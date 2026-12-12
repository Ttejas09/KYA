"""Tiny tutorial-video maker: whiteboard scenes + real browser footage + voice-over + captions.

python vid.py part1.py   -> out/part1.mp4
A part file defines PART = [scene, ...]; scene = dict(say=..., kind="board"|"web", els|actions).
Elements and actions carry `at`: seconds, or a word of the narration ("word" or "word+0.4"),
so each drawing appears when the voice says it.
"""

import asyncio
import html
import importlib.util
import re
import subprocess
import sys
import time
from pathlib import Path

import edge_tts
import imageio_ffmpeg
from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
OUT = HERE / "out"
FF = imageio_ffmpeg.get_ffmpeg_exe()
VOICE = "en-IN-NeerjaNeural"
W, H = 1280, 720

# ---------- element helpers (whiteboard) ----------
_n = [0]


def _el(at, inner, x, y, w=None, h=None, cls=""):
    _n[0] += 1
    size = (f"width:{w}px;" if w else "") + (f"height:{h}px;" if h else "")
    return {"at": at, "html": f'<div class="el {cls}" style="left:{x}px;top:{y}px;{size}">{inner}</div>'}


def title(at, text, sub=""):
    s = f'<div class="sub">{html.escape(sub)}</div>' if sub else ""
    return _el(at, f'<div class="ttl">{html.escape(text)}</div>{s}', 70, 40, 1140, cls="write")


def note(at, x, y, text, size=34, color="#1d3a8a", w=None, hand=True):
    font = "Caveat" if hand else "Inter"
    t = html.escape(text).replace("\n", "<br>")
    inner = f'<div style="font-family:{font};font-size:{size}px;color:{color};line-height:1.15">{t}</div>'
    return _el(at, inner, x, y, w, cls="write")


def box(at, x, y, w, h, text, color="#1d3a8a", fill="none", size=32):
    t = html.escape(text).replace("\n", "<br>")
    svg = (f'<svg width="{w}" height="{h}"><rect x="3" y="3" width="{w-6}" height="{h-6}" rx="14" '
           f'pathLength="1" fill="{fill}" stroke="{color}" stroke-width="4"/></svg>')
    lab = f'<div class="lab" style="color:{color};font-size:{size}px">{t}</div>'
    return _el(at, svg + lab, x, y, w, h, cls="draw")


def arrow(at, x1, y1, x2, y2, color="#333"):
    import math
    a = math.atan2(y2 - y1, x2 - x1)
    hx1, hy1 = x2 - 18 * math.cos(a - 0.45), y2 - 18 * math.sin(a - 0.45)
    hx2, hy2 = x2 - 18 * math.cos(a + 0.45), y2 - 18 * math.sin(a + 0.45)
    d = f"M{x1},{y1} L{x2},{y2} M{hx1:.0f},{hy1:.0f} L{x2},{y2} L{hx2:.0f},{hy2:.0f}"
    svg = (f'<svg width="{W}" height="{H}" style="position:absolute;left:0;top:0">'
           f'<path d="{d}" pathLength="1" fill="none" stroke="{color}" stroke-width="4" '
           f'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return {"at": at, "html": f'<div class="el draw" style="left:0;top:0">{svg}</div>'}


def underline(at, x, y, w, color="#e0552b"):
    svg = (f'<svg width="{w+10}" height="20"><path d="M3,12 C{w*0.3:.0f},4 {w*0.7:.0f},18 {w},8" '
           f'pathLength="1" fill="none" stroke="{color}" stroke-width="5" stroke-linecap="round"/></svg>')
    return _el(at, svg, x, y, cls="draw")


def ring(at, x, y, w, h, color="#e0552b"):
    svg = (f'<svg width="{w}" height="{h}"><ellipse cx="{w/2}" cy="{h/2}" rx="{w/2-5}" ry="{h/2-5}" '
           f'pathLength="1" fill="none" stroke="{color}" stroke-width="5"/></svg>')
    return _el(at, svg, x, y, w, h, cls="draw")


def pill(at, x, y, text, bg="#1f6e5b"):
    return _el(at, f'<span class="pill" style="background:{bg}">{html.escape(text)}</span>', x, y, cls="pop")


def big(at, x, y, num, label, color="#1f6e5b"):
    inner = (f'<div style="font-family:Inter;font-weight:700;font-size:64px;color:{color}">{html.escape(num)}</div>'
             f'<div style="font-family:Caveat;font-size:30px;color:#333">{html.escape(label)}</div>')
    return _el(at, inner, x, y, cls="pop")


def term(at, x, y, w, lines):
    rows = "".join(f'<div class="tl" data-text="{html.escape(t)}"></div>' for t in lines)
    return _el(at, f'<div class="term">{rows}</div>', x, y, w, cls="pop term-el")


def cmd_js(cmd, secs=5):
    """A terminal card floated over live footage, showing the command to type."""
    c = html.escape(cmd).replace("'", "&#39;")
    return ("(() => { const d = document.createElement('div'); d.innerHTML = '<span style=\\'color:#7fd3b5\\'>&gt;</span> ' + '" + c + "';"
            " Object.assign(d.style, {position:'fixed', right:'30px', top:'60px', background:'#14212a', color:'#e8f3ef',"
            " font:'600 24px JetBrains Mono, Consolas, monospace', padding:'16px 22px', borderRadius:'12px', zIndex:99999,"
            " boxShadow:'0 10px 30px rgba(0,0,0,.35)'}); document.body.appendChild(d);"
            f" setTimeout(() => d.remove(), {secs*1000}); }})()")


def clear(at):
    return {"at": at, "clear": True}


# ---------- page template ----------
CSS = """
@import url('https://fonts.googleapis.com/css2?family=Caveat:wght@500;700&family=Inter:wght@400;600;700&family=JetBrains+Mono:wght@400;600&display=swap');
html,body{margin:0;width:1280px;height:720px;overflow:hidden}
body{background:#FBFBF7;background-image:radial-gradient(#d9ddd3 1px,transparent 1px);background-size:28px 28px;font-family:Inter}
.el{position:absolute;opacity:0;transition:opacity .35s}
.el.on{opacity:1}
.el.gone{opacity:0!important;transition:opacity .4s}
.draw svg path,.draw svg rect,.draw svg ellipse{stroke-dasharray:1;stroke-dashoffset:1;transition:stroke-dashoffset .8s ease-out}
.draw.on svg path,.draw.on svg rect,.draw.on svg ellipse{stroke-dashoffset:0}
.draw .lab{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;text-align:center;font-family:Caveat;font-weight:700;line-height:1.05;padding:8px;opacity:0;transition:opacity .4s .45s}
.draw.on .lab{opacity:1}
.write{padding-right:16px;clip-path:inset(0 100% 0 0);transition:clip-path .9s ease-out,opacity .1s}
.write.on{clip-path:inset(0 0 0 0)}
.pop{transform:scale(.85);transition:opacity .3s,transform .3s}
.pop.on{transform:scale(1)}
.ttl{font-family:Caveat;font-weight:700;font-size:60px;color:#14213d}
.sub{font-family:Inter;font-size:22px;color:#5a6470;margin-top:2px}
.pill{font-family:'JetBrains Mono';font-weight:600;font-size:22px;color:#fff;padding:6px 16px;border-radius:999px}
.term{background:#14212a;border-radius:12px;padding:18px 22px;font-family:'JetBrains Mono';font-size:22px;color:#cfe8df;box-shadow:0 8px 24px rgba(0,0,0,.18)}
.tl{min-height:30px;white-space:pre}
#cap{position:fixed;left:0;right:0;bottom:0;padding:12px 60px 16px;background:rgba(20,33,42,.86);color:#fff;font:500 24px/1.3 Inter,Arial;text-align:center;z-index:99999;opacity:0;transition:opacity .2s}
#cap.on{opacity:1}
#tag{position:fixed;left:16px;top:12px;background:rgba(20,33,42,.86);color:#fff;font:600 16px Inter,Arial;padding:6px 12px;border-radius:8px;z-index:99999}
#cur{position:fixed;left:0;top:0;width:26px;height:26px;z-index:100000;pointer-events:none;transition:none}
.mark{position:fixed;border:4px solid #e0552b;border-radius:14px;z-index:99998;pointer-events:none;box-shadow:0 0 0 4px rgba(224,85,43,.18)}
.marklab{position:fixed;background:#e0552b;color:#fff;font:700 22px Caveat,Inter;padding:2px 12px;border-radius:8px;z-index:99998}
"""

OVERLAY_JS = """
(() => {
 const put = () => {
  if (document.getElementById('cap')) return;
  const st = document.createElement('style'); st.textContent = `%CSS%`; document.head.appendChild(st);
  const cap = document.createElement('div'); cap.id='cap'; document.body.appendChild(cap);
  const tag = document.createElement('div'); tag.id='tag'; tag.textContent = %TAG%; document.body.appendChild(tag);
  const cur = document.createElement('div'); cur.id='cur';
  cur.innerHTML = '<svg width="26" height="26" viewBox="0 0 26 26"><path d="M3 2 L3 21 L8 16 L12 24 L15 23 L11 15 L18 15 Z" fill="#111" stroke="#fff" stroke-width="1.5"/></svg>';
  document.body.appendChild(cur);
  const xy = window.__xy || [640, 360]; cur.style.transform = `translate(${xy[0]}px,${xy[1]}px)`;
  document.addEventListener('mousemove', e => { window.__xy=[e.clientX,e.clientY]; cur.style.transform = `translate(${e.clientX}px,${e.clientY}px)`; }, true);
 };
 if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', put); else put();
})();
"""

TYPE_JS = """el => { el.querySelectorAll('.tl').forEach((l, i) => { const t = l.dataset.text; let k = 0;
 setTimeout(() => { const iv = setInterval(() => { l.textContent = t.slice(0, ++k); if (k >= t.length) clearInterval(iv); }, 28); }, i * 900); }); }"""


# ---------- narration ----------
async def _tts(text, mp3):
    com = edge_tts.Communicate(text, VOICE, rate="-4%", boundary="WordBoundary")
    words = []
    with open(mp3, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append((ch["offset"] / 1e7, ch["text"]))
    return words


def duration(path):
    err = subprocess.run([FF, "-i", str(path)], capture_output=True, text=True).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def norm(w):
    return re.sub(r"[^a-z0-9₹%]", "", w.lower())


class Clock:
    def __init__(self, words):
        self.words, self.i = words, 0

    def at(self, spec):
        if isinstance(spec, (int, float)):
            return float(spec)
        word, _, extra = spec.partition("+")
        target = norm(word)
        for j in range(self.i, len(self.words)):
            if norm(self.words[j][1]).startswith(target):
                self.i = j
                return self.words[j][0] + (float(extra) if extra else 0.0)
        for j in range(len(self.words)):  # fall back: from the start
            if norm(self.words[j][1]).startswith(target):
                return self.words[j][0] + (float(extra) if extra else 0.0)
        raise ValueError(f"word not in narration: {spec}")


def captions(text, words):
    """(start, sentence) pairs: each sentence starts with its first word's boundary."""
    out, wi = [], 0
    for sent in re.split(r"(?<=[.!?])\s+", text.strip()):
        toks = [norm(t) for t in sent.split() if norm(t)]
        if not toks:
            continue
        start = None
        for j in range(wi, len(words)):
            if norm(words[j][1]) and toks[0].startswith(norm(words[j][1])[:4]):
                start, wi = words[j][0], j + 1
                break
        out.append((start if start is not None else (out[-1][0] + 2 if out else 0), sent))
    return out


# ---------- one scene ----------
def record_scene(pw, browser, scene, idx, tag, work, words):
    say = scene["say"]
    mp3 = work / f"s{idx}.mp3"
    dur = duration(mp3) + 0.6
    clock = Clock(words)
    events = [(t, "cap", s) for t, s in captions(say, words)]
    ctx = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(work),
                              record_video_size={"width": W, "height": H})
    overlay = OVERLAY_JS.replace("%CSS%", CSS.split("#cap")[0].split("@import")[0] + "#cap" + CSS.split("#cap", 1)[1]).replace("%TAG%", repr(tag))
    ctx.add_init_script(overlay)
    page = ctx.new_page()
    t_page = time.perf_counter()
    if scene["kind"] == "board":
        body = "".join(e["html"] for e in scene["els"] if "html" in e)
        page.set_content(f"<html><head><style>{CSS}</style></head><body>{body}</body></html>")
        page.evaluate(overlay)
        page.evaluate("() => { const c = document.getElementById('cur'); if (c) c.remove(); }")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(400)
        k = 0
        for e in scene["els"]:
            t = clock.at(e["at"])
            if e.get("clear"):
                events.append((t, "clear", None))
            else:
                events.append((t, "show", k))
                k += 1
    else:
        page.goto(scene["url"])
        page.wait_for_load_state("networkidle")
        for a in scene["actions"]:
            events.append((clock.at(a[0]), a[1], a[2:]))
    events.sort(key=lambda e: e[0])
    t_start = time.perf_counter()
    for t, kind, arg in events:
        wait = t - (time.perf_counter() - t_start)
        if wait > 0:
            time.sleep(wait)
        do(page, kind, arg)
    left = dur - (time.perf_counter() - t_start)
    if left > 0:
        time.sleep(left)
    video = page.video
    ctx.close()
    webm = Path(video.path())
    out = work / f"s{idx}.mp4"
    off = max(0.0, t_start - t_page)
    subprocess.run([FF, "-y", "-loglevel", "error", "-ss", f"{off:.3f}", "-i", str(webm), "-i", str(mp3),
                    "-t", f"{dur:.3f}", "-map", "0:v", "-map", "1:a", "-af", "apad", "-r", "30",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-ar", "44100", "-ac", "2", str(out)], check=True)
    webm.unlink(missing_ok=True)
    return out, dur


def do(page, kind, arg):
    if kind == "cap":
        page.evaluate("s => { const c = document.getElementById('cap'); if (c) { c.textContent = s; c.classList.add('on'); } }", arg)
    elif kind == "show":
        el = page.locator("body > .el").nth(arg)
        el.evaluate("e => e.classList.add('on')")
        if "term-el" in (el.get_attribute("class") or ""):
            el.evaluate(TYPE_JS)
    elif kind == "clear":
        page.evaluate("() => document.querySelectorAll('body > .el.on').forEach(e => e.classList.add('gone'))")
    elif kind == "goto":
        page.goto(arg[0])
        page.wait_for_load_state("networkidle")
    elif kind in ("click", "move", "hover"):
        box = page.locator(arg[0]).first.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        page.mouse.move(x, y, steps=25)
        if kind == "click":
            page.wait_for_timeout(150)
            page.mouse.click(x, y)
    elif kind == "fill":
        loc = page.locator(arg[0]).first
        box = loc.bounding_box()
        page.mouse.move(box["x"] + 20, box["y"] + box["height"] / 2, steps=20)
        loc.click()
        page.keyboard.type(arg[1], delay=90)
    elif kind == "mark":  # an orange frame drawn over the live page, with a label
        sel, label = arg[0], (arg[1] if len(arg) > 1 else "")
        page.evaluate("""([sel, label]) => { document.querySelectorAll('.mark,.marklab').forEach(e => e.remove());
          const el = document.querySelector(sel); el.scrollIntoView({block: el.offsetHeight > 420 ? 'start' : 'center'}); const r = el.getBoundingClientRect();
          const m = document.createElement('div'); m.className = 'mark';
          Object.assign(m.style, {left: (r.left-6)+'px', top: (r.top-6)+'px', width: (r.width+4)+'px', height: (r.height+4)+'px'});
          document.body.appendChild(m);
          if (label) { const l = document.createElement('div'); l.className = 'marklab'; l.textContent = label;
            Object.assign(l.style, {left: (r.left)+'px', top: Math.max(4, r.top-40)+'px'}); document.body.appendChild(l); } }""", [sel, label])
    elif kind == "unmark":
        page.evaluate("() => document.querySelectorAll('.mark,.marklab').forEach(e => e.remove())")
    elif kind == "scroll":
        page.mouse.wheel(0, arg[0])
    elif kind == "js":
        page.evaluate(arg[0])


def build(part_file):
    spec = importlib.util.spec_from_file_location("part", part_file)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["vid"] = sys.modules[__name__]
    spec.loader.exec_module(mod)
    name = Path(part_file).stem
    work = OUT / name
    work.mkdir(parents=True, exist_ok=True)
    clips, total = [], 0.0
    voices = [asyncio.run(_tts(s["say"], work / f"s{i}.mp3")) for i, s in enumerate(mod.PART)]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for i, scene in enumerate(mod.PART):
            clip, d = record_scene(pw, browser, scene, i, mod.TAG, work, voices[i])
            clips.append(clip)
            total += d
            print(f"  scene {i}: {d:.1f}s", flush=True)
        browser.close()
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{c.as_posix()}'\n" for c in clips))
    final = OUT / f"{name}.mp4"
    subprocess.run([FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(final)], check=True)
    print(f"{final}  {total:.1f}s")


if __name__ == "__main__":
    for f in sys.argv[1:]:
        build(f)
