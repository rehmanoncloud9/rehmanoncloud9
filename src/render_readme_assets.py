#!/usr/bin/env python3
"""Render editorial GitHub Profile README visual plates matching Portfolio v4 DESIGN-DNA.

Palette: Warm Paper (#f4efe6) / Deep Ink (#14110f) / Vermilion Signal (#ff4a1c)
Fonts: Anton (display caps), Archivo (body), Geist Mono (index labels)
Renderer: Self-contained local HTTP server + Headless Chrome -> crisp retina WebP/PNG in ../assets/

Live GitHub activity chart (assets/github-proof.svg) is owned by src/update_github_stats.py
and auto-updated weekly via .github/workflows/update-stats.yml.

Usage:
  python src/render_readme_assets.py
  python src/render_readme_assets.py --only hero

Environment overrides:
  CHROME_BIN        Path to Chrome/Chromium/Edge executable
  CHROME_NO_SANDBOX Set to 1 in restricted containers that require --no-sandbox
"""
from __future__ import annotations

import argparse
import concurrent.futures
import http.server
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
LOCAL_ASSETS = ROOT / "src" / "assets"
MAX_WIDE_PX = 1800  # GitHub README max width (~900px) at 2x retina


def find_chrome() -> str:
    env = os.environ.get("CHROME_BIN")
    if env and Path(env).exists():
        return env
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome", "msedge"):
        found = shutil.which(name)
        if found:
            return found
    for path in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ):
        if Path(path).exists():
            return path
    raise FileNotFoundError("Chrome/Chromium/Edge executable not found. Set CHROME_BIN env var.")


CHROME = find_chrome()
OUT.mkdir(parents=True, exist_ok=True)


def prepare_staging(stage: Path) -> None:
    """Copy vendored local fonts and pre-cropped UI assets into a temp staging dir."""
    shutil.copytree(LOCAL_ASSETS / "fonts", stage / "fonts")
    shutil.copytree(LOCAL_ASSETS / "img", stage / "img")


BASE_CSS = """
@font-face { font-family: 'Anton'; src: url('/fonts/anton.woff2') format('woff2'); font-weight: 400; font-display: block; }
@font-face { font-family: 'Archivo'; src: url('/fonts/archivo-400.woff2') format('woff2'); font-weight: 400; font-display: block; }
@font-face { font-family: 'Archivo'; src: url('/fonts/archivo-500.woff2') format('woff2'); font-weight: 500; font-display: block; }
@font-face { font-family: 'Archivo'; src: url('/fonts/archivo-700.woff2') format('woff2'); font-weight: 700; font-display: block; }
@font-face { font-family: 'Geist Mono'; src: url('/fonts/geist-mono.woff2') format('woff2'); font-weight: 400 700; font-display: block; }

:root {
  --paper: #f4efe6;
  --paper-2: #ebe4d6;
  --ink: #14110f;
  --ink-2: #5c554a;
  --ink-on-dark: #f4efe6;
  --muted-on-dark: #b6aea2;
  --accent: #ff4a1c;
  --accent-on-dark: #ff6a3d;
  --accent-on-light: #b82d09; /* 5.37:1 on #f4efe6, 4.86:1 on #ebe4d6 */
  --line-light: rgba(20, 17, 15, 0.16);
  --line-dark: rgba(244, 239, 230, 0.14);
}

* { box-sizing: border-box; margin: 0; padding: 0; }
html, body {
  overflow: hidden;
  -webkit-font-smoothing: antialiased;
  font-family: 'Archivo', system-ui, sans-serif;
}
.plate { position: relative; overflow: hidden; }
.plate-paper { background: var(--paper); color: var(--ink); border: 1px solid rgba(20, 17, 15, 0.16); }
.plate-ink { background: var(--ink); color: var(--ink-on-dark); border: 1px solid rgba(244, 239, 230, 0.14); }
.display { font-family: 'Anton', sans-serif; text-transform: uppercase; font-weight: 400; line-height: 0.88; letter-spacing: -0.01em; }
.mono { font-family: 'Geist Mono', monospace; text-transform: uppercase; letter-spacing: 0.11em; }
.plus { position: absolute; font-family: 'Geist Mono', monospace; font-size: 14px; line-height: 1; opacity: 0.35; }
"""


