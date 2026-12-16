#!/usr/bin/env python3
"""Local 1-click browser review UI for TraceCR-Bench human sign-off.

Serves two queues on http://127.0.0.1:8765 (zero external dependencies):
  1. Clean Split Sign-Off (16 language-qualified clean PRs)
  2. Blinded Unmatched Findings Audit (96 stratified blinded findings)

Auto-saves every verdict atomically with UTC timestamp and reviewer_id.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import tempfile
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_DIR = ROOT / "data" / "manifests"
PACKS_DIR = ROOT / "data" / "packs"
ANALYSIS_DIR = ROOT / "runs" / "first_study_20pr_defect" / "analysis"

CLEAN_AUDIT_PATH = MANIFEST_DIR / "clean_split_audit_qualified.json"
UNMATCHED_AUDIT_PATH = ANALYSIS_DIR / "unmatched_human_audit_sample_blind.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as tmp:
        json.dump(data, tmp, indent=2, sort_keys=True)
        tmp.flush()
        os.fsync(tmp.fileno())
        tmp_name = tmp.name
    os.replace(tmp_name, path)


def read_diff_text(instance_id: str, max_chars: int = 80_000) -> str:
    p = PACKS_DIR / instance_id.replace("#", "__") / "diff_only.txt"
    if not p.exists():
        return "(diff_only.txt not found locally)"
    txt = p.read_text(encoding="utf-8", errors="replace")
    if len(txt) > max_chars:
        return txt[:max_chars] + f"\n\n... [truncated at {max_chars} chars; see GitHub PR link for full diff]"
    return txt


INDEX_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>TraceCR-Bench — Human Sign-Off UI</title>
<style>
  :root {
    --bg: #0f1117; --panel: #171a22; --border: #2a2f3d;
    --text: #e6e9f2; --muted: #8b93a7; --accent: #5b8cff;
    --green: #2ea043; --red: #da3633; --amber: #d29922; --gray: #4b5563;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); }
  header { display: flex; align-items: center; justify-content: space-between; padding: 12px 20px; background: var(--panel); border-bottom: 1px solid var(--border); position: sticky; top: 0; z-index: 10; }
  .tabs { display: flex; gap: 8px; }
  .tab { padding: 8px 14px; border-radius: 6px; border: 1px solid var(--border); background: transparent; color: var(--text); cursor: pointer; font-weight: 600; }
  .tab.active { background: var(--accent); border-color: var(--accent); color: #fff; }
  .meta { font-size: 13px; color: var(--muted); }
  main { max-width: 1280px; margin: 18px auto; padding: 0 18px 40px; }
  .card { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 18px; margin-bottom: 14px; }
  .row { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }
  .badge { font-size: 12px; padding: 3px 8px; border-radius: 999px; background: #232838; color: #c7d2fe; border: 1px solid var(--border); }
  .badge.sev-high { background: #3b1419; color: #fca5a5; border-color: #7f1d1d; }
  .badge.sev-medium { background: #3b2a10; color: #fcd34d; border-color: #78350f; }
  .badge.sev-low { background: #1e293b; color: #93c5fd; border-color: #1e3a8a; }
  .btn { padding: 10px 16px; border-radius: 8px; border: 1px solid var(--border); background: #222634; color: var(--text); font-weight: 600; cursor: pointer; font-size: 14px; }
  .btn:hover { filter: brightness(1.15); }
  .btn.green { background: #163322; border-color: var(--green); color: #7ee787; }
  .btn.green.selected { background: var(--green); color: #fff; }
  .btn.red { background: #38161a; border-color: var(--red); color: #ffa198; }
  .btn.red.selected { background: var(--red); color: #fff; }
  .btn.amber { background: #35270f; border-color: var(--amber); color: #f2cc60; }
  .btn.amber.selected { background: var(--amber); color: #111; }
  .btn.gray { background: #242933; border-color: var(--gray); color: #cbd5e1; }
  .btn.gray.selected { background: var(--gray); color: #fff; }
  .nav { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
  .progress { height: 6px; background: #232838; border-radius: 999px; overflow: hidden; margin-bottom: 14px; }
  .progress-bar { height: 100%; background: var(--accent); transition: width 0.2s; }
  a { color: #79c0ff; text-decoration: none; }
  a:hover { text-decoration: underline; }
  pre.code { background: #0b0d12; border: 1px solid var(--border); border-radius: 8px; padding: 12px; overflow: auto; max-height: 540px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; line-height: 1.45; margin: 10px 0 0; }
  .diff-add { color: #7ee787; background: rgba(46, 160, 67, 0.12); display: block; }
  .diff-del { color: #ffa198; background: rgba(218, 54, 51, 0.14); display: block; }
  .diff-hunk { color: #79c0ff; font-weight: 600; display: block; }
  .line-hi { background: rgba(210, 153, 34, 0.22); display: block; }
  textarea { width: 100%; background: #0b0d12; color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 8px; font-family: inherit; font-size: 13px; margin-top: 10px; }
  .finding-box { background: #121620; border-left: 3px solid var(--accent); padding: 12px 14px; border-radius: 6px; margin: 10px 0; font-size: 14.5px; line-height: 1.5; white-space: pre-wrap; }
  .hint { font-size: 12px; color: var(--muted); margin-top: 6px; }
  .saved-toast { font-size: 12px; color: #7ee787; margin-left: 10px; opacity: 0; transition: opacity 0.2s; }
  .saved-toast.show { opacity: 1; }
</style>
</head>
<body>
<header>
  <div class="tabs">
    <button class="tab active" id="tab-clean" onclick="switchTab('clean')">1. Clean PR Sign-Off (<span id="clean-count">0/0</span>)</button>
    <button class="tab" id="tab-unmatched" onclick="switchTab('unmatched')">2. Blinded Unmatched Audit (<span id="unm-count">0/0</span>)</button>
  </div>
  <div class="meta">
    Reviewer: <strong id="reviewer-name">tuhin</strong> |
    Shortcuts: <code>1–4</code> verdict, <code>← / →</code> prev/next
    <span class="saved-toast" id="toast">Saved ✓</span>
  </div>
</header>

<main id="app">Loading...</main>

<script>
let state = { tab: 'clean', clean: null, unmatched: null, cleanIdx: 0, unmIdx: 0, diffCache: {} };

async function loadAll() {
  const [cRes, uRes] = await Promise.all([fetch('/api/clean'), fetch('/api/unmatched')]);
  state.clean = await cRes.json();
  state.unmatched = await uRes.json();
  document.getElementById('reviewer-name').textContent = state.clean.reviewer_id || 'tuhin';
  // Jump to first unreviewed item in each tab
  const firstC = state.clean.reviews.findIndex(r => r.verified_zero_material_defects === null);
  state.cleanIdx = firstC >= 0 ? firstC : 0;
  const firstU = state.unmatched.items.findIndex(r => r.human_verdict === null);
  state.unmIdx = firstU >= 0 ? firstU : 0;
  updateCounts();
  render();
}

function updateCounts() {
  const cDone = state.clean.reviews.filter(r => r.verified_zero_material_defects !== null).length;
  document.getElementById('clean-count').textContent = `${cDone}/${state.clean.reviews.length}`;
  const uDone = state.unmatched.items.filter(r => r.human_verdict !== null).length;
  document.getElementById('unm-count').textContent = `${uDone}/${state.unmatched.items.length}`;
}

function showToast() {
  const t = document.getElementById('toast');
  t.classList.add('show');
  setTimeout(() => t.classList.remove('show'), 1200);
}

function switchTab(tab) {
  state.tab = tab;
  document.getElementById('tab-clean').classList.toggle('active', tab === 'clean');
  document.getElementById('tab-unmatched').classList.toggle('active', tab === 'unmatched');
  render();
}

function esc(s) {
  return String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

function formatDiff(txt) {
  return txt.split('\n').map(line => {
    const e = esc(line);
    if (line.startsWith('+') && !line.startsWith('+++')) return `<span class="diff-add">${e}</span>`;
    if (line.startsWith('-') && !line.startsWith('---')) return `<span class="diff-del">${e}</span>`;
    if (line.startsWith('@@')) return `<span class="diff-hunk">${e}</span>`;
    return e;
  }).join('\n');
}

function formatSnippet(txt, startLine, endLine) {
  const s = Number(startLine || 0), e = Number(endLine || s);
  return txt.split('\n').map(line => {
    const m = line.match(/^\s*(\d+)\s*\|/);
    const ln = m ? Number(m[1]) : 0;
    const escaped = esc(line);
    if (s > 0 && ln >= s && ln <= e) return `<span class="line-hi">${escaped}</span>`;
    return escaped;
  }).join('\n');
}

async function renderClean() {
  const list = state.clean.reviews;
  const item = list[state.cleanIdx];
  const done = list.filter(r => r.verified_zero_material_defects !== null).length;
  const pct = Math.round((done / Math.max(list.length, 1)) * 100);
  const v = item.verified_zero_material_defects;

  if (!state.diffCache[item.instance_id]) {
    const r = await fetch(`/api/diff?instance_id=${encodeURIComponent(item.instance_id)}`);
    state.diffCache[item.instance_id] = (await r.json()).diff;
  }
  const diffHtml = formatDiff(state.diffCache[item.instance_id]);

  document.getElementById('app').innerHTML = `
    <div class="progress"><div class="progress-bar" style="width:${pct}%"></div></div>
    <div class="nav">
      <div class="row">
        <button class="btn" onclick="step(-1)">← Prev</button>
        <strong>PR ${state.cleanIdx + 1} of ${list.length}</strong>
        <button class="btn" onclick="step(1)">Next →</button>
        <button class="btn" onclick="jumpNextUnreviewed()">Next Unreviewed</button>
      </div>
      <div class="meta">${done}/${list.length} signed off (${pct}%)</div>
    </div>
    <div class="card">
      <div class="row" style="justify-content:space-between;">
        <div class="row">
          <span class="badge">${esc(item.language)}</span>
          <span class="badge">${item.pr_change_line_count} lines</span>
          <strong>${esc(item.instance_id)}</strong>
        </div>
        <a href="${esc(item.pr_url)}" target="_blank">Open PR on GitHub ↗</a>
      </div>
      <div style="margin-top:8px; font-size:15px;"><strong>Title:</strong> ${esc(item.pr_title)}</div>
      <div class="hint">Prod files: ${esc((item.prod_files || []).join(', '))}</div>
      <div class="row" style="margin-top:14px;">
        <button class="btn green ${v === true ? 'selected' : ''}" onclick="saveClean(true)">1: Clean (0 Material Defects)</button>
        <button class="btn red ${v === false ? 'selected' : ''}" onclick="saveClean(false)">2: Has Real Bug (Exclude)</button>
        <button class="btn gray ${v === 'unsure' ? 'selected' : ''}" onclick="saveClean('unsure')">3: Unsure / Skip</button>
      </div>
      <textarea id="note-box" rows="2" placeholder="Optional note (e.g., why excluded)..." onchange="saveCleanNote()">${esc(item.notes)}</textarea>
      <pre class="code">${diffHtml}</pre>
    </div>
  `;
}

function renderUnmatched() {
  const list = state.unmatched.items;
  const item = list[state.unmIdx];
  const f = item.finding || {};
  const done = list.filter(r => r.human_verdict !== null).length;
  const pct = Math.round((done / Math.max(list.length, 1)) * 100);
  const v = item.human_verdict;
  const sev = (f.severity || 'unknown').toLowerCase();
  const blobUrl = `${item.pr_url.replace(/\/pull\/\d+$/, '')}/blob/${item.target_commit}/${f.path}#L${f.start_line || 1}`;

  document.getElementById('app').innerHTML = `
    <div class="progress"><div class="progress-bar" style="width:${pct}%"></div></div>
    <div class="nav">
      <div class="row">
        <button class="btn" onclick="step(-1)">← Prev</button>
        <strong>Finding ${state.unmIdx + 1} of ${list.length} (${esc(item.audit_id)})</strong>
        <button class="btn" onclick="step(1)">Next →</button>
        <button class="btn" onclick="jumpNextUnreviewed()">Next Unreviewed</button>
      </div>
      <div class="meta">${done}/${list.length} adjudicated (${pct}%) — <em>Model/Context/Effort Blinded</em></div>
    </div>
    <div class="card">
      <div class="row" style="justify-content:space-between;">
        <div class="row">
          <span class="badge">${esc(item.language)}</span>
          <span class="badge sev-${esc(sev)}">sev: ${esc(sev)}</span>
          <span class="badge">${esc(f.category)}</span>
          <code>${esc(f.path)}:${f.start_line || '?'}-${f.end_line || '?'}</code>
        </div>
        <div class="row">
          <a href="${esc(blobUrl)}" target="_blank">File at Commit ↗</a>
          <a href="${esc(item.pr_url)}" target="_blank">GitHub PR ↗</a>
        </div>
      </div>
      <div class="finding-box">${esc(f.comment)}</div>
      <div class="row">
        <button class="btn green ${v === 'TRUE_DEFECT' ? 'selected' : ''}" onclick="saveUnmatched('TRUE_DEFECT')">1: TRUE_DEFECT</button>
        <button class="btn amber ${v === 'NITPICK_VALID' ? 'selected' : ''}" onclick="saveUnmatched('NITPICK_VALID')">2: NITPICK_VALID</button>
        <button class="btn red ${v === 'FALSE_POSITIVE' ? 'selected' : ''}" onclick="saveUnmatched('FALSE_POSITIVE')">3: FALSE_POSITIVE</button>
        <button class="btn gray ${v === 'UNSURE' ? 'selected' : ''}" onclick="saveUnmatched('UNSURE')">4: UNSURE</button>
      </div>
      <textarea id="note-box" rows="2" placeholder="Optional short justification..." onchange="saveUnmatchedNote()">${esc(item.notes)}</textarea>
      <div class="hint">Code around lines ${f.start_line || '?'}-${f.end_line || '?'} at reviewed commit <code>${esc((item.target_commit || '').slice(0, 12))}</code> (highlighted):</div>
      <pre class="code">${formatSnippet(item.code_snippet || '', f.start_line, f.end_line)}</pre>
    </div>
  `;
}

function render() {
  if (state.tab === 'clean') renderClean();
  else renderUnmatched();
}

function step(delta) {
  if (state.tab === 'clean') {
    state.cleanIdx = Math.max(0, Math.min(state.clean.reviews.length - 1, state.cleanIdx + delta));
  } else {
    state.unmIdx = Math.max(0, Math.min(state.unmatched.items.length - 1, state.unmIdx + delta));
  }
  render();
}

function jumpNextUnreviewed() {
  if (state.tab === 'clean') {
    const idx = state.clean.reviews.findIndex((r, i) => i > state.cleanIdx && r.verified_zero_material_defects === null);
    const wrap = state.clean.reviews.findIndex(r => r.verified_zero_material_defects === null);
    state.cleanIdx = idx >= 0 ? idx : (wrap >= 0 ? wrap : state.cleanIdx);
  } else {
    const idx = state.unmatched.items.findIndex((r, i) => i > state.unmIdx && r.human_verdict === null);
    const wrap = state.unmatched.items.findIndex(r => r.human_verdict === null);
    state.unmIdx = idx >= 0 ? idx : (wrap >= 0 ? wrap : state.unmIdx);
  }
  render();
}

async function saveClean(verdict) {
  const item = state.clean.reviews[state.cleanIdx];
  item.verified_zero_material_defects = verdict;
  item.notes = document.getElementById('note-box')?.value || '';
  await fetch('/api/clean', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ instance_id: item.instance_id, verified_zero_material_defects: verdict, notes: item.notes })
  });
  updateCounts(); showToast();
  if (state.cleanIdx < state.clean.reviews.length - 1) state.cleanIdx++;
  render();
}

async function saveCleanNote() {
  const item = state.clean.reviews[state.cleanIdx];
  item.notes = document.getElementById('note-box')?.value || '';
  await fetch('/api/clean', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ instance_id: item.instance_id, verified_zero_material_defects: item.verified_zero_material_defects, notes: item.notes })
  });
  showToast();
}

async function saveUnmatched(verdict) {
  const item = state.unmatched.items[state.unmIdx];
  item.human_verdict = verdict;
  item.notes = document.getElementById('note-box')?.value || '';
  await fetch('/api/unmatched', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ audit_id: item.audit_id, human_verdict: verdict, notes: item.notes })
  });
  updateCounts(); showToast();
  if (state.unmIdx < state.unmatched.items.length - 1) state.unmIdx++;
  render();
}

async function saveUnmatchedNote() {
  const item = state.unmatched.items[state.unmIdx];
  item.notes = document.getElementById('note-box')?.value || '';
  await fetch('/api/unmatched', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ audit_id: item.audit_id, human_verdict: item.human_verdict, notes: item.notes })
  });
  showToast();
}

document.addEventListener('keydown', e => {
  if (document.activeElement && document.activeElement.tagName === 'TEXTAREA') return;
  if (e.key === 'ArrowRight') step(1);
  else if (e.key === 'ArrowLeft') step(-1);
  else if (state.tab === 'clean') {
    if (e.key === '1') saveClean(true);
    else if (e.key === '2') saveClean(false);
    else if (e.key === '3') saveClean('unsure');
  } else {
    if (e.key === '1') saveUnmatched('TRUE_DEFECT');
    else if (e.key === '2') saveUnmatched('NITPICK_VALID');
    else if (e.key === '3') saveUnmatched('FALSE_POSITIVE');
    else if (e.key === '4') saveUnmatched('UNSURE');
  }
});

loadAll();
</script>
</body>
</html>
"""