def page_html(w: int, h: int, body: str, extra_css: str = "") -> str:
    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"/>'
        f"<style>{BASE_CSS}html,body{{width:{w}px;height:{h}px;}}.plate{{width:{w}px;height:{h}px;}}{extra_css}</style>"
        f"</head><body>{body}</body></html>"
    )


def hero_html() -> str:
    css = """
    .topbar {
      position: absolute; top: 0; left: 0; right: 0; height: 48px;
      padding: 0 36px; display: flex; align-items: center; justify-content: space-between;
      border-bottom: 1px solid var(--line-light); z-index: 20;
    }
    .topbar-left, .topbar-right { display: flex; align-items: center; gap: 12px; font-size: 12px; color: var(--ink); font-weight: 500; }
    .dot-sq { width: 8px; height: 8px; background: var(--accent); display: inline-block; }

    .word-wrap {
      position: absolute; top: 48px; left: 0; right: 0; bottom: 52px;
      display: flex; align-items: center; justify-content: space-between;
      z-index: 5; padding: 0 32px 72px 32px;
    }
    .big-name {
      font-family: 'Anton', sans-serif; text-transform: uppercase; color: var(--ink);
      line-height: 0.85; letter-spacing: -0.02em; white-space: nowrap; font-size: 160px;
    }
    .bg-ghost {
      position: absolute; left: 50%; top: 52%; transform: translate(-50%, -56%);
      font-family: 'Anton', sans-serif; font-size: 268px; line-height: 0.85;
      color: rgba(20, 17, 15, 0.045); letter-spacing: 0.06em; white-space: nowrap; z-index: 2;
    }
    .portrait {
      position: absolute; left: 50%; bottom: 42px; transform: translateX(-50%);
      height: 492px; width: auto; z-index: 12; filter: contrast(1.03) saturate(1.04);
    }
    .side-meta { position: absolute; bottom: 76px; z-index: 18; width: 310px; }
    .side-left { left: 38px; text-align: left; }
    .side-right { right: 38px; text-align: right; }
    .side-k { font-size: 11px; color: var(--accent-on-light); font-weight: 700; margin-bottom: 6px; }
    .side-v { font-size: 17px; line-height: 1.3; font-weight: 700; color: var(--ink); }
    .vrule { position: absolute; top: 48px; bottom: 52px; width: 1px; background: rgba(20,17,15,0.08); z-index: 2; }
    .band {
      position: absolute; left: 0; right: 0; bottom: 0; height: 52px;
      background: var(--accent); color: var(--ink);
      display: flex; align-items: center; justify-content: space-between;
      padding: 0 36px; z-index: 30; border-top: 1px solid var(--ink);
    }
    .band-item { font-family: 'Geist Mono', monospace; font-size: 12.5px; font-weight: 700; letter-spacing: 0.07em; text-transform: uppercase; }
    .band-sep { width: 5px; height: 5px; background: var(--ink); opacity: 0.55; }
    """
    body = """
    <div class="plate plate-paper">
      <div class="vrule" style="left: 36px;"></div>
      <div class="vrule" style="right: 36px;"></div>
      <div class="topbar">
        <div class="topbar-left mono">
          <span>00 / PROFILE</span><span style="opacity:.35;">|</span>
          <span style="color: var(--ink-2);">ISLAMABAD, PAKISTAN · 33.68° N, 73.04° E</span>
        </div>
        <div class="topbar-right mono"><span class="dot-sq"></span><span>OPEN TO SWE INTERNSHIPS</span></div>
      </div>
      <span class="plus" style="top: 62px; left: 16px;">+</span>
      <span class="plus" style="top: 62px; right: 16px;">+</span>
      <div class="bg-ghost">ENGINEER</div>
      <div class="word-wrap"><div class="big-name">ABDUL</div><div class="big-name">REHMAN</div></div>
      <img class="portrait" src="/img/portrait.webp" alt="Abdul Rehman" />
      <div class="side-meta side-left">
        <div class="side-k mono">FOUNDER &amp; CEO</div>
        <div class="side-v">Stayza · verified student<br/>housing across Pakistan</div>
      </div>
      <div class="side-meta side-right">
        <div class="side-k mono">NUST SEECS CS '29</div>
        <div class="side-v">Full-stack &amp; systems,<br/>from schema to UI</div>
      </div>
      <div class="band">
        <span class="band-item">8 CITIES</span><span class="band-sep"></span>
        <span class="band-item">260 CAMPUSES</span><span class="band-sep"></span>
        <span class="band-item">0% COMMISSION</span><span class="band-sep"></span>
        <span class="band-item">3 VERIFICATION TIERS</span><span class="band-sep"></span>
        <span class="band-item">NUST SEECS CS '29</span>
      </div>
    </div>
    """
    return page_html(1200, 560, body, css)


def button_html(label: str, primary: bool = False) -> str:
    bg = "var(--accent)" if primary else "var(--ink)"
    fg = "var(--ink)" if primary else "var(--ink-on-dark)"
    bd = "var(--accent)" if primary else "rgba(244,239,230,0.22)"
    arrow_c = "var(--ink)" if primary else "var(--accent-on-dark)"
    css = f"""
    .btn-wrap {{
      width: 288px; height: 68px; background: {bg}; color: {fg}; border: 1.5px solid {bd};
      display: flex; align-items: center; justify-content: space-between; padding: 0 26px; border-radius: 2px;
    }}
    .lbl {{ font-family: 'Geist Mono', monospace; font-size: 16px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; }}
    .arr {{ font-family: 'Archivo', sans-serif; font-size: 20px; font-weight: 700; color: {arrow_c}; line-height: 1; }}
    """
    return page_html(288, 68, f'<div class="btn-wrap"><span class="lbl">{label}</span><span class="arr">&#8599;</span></div>', css)


def stayza_html() -> str:
    css = """
    .wrap { display: grid; grid-template-columns: 455px 1fr; height: 100%; }
    .left { padding: 34px 38px 28px 40px; display: flex; flex-direction: column; justify-content: space-between; border-right: 1px solid var(--line-dark); }
    .kicker { font-size: 12px; color: var(--accent-on-dark); font-weight: 700; margin-bottom: 10px; display: flex; align-items: center; gap: 10px; }
    .krule { display: inline-block; width: 22px; height: 2px; background: var(--accent); }
    .title { font-size: 98px; color: var(--ink-on-dark); line-height: 0.88; margin-bottom: 14px; }
    .desc { font-size: 17px; line-height: 1.4; color: var(--muted-on-dark); max-width: 365px; }
    .metrics { display: grid; grid-template-columns: 1fr 1fr; border-top: 1px solid var(--line-dark); margin-top: 16px; }
    .m { padding: 13px 0 11px; border-bottom: 1px solid var(--line-dark); }
    .m:nth-child(odd) { padding-right: 18px; border-right: 1px solid var(--line-dark); }
    .m:nth-child(even) { padding-left: 20px; }
    .mv { font-family: 'Anton', sans-serif; font-size: 44px; line-height: 0.92; color: var(--ink-on-dark); }
    .mv.acc { color: var(--accent); }
    .ml { font-size: 11px; color: var(--muted-on-dark); margin-top: 6px; font-weight: 500; }
    .foot { font-size: 11px; color: var(--muted-on-dark); margin-top: 16px; display: flex; justify-content: space-between; align-items: center; }
    .right { padding: 34px 36px 34px 34px; display: flex; flex-direction: column; justify-content: center; background: #0e0c0a; }
    .browser { border: 1px solid rgba(244,239,230,0.22); border-radius: 3px; overflow: hidden; background: #fff; box-shadow: 0 24px 50px rgba(0,0,0,0.45); }
    .bbar { height: 30px; background: #1b1815; border-bottom: 1px solid rgba(244,239,230,0.12); display: flex; align-items: center; justify-content: space-between; padding: 0 12px; }
    .dots { display: flex; gap: 6px; }
    .dots i { width: 8px; height: 8px; border-radius: 50%; background: rgba(244,239,230,0.22); display: block; }
    .url { font-size: 10px; color: var(--muted-on-dark); letter-spacing: 0.08em; }
    .shot { width: 100%; height: 428px; object-fit: cover; object-position: top center; display: block; }
    """
    body = """
    <div class="plate plate-ink"><div class="wrap">
      <div class="left">
        <div>
          <div class="kicker mono"><span class="krule"></span>01 / FLAGSHIP · PRODUCTION</div>
          <div class="title display">STAYZA</div>
          <div class="desc">Verified, commission-free student housing marketplace across Pakistan. Direct WhatsApp owner contact, PostGIS campus search, 14-day freshness rule.</div>
        </div>
        <div>
          <div class="metrics">
            <div class="m"><div class="mv">8</div><div class="ml mono">CITIES LIVE</div></div>
            <div class="m"><div class="mv">260</div><div class="ml mono">CAMPUSES MAPPED</div></div>
            <div class="m"><div class="mv">3</div><div class="ml mono">VERIFICATION TIERS</div></div>
            <div class="m"><div class="mv acc">0%</div><div class="ml mono">STUDENT COMMISSION</div></div>
          </div>
          <div class="foot mono"><span>REACT · TANSTACK START · POSTGIS</span><span style="color: var(--ink-on-dark);">STAYZA.PK &#8599;</span></div>
        </div>
      </div>
      <div class="right"><div class="browser">
        <div class="bbar"><div class="dots"><i></i><i></i><i></i></div><span class="url mono">HTTPS://STAYZA.PK</span><span class="url mono" style="opacity:.45;">LIVE</span></div>
        <img class="shot" src="/img/stayza.webp" alt="Stayza live homepage" />
      </div></div>
    </div></div>
    """
    return page_html(1200, 536, body, css)