class ReviewHandler(BaseHTTPRequestHandler):
    def _send_json(self, obj: Any, status: int = 200) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt: str, *args: Any) -> None:
        return  # quiet logs

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            raw = INDEX_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        elif parsed.path == "/api/clean":
            self._send_json(json.loads(CLEAN_AUDIT_PATH.read_text(encoding="utf-8")))
        elif parsed.path == "/api/unmatched":
            self._send_json(json.loads(UNMATCHED_AUDIT_PATH.read_text(encoding="utf-8")))
        elif parsed.path == "/api/diff":
            qs = parse_qs(parsed.query)
            iid = (qs.get("instance_id") or [""])[0]
            self._send_json({"instance_id": iid, "diff": read_diff_text(iid)})
        else:
            self._send_json({"error": "not found"}, 404)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        if self.path == "/api/clean":
            data = json.loads(CLEAN_AUDIT_PATH.read_text(encoding="utf-8"))
            for r in data["reviews"]:
                if r["instance_id"] == body.get("instance_id"):
                    r["verified_zero_material_defects"] = body.get("verified_zero_material_defects")
                    r["notes"] = body.get("notes", "")
                    r["reviewed_at"] = utc_now()
                    break
            data["locked_for_scoring"] = all(r["verified_zero_material_defects"] is not None for r in data["reviews"])
            atomic_write_json(CLEAN_AUDIT_PATH, data)
            self._send_json({"ok": True, "locked_for_scoring": data["locked_for_scoring"]})
        elif self.path == "/api/unmatched":
            data = json.loads(UNMATCHED_AUDIT_PATH.read_text(encoding="utf-8"))
            for item in data["items"]:
                if item["audit_id"] == body.get("audit_id"):
                    item["human_verdict"] = body.get("human_verdict")
                    item["notes"] = body.get("notes", "")
                    item["reviewed_at"] = utc_now()
                    break
            atomic_write_json(UNMATCHED_AUDIT_PATH, data)
            self._send_json({"ok": True})
        else:
            self._send_json({"error": "not found"}, 404)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run TraceCR-Bench local human review UI.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = HTTPServer((args.host, args.port), ReviewHandler)
    print(f"TraceCR-Bench Human Review UI running at http://{args.host}:{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