def madad_html() -> str:
    css = """
    .wrap { display: grid; grid-template-columns: 650px 1fr; height: 100%; }
    .left { padding: 30px 28px 30px 32px; display: flex; align-items: center; border-right: 1px solid var(--line-light); background: var(--paper-2); }
    .frame { width: 100%; border: 1px solid rgba(20,17,15,0.22); border-radius: 3px; overflow: hidden; background: #040507; box-shadow: 0 18px 38px rgba(20,17,15,0.16); }
    .frame img { width: 100%; height: 368px; object-fit: contain; background: #040507; display: block; }
    .right { padding: 32px 38px 28px 36px; display: flex; flex-direction: column; justify-content: space-between; }
    .kicker { font-size: 12px; color: var(--accent-on-light); font-weight: 700; margin-bottom: 10px; display: flex; align-items: center; gap: 10px; }
    .krule { display: inline-block; width: 20px; height: 2px; background: var(--accent); }
    .title { font-size: 76px; color: var(--ink); line-height: 0.88; margin-bottom: 12px; }
    .desc { font-size: 16px; line-height: 1.4; color: var(--ink-2); }
    .rows { border-top: 1px solid var(--line-light); margin-top: 16px; }
    .row { display: flex; justify-content: space-between; align-items: baseline; padding: 10px 0; border-bottom: 1px solid var(--line-light); }
    .rn { font-family: 'Anton', sans-serif; font-size: 26px; color: var(--ink); line-height: 1; }
    .rn.acc { color: var(--accent-on-light); }
    .rl { font-size: 11px; color: var(--ink-2); font-weight: 500; text-transform: uppercase; letter-spacing: 0.08em; }
    .foot { font-size: 11px; color: var(--ink-2); display: flex; justify-content: space-between; margin-top: 14px; }
    """
    body = """
    <div class="plate plate-paper"><div class="wrap">
      <div class="left"><div class="frame"><img src="/img/madad.webp" alt="Madad v3 offline study room" /></div></div>
      <div class="right">
        <div>
          <div class="kicker mono"><span class="krule"></span>02 / SEARCH ENGINE · C++ &amp; PYTHON</div>
          <div class="title display">MADAD V3</div>
          <div class="desc">Private, offline study room. Custom C++ BM25, HNSW, trie, and graph engine paired with a Python ingestion brain over a CRC32-verified contract.</div>
        </div>
        <div>
          <div class="rows">
            <div class="row"><span class="rl mono">SENTENCES JUDGED RIGHT</span><span class="rn acc">58 / 60</span></div>
            <div class="row"><span class="rl mono">UNSEEN FILES FILED</span><span class="rn">96%</span></div>
            <div class="row"><span class="rl mono">KEYWORD SEARCH (10K)</span><span class="rn">2 MS</span></div>
            <div class="row"><span class="rl mono">AUTOMATED TESTS</span><span class="rn">623 + 11,237</span></div>
          </div>
          <div class="foot mono"><span>CS250 + CS272 · NUST SEECS</span><span style="color: var(--ink); font-weight: 700;">MADAD-EDU.VERCEL.APP &#8599;</span></div>
        </div>
      </div>
    </div></div>
    """
    return page_html(1200, 476, body, css)


def campusflow_html() -> str:
    css = """
    .wrap { display: grid; grid-template-columns: 540px 1fr; height: 100%; }
    .left { padding: 34px 38px 28px 40px; display: flex; flex-direction: column; justify-content: space-between; border-right: 1px solid var(--line-dark); }
    .kicker { font-size: 12px; color: var(--accent-on-dark); font-weight: 700; margin-bottom: 10px; display: flex; align-items: center; gap: 10px; }
    .krule { display: inline-block; width: 20px; height: 2px; background: var(--accent); }
    .title { font-size: 78px; color: var(--ink-on-dark); line-height: 0.88; margin-bottom: 12px; }
    .desc { font-size: 16px; line-height: 1.42; color: var(--muted-on-dark); max-width: 440px; }
    .rows { border-top: 1px solid var(--line-dark); margin-top: 18px; }
    .row { display: flex; justify-content: space-between; align-items: baseline; padding: 10px 0; border-bottom: 1px solid var(--line-dark); }
    .rn { font-family: 'Anton', sans-serif; font-size: 27px; color: var(--ink-on-dark); line-height: 1; }
    .rn.acc { color: var(--accent); }
    .rl { font-size: 11px; color: var(--muted-on-dark); text-transform: uppercase; letter-spacing: 0.08em; }
    .foot { font-size: 11px; color: var(--muted-on-dark); display: flex; justify-content: space-between; margin-top: 14px; }
    .right { background: #0d0b09; display: flex; align-items: center; justify-content: center; gap: 28px; padding: 26px 34px; }
    .phone { height: 404px; border-radius: 26px; overflow: hidden; border: 2px solid rgba(244,239,230,0.2); background: #09090d; box-shadow: 0 22px 46px rgba(0,0,0,0.6); }
    .phone img { height: 100%; width: auto; display: block; }
    """
    body = """
    <div class="plate plate-ink"><div class="wrap">
      <div class="left">
        <div>
          <div class="kicker mono"><span class="krule"></span>03 / ANDROID BETA · OFFLINE-FIRST</div>
          <div class="title display">CAMPUSFLOW</div>
          <div class="desc">Turns a static timetable into one live answer: what is happening right now, and where to go next. Built with React Native, Expo, SQLite, and native Kotlin widgets.</div>
        </div>
        <div>
          <div class="rows">
            <div class="row"><span class="rl mono">TESTS PASSING (17 SUITES)</span><span class="rn acc">156</span></div>
            <div class="row"><span class="rl mono">STORAGE &amp; WIDGETS</span><span class="rn">SQLITE + KOTLIN</span></div>
            <div class="row"><span class="rl mono">RELEASE</span><span class="rn">V1.0.0 BETA</span></div>
          </div>
          <div class="foot mono"><span>CAMPUSFLOW BY STAYZA</span><span style="color: var(--ink-on-dark);">STAYZA.PK/CAMPUSFLOW &#8599;</span></div>
        </div>
      </div>
      <div class="right">
        <div class="phone"><img src="/img/cf-now.webp" alt="CampusFlow Now view" /></div>
        <div class="phone" style="transform: translateY(10px);"><img src="/img/cf-week.webp" alt="CampusFlow Week schedule" /></div>
      </div>
    </div></div>
    """
    return page_html(1200, 472, body, css)


def mini_card_html(
    idx: str, tag: str, title: str, desc: str, fact: str,
    img_src: str, theme: str = "paper", img_pos: str = "top center",
) -> str:
    cls = "plate-paper" if theme == "paper" else "plate-ink"
    k_col = "var(--accent-on-light)" if theme == "paper" else "var(--accent-on-dark)"
    d_col = "var(--ink-2)" if theme == "paper" else "var(--muted-on-dark)"
    line_c = "var(--line-light)" if theme == "paper" else "var(--line-dark)"
    img_bg = "#14110f" if theme == "paper" else "#090807"
    css = f"""
    .card {{ display: flex; flex-direction: column; height: 100%; }}
    .shot-box {{ height: 214px; background: {img_bg}; border-bottom: 1px solid {line_c}; overflow: hidden; padding: 12px 12px 0 12px; }}
    .shot-box img {{ width: 100%; height: 100%; object-fit: cover; object-position: {img_pos}; border: 1px solid rgba(255,255,255,0.12); border-bottom: 0; border-radius: 3px 3px 0 0; display: block; }}
    .meta {{ padding: 18px 22px; display: flex; flex-direction: column; justify-content: space-between; flex: 1; }}
    .k {{ font-size: 11px; color: {k_col}; font-weight: 700; margin-bottom: 6px; }}
    .t {{ font-size: 40px; line-height: 0.9; margin-bottom: 8px; }}
    .d {{ font-size: 14px; line-height: 1.38; color: {d_col}; }}
    .f {{ border-top: 1px solid {line_c}; padding-top: 11px; margin-top: 12px; font-size: 11px; font-weight: 700; display: flex; justify-content: space-between; align-items: center; }}
    """
    body = f"""
    <div class="plate {cls} card">
      <div class="shot-box"><img src="{img_src}" alt="{title}" /></div>
      <div class="meta">
        <div><div class="k mono">{idx} / {tag}</div><div class="t display">{title}</div><div class="d">{desc}</div></div>
        <div class="f mono"><span>{fact}</span><span style="color: {k_col};">&#8599;</span></div>
      </div>
    </div>
    """
    return page_html(392, 384, body, css)


def footer_html() -> str:
    css = """
    .wrap { height: 100%; padding: 0 42px; display: flex; flex-direction: column; justify-content: space-between; }
    .stripe { height: 6px; background: var(--accent); margin: 0 -42px; }
    .mid { display: flex; align-items: center; justify-content: space-between; flex: 1; }
    .quote { font-size: 62px; line-height: 0.9; color: var(--ink-on-dark); }
    .quote span { color: var(--accent); }
    .right { text-align: right; }
    .rk { font-size: 11px; color: var(--accent-on-dark); font-weight: 700; margin-bottom: 6px; }
    .rv { font-size: 16px; color: var(--ink-on-dark); font-weight: 700; }
    .bot { height: 44px; border-top: 1px solid var(--line-dark); display: flex; align-items: center; justify-content: space-between; font-size: 11px; color: var(--muted-on-dark); }
    """
    body = """
    <div class="plate plate-ink"><div class="wrap">
      <div class="stripe"></div>
      <div class="mid">
        <div class="quote display">BUILD WITH PURPOSE.<br/>SHIP <span>CONSISTENTLY.</span></div>
        <div class="right"><div class="rk mono">OPEN TO INTERNSHIPS</div><div class="rv">relentlessrehman@gmail.com</div></div>
      </div>
      <div class="bot mono"><span>ABDUL REHMAN · NUST SEECS CS '29</span><span>ISLAMABAD, PAKISTAN</span><span>@REHMANONCLOUD9</span></div>
    </div></div>
    """
    return page_html(1200, 224, body, css)


def screenshot_html(
    stage: Path, port: int, html_name: str, w: int, h: int, out_name: str, fmt: str = "WEBP", q: int = 90
) -> tuple[str, int, int, float]:
    tmp_png = stage / f"tmp_{out_name}.png"
    url = f"http://127.0.0.1:{port}/{html_name}"
    cmd = [
        CHROME,
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--force-device-scale-factor=2",
        f"--window-size={w},{h}",
        "--virtual-time-budget=6000",
        "--run-all-compositor-stages-before-draw",
        f"--screenshot={tmp_png}",
        url,
    ]
    if os.environ.get("CHROME_NO_SANDBOX") == "1":
        cmd.insert(3, "--no-sandbox")

    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if res.returncode != 0 or not tmp_png.exists():
        raise RuntimeError(f"Chrome failed on {out_name} (code {res.returncode}): {res.stderr.strip()}")

    with Image.open(tmp_png) as raw:
        im = raw.convert("RGB")

    expected = (w * 2, h * 2)
    if im.size != expected:
        raise RuntimeError(f"Unexpected capture size for {out_name}: got {im.size}, expected {expected}")

    # Downscale wide plates to <= 1800px (sharp 2x retina for GitHub's ~900px column)
    if fmt == "WEBP" and im.width > MAX_WIDE_PX:
        new_h = round(im.height * (MAX_WIDE_PX / im.width))
        im = im.resize((MAX_WIDE_PX, new_h), Image.Resampling.LANCZOS)

    target = OUT / f"{out_name}.{fmt.lower()}"
    if fmt == "WEBP":
        im.save(target, "WEBP", quality=q, method=6)
    else:
        im.save(target, "PNG", optimize=True)
    tmp_png.unlink(missing_ok=True)
    return target.name, im.width, im.height, target.stat().st_size / 1024


def main() -> None:
    parser = argparse.ArgumentParser(description="Render GitHub Profile README editorial plates.")
    parser.add_argument("--only", help="Comma-separated plate names to render (e.g. hero,github-proof)")
    args = parser.parse_args()
    only = {x.strip() for x in args.only.split(",")} if args.only else None

    t0 = time.perf_counter()

    with tempfile.TemporaryDirectory() as td:
        stage = Path(td)
        prepare_staging(stage)

        jobs = [
            ("hero.html", hero_html(), 1200, 560, "hero", "WEBP", 90),
            ("c-email.html", button_html("EMAIL ABDUL", primary=True), 288, 68, "c-email", "PNG", 95),
            ("c-portfolio.html", button_html("PORTFOLIO"), 288, 68, "c-portfolio", "PNG", 95),
            ("c-stayza.html", button_html("STAYZA.PK"), 288, 68, "c-stayza", "PNG", 95),
            ("c-linkedin.html", button_html("LINKEDIN"), 288, 68, "c-linkedin", "PNG", 95),
            ("stayza.html", stayza_html(), 1200, 536, "stayza", "WEBP", 90),
            ("work-madad.html", madad_html(), 1200, 476, "work-madad", "WEBP", 90),
            ("work-campusflow.html", campusflow_html(), 1200, 472, "work-campusflow", "WEBP", 90),
            (
                "p-dukaanos.html",
                mini_card_html(
                    "04", "FINTECH PWA", "DUKAANOS",
                    "Urdu voice digital munshi with PakPhone matching & offline queue.",
                    "SHA-256 POSTGRES LEDGER", "/img/dk-xray.webp", theme="paper", img_pos="center center",
                ),
                392, 384, "p-dukaanos", "WEBP", 90,
            ),
            (
                "p-snaptype.html",
                mini_card_html(
                    "05", "WINDOWS · MIT", "SNAPTYPE",
                    "Local text expander with per-app rules, instant undo & stats.",
                    "V1.5.1 · PYTHON · 20 SNIPPETS", "/img/snaptype.webp", theme="ink", img_pos="top left",
                ),
                392, 384, "p-snaptype", "WEBP", 90,
            ),
            (
                "p-password.html",
                mini_card_html(
                    "06", "SECURITY · 3D", "PASSWORD LAB",
                    "Browser-local password analysis & hashing lab using Web Crypto.",
                    "REACT 19 · THREE.JS", "/img/password.webp", theme="paper", img_pos="center top",
                ),
                392, 384, "p-password", "WEBP", 90,
            ),
            ("footer.html", footer_html(), 1200, 224, "footer", "WEBP", 90),
        ]

        if only:
            jobs = [j for j in jobs if j[4] in only]
            if not jobs:
                raise SystemExit(f"No matching plates for --only={args.only}")

        for fname, content, *_ in jobs:
            (stage / fname).write_text(content, encoding="utf-8")

        class QuietHandler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *a, **kw):
                super().__init__(*a, directory=str(stage), **kw)
            def log_message(self, fmt, *a):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                futs = [
                    pool.submit(screenshot_html, stage, port, fname, w, h, out_name, fmt, q)
                    for fname, _, w, h, out_name, fmt, q in jobs
                ]
                results = [f.result() for f in futs]
        finally:
            server.shutdown()
            server.server_close()

    total_kb = sum(r[3] for r in results)
    for name, rw, rh, kb in results:
        print(f"rendered {name:22s} {rw:4d}x{rh:<4d} {kb:6.1f} KB")
    print(f"done: {len(results)} plates, {total_kb:.1f} KB total in {time.perf_counter() - t0:.1f}s")


if __name__ == "__main__":
    main()
