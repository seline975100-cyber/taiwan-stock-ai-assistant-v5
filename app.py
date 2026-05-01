# -*- coding: utf-8 -*-
"""
台股收盤 AI 助理網站｜LIVE FIX 2 最新交易日修正版
- 不需要 pip install
- 不需要 pandas / Flask / tzdata / zoneinfo
- 資料來源：Yahoo Finance + FinMind + TWSE 交叉補最新收盤，Google News RSS 新聞
- 啟動：py app.py
- 本機打開：http://127.0.0.1:5000
- Render 部署版不需要 static 資料夾，首頁已內嵌在 app.py；18:00 後自動刷新並用 FinMind/TWSE 補最新交易日
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
import time
import socket
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, date, timedelta, timezone
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "5000"))
ROOT = Path(__file__).resolve().parent
# 單檔部署版：不需要 static 資料夾，首頁 HTML 已直接內嵌在 app.py
STATIC = ROOT
CACHE_DIR = ROOT / "cache"
CACHE_DIR.mkdir(exist_ok=True)

# Render 修正版：即使 GitHub 沒有成功上傳 static/index.html，也能直接顯示首頁。
EMBEDDED_INDEX_HTML = '<!doctype html>\n<html lang="zh-Hant">\n<head>\n  <meta charset="utf-8" />\n  <meta name="viewport" content="width=device-width, initial-scale=1" />\n  <title>台股收盤 AI 助理</title>\n  <style>\n    :root {\n      --bg: #f4f6fb;\n      --card: #ffffff;\n      --text: #162033;\n      --muted: #667085;\n      --line: #e5e8ef;\n      --blue: #3f66e6;\n      --blue2: #284cc7;\n      --green: #0f9f6e;\n      --red: #d64545;\n      --yellow: #b7791f;\n      --shadow: 0 16px 45px rgba(30, 41, 59, 0.08);\n    }\n    * { box-sizing: border-box; }\n    body {\n      margin: 0;\n      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", "Microsoft JhengHei", sans-serif;\n      background: radial-gradient(circle at top left, #eef3ff 0, #f6f7fb 40%, #f4f6fb 100%);\n      color: var(--text);\n      line-height: 1.55;\n    }\n    .wrap { max-width: 1280px; margin: 0 auto; padding: 28px 18px 56px; }\n    header { display: flex; justify-content: space-between; gap: 20px; align-items: flex-start; margin-bottom: 22px; }\n    .title h1 { margin: 0; font-size: 32px; letter-spacing: -0.03em; }\n    .title p { margin: 8px 0 0; color: var(--muted); font-size: 15px; }\n    .toolbar { background: rgba(255,255,255,0.88); border: 1px solid var(--line); border-radius: 22px; padding: 14px; display: flex; flex-wrap: wrap; gap: 10px; align-items: center; box-shadow: var(--shadow); min-width: 420px; justify-content: flex-end; }\n    label { font-weight: 700; }\n    input[type="date"] { border: 1px solid var(--line); border-radius: 14px; padding: 13px 14px; font-size: 16px; color: var(--text); background: #fff; }\n    button { border: 0; border-radius: 14px; padding: 13px 18px; font-weight: 800; font-size: 15px; cursor: pointer; transition: 0.18s ease; white-space: nowrap; }\n    button:hover { transform: translateY(-1px); }\n    .primary { background: var(--blue); color: white; }\n    .primary:hover { background: var(--blue2); }\n    .ghost { background: #edf1f8; color: #24324a; }\n    .meta { color: var(--muted); font-size: 15px; margin: 6px 0 22px; display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }\n    .pill { display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px; border-radius: 999px; background: #fff; border: 1px solid var(--line); color: #475467; font-size: 13px; font-weight: 700; }\n    .grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px; }\n    .card { background: rgba(255,255,255,0.96); border: 1px solid var(--line); border-radius: 24px; padding: 22px; box-shadow: var(--shadow); min-height: 360px; }\n    .card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 14px; margin-bottom: 14px; }\n    .name { font-size: 24px; font-weight: 900; letter-spacing: -0.02em; margin: 0; }\n    .symbol { color: var(--muted); font-size: 14px; margin-top: 2px; }\n    .badge { padding: 7px 12px; border-radius: 999px; font-size: 13px; font-weight: 900; white-space: nowrap; }\n    .badge.up { background: #fdecec; color: var(--red); }\n    .badge.down { background: #e9f8f1; color: var(--green); }\n    .badge.flat { background: #fff7e6; color: var(--yellow); }\n    .price-row { display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; margin: 12px 0 6px; }\n    .price { font-size: 34px; font-weight: 950; letter-spacing: -0.04em; }\n    .change { font-size: 17px; font-weight: 900; }\n    .pos { color: var(--red); }\n    .neg { color: var(--green); }\n    .muted { color: var(--muted); }\n    .kv { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin: 16px 0; }\n    .kv div { background: #f7f9fc; border: 1px solid #edf0f5; border-radius: 16px; padding: 11px 12px; }\n    .kv b { display:block; font-size: 12px; color: var(--muted); margin-bottom: 2px; }\n    .kv span { font-weight: 850; }\n    h3 { margin: 18px 0 8px; font-size: 16px; }\n    p { margin: 8px 0; }\n    ul { margin: 8px 0 0 18px; padding: 0; }\n    li { margin: 6px 0; }\n    .news-list { list-style: none; margin-left: 0; }\n    .news-list li { padding: 9px 0; border-bottom: 1px solid #eef1f5; }\n    .news-list a { color: #2448c2; text-decoration: none; font-weight: 700; }\n    .news-list a:hover { text-decoration: underline; }\n    .error { padding: 18px; border-radius: 18px; background: #fff8e6; color: #744210; border: 1px solid #ffe2a8; }\n    .loading { display: grid; place-items: center; min-height: 280px; color: var(--muted); font-weight: 800; border: 1px dashed #d5dbea; border-radius: 24px; background: rgba(255,255,255,0.5); }\n    .spinner { width: 26px; height: 26px; border: 4px solid #dfe5f4; border-top-color: var(--blue); border-radius: 50%; animation: spin 1s linear infinite; margin-bottom: 10px; }\n    @keyframes spin { to { transform: rotate(360deg); } }\n    .chart-area { margin: 18px 0 16px; display: grid; gap: 10px; }\n    .chart-card { background: linear-gradient(180deg, #ffffff 0%, #f9fbff 100%); border: 1px solid #e8edf6; border-radius: 18px; padding: 12px; overflow: hidden; }\n    .chart-title { display:flex; justify-content:space-between; align-items:center; gap:10px; margin-bottom: 6px; font-size: 13px; font-weight: 900; color:#344054; }\n    .legend { display:flex; flex-wrap:wrap; gap:8px; font-size:12px; color:#667085; font-weight:800; }\n    .legend span { display:inline-flex; align-items:center; gap:5px; }\n    .dot { width:10px; height:3px; border-radius:999px; display:inline-block; }\n    .d-close { background:#3158d4; } .d-ma5 { background:#e59f18; } .d-ma20 { background:#0f9f6e; } .d-vol { background:#9aa8c2; } .d-buy { background:#d64545; } .d-sell { background:#0f9f6e; } .d-flat { background:#9aa8c2; }\n    .chart-svg { width: 100%; height: auto; display: block; }\n    .tooltip-note { font-size: 12px; color: #667085; margin-top: 2px; }\n    .decision-box { margin: 16px 0; border: 1px solid #dce5f4; border-radius: 20px; background: linear-gradient(135deg, #ffffff 0%, #f3f7ff 100%); padding: 16px; }\n    .decision-top { display:flex; justify-content:space-between; align-items:flex-start; gap:12px; margin-bottom: 10px; }\n    .decision-title { font-size: 13px; color:#667085; font-weight:900; margin-bottom:4px; }\n    .decision-action { font-size: 22px; font-weight: 950; letter-spacing:-0.03em; }\n    .decision-action.buy { color: var(--red); }\n    .decision-action.sell { color: var(--green); }\n    .decision-action.hold { color: var(--blue2); }\n    .decision-tag { display:inline-flex; padding:6px 10px; border-radius:999px; background:#fff; border:1px solid #dfe6f3; color:#344054; font-size:12px; font-weight:900; white-space:nowrap; }\n    .decision-text { margin: 8px 0 10px; color:#24324a; font-weight:700; }\n    .decision-grid { display:grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap:8px; margin: 10px 0; }\n    .decision-grid div { background:#fff; border:1px solid #e7edf6; border-radius:14px; padding:10px; }\n    .decision-grid b { display:block; font-size:12px; color:#667085; margin-bottom:3px; }\n    .decision-grid span { font-weight:900; }\n    .signal-wrap { display:grid; grid-template-columns: 1fr 1fr; gap:10px; margin-top: 10px; }\n    .signal-card { background:#fff; border:1px solid #e7edf6; border-radius:14px; padding:10px 12px; }\n    .signal-card b { font-size:13px; }\n    .signal-card ul { margin-left: 18px; font-size: 13px; }\n\n    footer { margin-top: 26px; color: var(--muted); font-size: 13px; }\n    .small { font-size: 13px; color: var(--muted); }\n    .warn { background: #f8fbff; border: 1px solid var(--line); border-radius: 18px; padding: 14px; margin-top: 20px; }\n    @media (max-width: 980px) { header { flex-direction: column; } .toolbar { min-width: 0; width: 100%; justify-content: flex-start; } .grid { grid-template-columns: 1fr; } }\n    @media (max-width: 560px) { .title h1 { font-size: 26px; } input[type="date"], button { width: 100%; } .toolbar { align-items: stretch; } .kv { grid-template-columns: 1fr; } .decision-grid { grid-template-columns: 1fr; } .signal-wrap { grid-template-columns: 1fr; } .price { font-size: 30px; } }\n  </style>\n</head>\n<body>\n  <main class="wrap">\n    <header>\n      <section class="title">\n        <h1>台股收盤 AI 助理</h1>\n        <p>每天收盤後查看台積電、台達電、聯電、0050 的走勢、原因、新聞與短線觀察。已加入股價線圖、均線、逐日紅綠成交量與技術面操作決策；台股開盤日 18:00 後會自動抓最新收盤。<br><b>版本：v2026-05-01-LIVE-FIX-5</b></p>\n      </section>\n      <section class="toolbar">\n        <label for="dateInput">查詢日期</label>\n        <input id="dateInput" type="date" min="2010-01-01" />\n        <button class="primary" id="viewBtn">查看這天</button>\n        <button class="ghost" id="latestBtn">回到今天</button>\n        <button class="primary" id="refreshBtn">重新抓取</button>\n      </section>\n    </header>\n\n    <div class="meta" id="meta"></div>\n    <section id="content" class="grid">\n      <div class="loading"><div><div class="spinner"></div>正在抓取股價與新聞...</div></div>\n    </section>\n\n    <section class="warn">\n      <b>提醒：</b>本網站內容僅供個人學習與資訊整理，不構成投資建議。股市投資有風險，請自行判斷並設定停損停利。\n    </section>\n    <footer>資料來源優先使用 Yahoo Finance Chart API，備援 TWSE 官方 STOCK_DAY；新聞來源為 Google News RSS。圖表為前端即時繪製，不需要額外安裝套件。</footer>\n  </main>\n\n<script>\nconst dateInput = document.getElementById(\'dateInput\');\nconst viewBtn = document.getElementById(\'viewBtn\');\nconst latestBtn = document.getElementById(\'latestBtn\');\nconst refreshBtn = document.getElementById(\'refreshBtn\');\nconst content = document.getElementById(\'content\');\nconst meta = document.getElementById(\'meta\');\n\nfunction twDateString(d = new Date()) {\n  const fmt = new Intl.DateTimeFormat(\'sv-SE\', { timeZone: \'Asia/Taipei\', year:\'numeric\', month:\'2-digit\', day:\'2-digit\' });\n  return fmt.format(d);\n}\nfunction getQueryDate() { const url = new URL(location.href); return url.searchParams.get(\'date\') || twDateString(); }\nfunction moneyClass(v) { if (v > 0) return \'pos\'; if (v < 0) return \'neg\'; return \'muted\'; }\nfunction badgeClass(trend) { if (trend === \'偏多\') return \'up\'; if (trend === \'偏空\') return \'down\'; return \'flat\'; }\nfunction safe(s) { return String(s ?? \'\').replace(/[&<>"]/g, ch => ({\'&\':\'&amp;\',\'<\':\'&lt;\',\'>\':\'&gt;\',\'"\':\'&quot;\'}[ch])); }\nfunction loading() { content.className = \'grid\'; content.innerHTML = \'<div class="loading" style="grid-column:1/-1"><div><div class="spinner"></div>正在抓取股價與新聞...</div></div>\'; }\nfunction updateUrl(date) { const url = new URL(location.href); url.searchParams.set(\'date\', date); history.replaceState(null, \'\', url.toString()); }\nfunction fmtNum(v, digits=2) { if (v === null || v === undefined || Number.isNaN(Number(v))) return \'—\'; const n = Number(v); return n.toLocaleString(\'zh-TW\', { maximumFractionDigits: digits, minimumFractionDigits: 0 }); }\nfunction shortDate(s) { return String(s || \'\').slice(5); }\n\nfunction linePath(points, key, x, y) {\n  let d = \'\';\n  let started = false;\n  points.forEach((p, i) => {\n    const v = Number(p[key]);\n    if (!Number.isFinite(v)) { started = false; return; }\n    d += `${started ? \'L\' : \'M\'}${x(i).toFixed(1)},${y(v).toFixed(1)} `;\n    started = true;\n  });\n  return d.trim();\n}\n\nfunction makePriceChart(rawPoints) {\n  const points = (rawPoints || []).filter(p => Number.isFinite(Number(p.close))).slice(-70);\n  if (points.length < 2) return \'<div class="chart-card small">股價資料不足，暫時無法繪製線圖。</div>\';\n  const W = 640, H = 250, L = 62, R = 18, T = 18, B = 32;\n  const values = [];\n  points.forEach(p => [\'close\',\'ma5\',\'ma20\'].forEach(k => { const v = Number(p[k]); if (Number.isFinite(v)) values.push(v); }));\n  let min = Math.min(...values), max = Math.max(...values);\n  if (min === max) { min -= 1; max += 1; }\n  const pad = (max - min) * 0.08;\n  min -= pad; max += pad;\n  const x = i => L + (i / Math.max(1, points.length - 1)) * (W - L - R);\n  const y = v => T + (max - v) / (max - min) * (H - T - B);\n  const closePath = linePath(points, \'close\', x, y);\n  const ma5Path   = linePath(points, \'ma5\',   x, y);\n  const ma20Path  = linePath(points, \'ma20\',  x, y);\n  const last = points[points.length - 1];\n  const lastX = x(points.length - 1), lastY = y(Number(last.close));\n  const mid = (min + max) / 2;\n  const uid = \'pc_\' + Math.random().toString(36).slice(2, 8);\n  const ptData = points.map((p, i) => ({\n    d: p.date,\n    c: Number(p.close),\n    m5:  Number.isFinite(Number(p.ma5))  ? Number(p.ma5)  : null,\n    m20: Number.isFinite(Number(p.ma20)) ? Number(p.ma20) : null,\n    xi: x(i),\n    yi: y(Number(p.close))\n  }));\n  return `<div class="chart-card" style="position:relative">\n    <div class="chart-title"><span>近 ${points.length} 個交易日股價線圖（滑鼠/觸控可查詳細）</span><span class="legend"><span><i class="dot d-close"></i>收盤</span><span><i class="dot d-ma5"></i>MA5</span><span><i class="dot d-ma20"></i>MA20</span></span></div>\n    <div id="${uid}_tip" style="display:none;position:absolute;top:38px;left:50%;transform:translateX(-50%);background:#1e2a3a;color:#fff;border-radius:12px;padding:8px 14px;font-size:13px;font-weight:800;white-space:nowrap;pointer-events:none;z-index:10;box-shadow:0 4px 18px rgba(0,0,0,0.18)"></div>\n    <svg id="${uid}" class="chart-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="股價線圖" style="cursor:crosshair;touch-action:none">\n      <rect x="0" y="0" width="${W}" height="${H}" rx="14" fill="#ffffff"/>\n      <rect x="${L}" y="${T}" width="${W-L-R}" height="${H-T-B}" fill="transparent"/>\n      <line x1="${L}" y1="${T}" x2="${L}" y2="${H-B}" stroke="#dfe5f0"/>\n      <line x1="${L}" y1="${H-B}" x2="${W-R}" y2="${H-B}" stroke="#dfe5f0"/>\n      <line x1="${L}" y1="${y(max)}" x2="${W-R}" y2="${y(max)}" stroke="#eef2f7"/>\n      <line x1="${L}" y1="${y(mid)}" x2="${W-R}" y2="${y(mid)}" stroke="#eef2f7"/>\n      <line x1="${L}" y1="${y(min)}" x2="${W-R}" y2="${y(min)}" stroke="#eef2f7"/>\n      <text x="8" y="${y(max)+4}" font-size="12" fill="#667085">${fmtNum(max)}</text>\n      <text x="8" y="${y(mid)+4}" font-size="12" fill="#667085">${fmtNum(mid)}</text>\n      <text x="8" y="${y(min)+4}" font-size="12" fill="#667085">${fmtNum(min)}</text>\n      <text x="${L}" y="${H-9}" font-size="12" fill="#667085">${safe(shortDate(points[0].date))}</text>\n      <text x="${W-R-46}" y="${H-9}" font-size="12" fill="#667085">${safe(shortDate(last.date))}</text>\n      <path d="${ma20Path}" fill="none" stroke="#0f9f6e" stroke-width="2.1" opacity="0.72"/>\n      <path d="${ma5Path}"  fill="none" stroke="#e59f18" stroke-width="2.1" opacity="0.78"/>\n      <path d="${closePath}" fill="none" stroke="#3158d4" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>\n      <circle cx="${lastX}" cy="${lastY}" r="4" fill="#3158d4" stroke="#ffffff" stroke-width="2"/>\n      <text x="${Math.max(L, lastX-72)}" y="${Math.max(16, lastY-10)}" font-size="12" font-weight="800" fill="#3158d4">${fmtNum(last.close)}</text>\n      <line id="${uid}_vl" x1="0" y1="${T}" x2="0" y2="${H-B}" stroke="#3158d4" stroke-width="1.2" stroke-dasharray="4 3" opacity="0.55" visibility="hidden"/>\n      <circle id="${uid}_dot" cx="0" cy="0" r="5" fill="#3158d4" stroke="#fff" stroke-width="2.2" visibility="hidden"/>\n    </svg>\n    <script>(function(){\n      var pts=${JSON.stringify(ptData)};\n      var svg=document.getElementById(\'${uid}\');\n      var tip=document.getElementById(\'${uid}_tip\');\n      var vl=document.getElementById(\'${uid}_vl\');\n      var dot=document.getElementById(\'${uid}_dot\');\n      function getIdx(cx){\n        var r=svg.getBoundingClientRect();\n        var svgX=(cx-r.left)*(${W}/r.width);\n        var f=Math.max(0,Math.min(1,(svgX-${L})/(${W-L-R})));\n        return Math.round(f*(pts.length-1));\n      }\n      function fmt(v,d){return v==null?\'\':v.toLocaleString(\'zh-TW\',{maximumFractionDigits:d||2});}\n      function show(i){\n        var p=pts[Math.max(0,Math.min(pts.length-1,i))];\n        var ds=String(p.d||\'\').slice(5);\n        var h=ds+\'&nbsp;&nbsp;收盤&nbsp;<span style="color:#7eb3ff">\'+fmt(p.c)+\'</span>\';\n        if(p.m5)h+=\'&nbsp;&nbsp;MA5&nbsp;<span style="color:#e59f18">\'+fmt(p.m5,1)+\'</span>\';\n        if(p.m20)h+=\'&nbsp;&nbsp;MA20&nbsp;<span style="color:#0f9f6e">\'+fmt(p.m20,1)+\'</span>\';\n        tip.innerHTML=h;\n        tip.style.display=\'block\';\n        vl.setAttribute(\'x1\',p.xi);vl.setAttribute(\'x2\',p.xi);\n        vl.setAttribute(\'visibility\',\'visible\');\n        dot.setAttribute(\'cx\',p.xi);dot.setAttribute(\'cy\',p.yi);\n        dot.setAttribute(\'visibility\',\'visible\');\n      }\n      function hide(){\n        tip.style.display=\'none\';\n        vl.setAttribute(\'visibility\',\'hidden\');\n        dot.setAttribute(\'visibility\',\'hidden\');\n      }\n      svg.addEventListener(\'mousemove\',function(e){show(getIdx(e.clientX));});\n      svg.addEventListener(\'mouseleave\',hide);\n      svg.addEventListener(\'touchmove\',function(e){e.preventDefault();show(getIdx(e.touches[0].clientX));},{passive:false});\n      svg.addEventListener(\'touchend\',hide);\n    }());<\/script>\n    <div class="tooltip-note">滑鼠移動（或手指滑動）可查看每天的股價與均線。線圖不會偷看未來資料。</div>\n  </div>`;\n}\n\nfunction makeVolumeChart(rawPoints) {\n  const points = (rawPoints || [])\n    .filter(p => Number.isFinite(Number(p.volume)))\n    .slice(-45);\n  if (points.length < 2) return \'\';\n\n  const W = 640, H = 140, L = 62, R = 18, T = 12, B = 34;\n  const maxVol = Math.max(...points.map(p => Number(p.volume) || 0)) || 1;\n  const xStep = (W - L - R) / points.length;\n  const barW = Math.max(2, xStep * 0.72);\n\n  function getVolumeColor(p) {\n    if (p.volume_color) return p.volume_color;\n    if (p.volumeColor) return p.volumeColor;\n    const close = Number(p.close);\n    const prevClose = Number(p.prev_close ?? p.prevClose ?? p.open);\n    if (!Number.isFinite(close) || !Number.isFinite(prevClose) || close === prevClose) return \'#9aa8c2\';\n    return close > prevClose ? \'#d64545\' : \'#0f9f6e\';\n  }\n  function getDirection(p) {\n    if (p.volume_direction) return p.volume_direction;\n    const close = Number(p.close);\n    const prevClose = Number(p.prev_close ?? p.prevClose ?? p.open);\n    if (!Number.isFinite(close) || !Number.isFinite(prevClose) || close === prevClose) return \'平盤量\';\n    return close > prevClose ? \'紅量／買盤承接\' : \'綠量／賣壓較強\';\n  }\n\n  const barData = points.map((p, i) => {\n    const vol = Number(p.volume) || 0;\n    const h = Math.max(1, vol / maxVol * (H - T - B));\n    const bx = L + i * xStep + (xStep - barW) / 2;\n    const by = H - B - h;\n    const color = getVolumeColor(p);\n    return { p, vol, bx, by, h, color, dir: getDirection(p) };\n  });\n\n  const bars = barData.map(({ p, bx, by, h, color, dir }) => {\n    const changeText = Number.isFinite(Number(p.change)) ? `，漲跌 ${fmtNum(p.change)}` : \'\';\n    return `<rect x="${bx.toFixed(1)}" y="${by.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="2" fill="${color}" opacity="0.9">\n      <title>${safe(p.date)} ${dir}${changeText}，成交量 ${fmtNum(p.volume,0)}</title>\n    </rect>`;\n  }).join(\'\');\n\n  const last = points[points.length - 1];\n  const redCount   = barData.filter(d => d.color.toLowerCase() === \'#d64545\').length;\n  const greenCount = barData.filter(d => d.color.toLowerCase() === \'#0f9f6e\').length;\n  const flatCount  = points.length - redCount - greenCount;\n  const uid = \'vc_\' + Math.random().toString(36).slice(2, 8);\n\n  const bdJson = JSON.stringify(barData.map(d => ({\n    date: d.p.date,\n    vol:  d.vol,\n    dir:  d.dir,\n    color: d.color,\n    change: Number(d.p.change),\n    bx:   d.bx,\n    by:   d.by,\n    h:    d.h\n  })));\n\n  return `<div class="chart-card" style="position:relative">\n    <div class="chart-title">\n      <span>近 ${points.length} 個交易日成交量／買賣壓（滑鼠/觸控可查詳細）</span>\n      <span class="legend">\n        <span><i class="dot d-buy"></i>紅：收漲量 ${redCount}</span>\n        <span><i class="dot d-sell"></i>綠：收跌量 ${greenCount}</span>\n        <span><i class="dot d-flat"></i>灰：平盤 ${flatCount}</span>\n      </span>\n    </div>\n    <div id="${uid}_tip" style="display:none;position:absolute;top:36px;left:50%;transform:translateX(-50%);background:#1e2a3a;color:#fff;border-radius:12px;padding:7px 13px;font-size:13px;font-weight:800;white-space:nowrap;pointer-events:none;z-index:10;box-shadow:0 4px 18px rgba(0,0,0,0.18)"></div>\n    <svg id="${uid}" class="chart-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="紅綠成交量圖" style="cursor:crosshair;touch-action:none">\n      <rect x="0" y="0" width="${W}" height="${H}" rx="14" fill="#ffffff"/>\n      <line x1="${L}" y1="${H-B}" x2="${W-R}" y2="${H-B}" stroke="#dfe5f0"/>\n      <line x1="${L}" y1="${T}" x2="${W-R}" y2="${T}" stroke="#f2f4f8"/>\n      <text x="8" y="18" font-size="12" fill="#667085">${fmtNum(maxVol,0)}</text>\n      <line x1="${L}" y1="${T+(H-T-B)*0.5}" x2="${W-R}" y2="${T+(H-T-B)*0.5}" stroke="#dde3ef"/>\n      <text x="8" y="${(T+(H-T-B)*0.5+4).toFixed(0)}" font-size="11" fill="#aab0bd">${fmtNum(maxVol/2,0)}</text>\n      ${bars}\n      <text x="${L}" y="${H-9}" font-size="12" fill="#667085">${safe(shortDate(points[0].date))}</text>\n      <text x="${W-R-46}" y="${H-9}" font-size="12" fill="#667085">${safe(shortDate(last.date))}</text>\n      <line id="${uid}_vl" x1="0" y1="${T}" x2="0" y2="${H-B}" stroke="#667085" stroke-width="1.2" stroke-dasharray="4 3" opacity="0.5" visibility="hidden"/>\n      <rect id="${uid}_hl" x="0" y="${T}" width="0" height="${H-T-B}" fill="#3158d4" opacity="0.08" visibility="hidden"/>\n    </svg>\n    <script>(function(){\n      var bd=${bdJson};\n      var svg=document.getElementById(\'${uid}\');\n      var tip=document.getElementById(\'${uid}_tip\');\n      var vl=document.getElementById(\'${uid}_vl\');\n      var hl=document.getElementById(\'${uid}_hl\');\n      var svgW=${W},L=${L},R=${R},T=${T},B=${B},H=${H};\n      var xStep=${xStep.toFixed(4)},barW=${barW.toFixed(4)};\n      function getIdx(cx){\n        var r=svg.getBoundingClientRect();\n        var sx=(cx-r.left)*(svgW/r.width);\n        var f=Math.max(0,Math.min(1,(sx-L)/(svgW-L-R)));\n        return Math.round(f*(bd.length-1));\n      }\n      function fmt(v){if(v==null||isNaN(v))return \'—\';return v.toLocaleString(\'zh-TW\',{maximumFractionDigits:0});}\n      function show(i){\n        var d=bd[Math.max(0,Math.min(bd.length-1,i))];\n        var ds=String(d.date||\'\').slice(5);\n        var pct=Number.isFinite(d.change)&&d.change!==0?\' (\'+( d.change>0?\'+\':\'\')+d.change.toFixed(2)+\')\'  :\'\';\n        var colHex=d.color===\'#d64545\'?\'#ff9090\':d.color===\'#0f9f6e\'?\'#4ecfa0\':\'#c5cbd8\';\n        tip.innerHTML=ds+\'&nbsp;&nbsp;<span style="color:\'+colHex+\'">\'+(d.dir||\'\')+\'</span>&nbsp;&nbsp;成交量&nbsp;<span style="color:#fff">\'+fmt(d.vol)+\'</span>\'+pct;\n        tip.style.display=\'block\';\n        vl.setAttribute(\'x1\',d.bx+barW/2);vl.setAttribute(\'x2\',d.bx+barW/2);\n        vl.setAttribute(\'visibility\',\'visible\');\n        hl.setAttribute(\'x\',d.bx-1);hl.setAttribute(\'width\',barW+2);\n        hl.setAttribute(\'visibility\',\'visible\');\n      }\n      function hide(){\n        tip.style.display=\'none\';\n        vl.setAttribute(\'visibility\',\'hidden\');\n        hl.setAttribute(\'visibility\',\'hidden\');\n      }\n      svg.addEventListener(\'mousemove\',function(e){show(getIdx(e.clientX));});\n      svg.addEventListener(\'mouseleave\',hide);\n      svg.addEventListener(\'touchmove\',function(e){e.preventDefault();show(getIdx(e.touches[0].clientX));},{passive:false});\n      svg.addEventListener(\'touchend\',hide);\n    }());<\/script>\n    <div class="tooltip-note">滑鼠移動（或手指滑動）可查看日期、買賣壓方向與成交量。紅綠量由後端逐日計算。</div>\n  </div>`;\n}\n\n\nfunction decisionClass(action=\'\') {\n  if (action.includes(\'加碼\') || action.includes(\'低接\') || action.includes(\'續抱\')) return \'buy\';\n  if (action.includes(\'減碼\') || action.includes(\'停損\') || action.includes(\'避開\') || action.includes(\'暫不買\')) return \'sell\';\n  return \'hold\';\n}\nfunction makeDecisionBox(s) {\n  const d = (s.metrics || {}).trade_decision || {};\n  if (!d.action) return \'\';\n  const sig = (d.signals || []).slice(0,4).map(x => `<li>${safe(x)}</li>`).join(\'\') || \'<li>目前沒有明顯偏多訊號</li>\';\n  const risk = (d.risks || []).slice(0,4).map(x => `<li>${safe(x)}</li>`).join(\'\') || \'<li>目前沒有明顯重大風險訊號</li>\';\n  return `<section class="decision-box">\n    <div class="decision-top">\n      <div>\n        <div class="decision-title">技術面操作決策（${safe(s.actual_date)}）｜如果只看技術線型，我會怎麼做</div>\n        <div class="decision-action ${decisionClass(d.action)}">${safe(d.action)}</div>\n      </div>\n      <span class="decision-tag">${safe(d.stance)}｜信心 ${safe(d.confidence)}｜分數 ${safe(d.score)}</span>\n    </div>\n    <p class="decision-text">${safe(d.summary)}${d.strategy ? \' \' + safe(d.strategy) : \'\'}</p>\n    <div class="decision-grid">\n      <div><b>理想觀察／進場區</b><span>${safe(d.entry_zone)}</span></div>\n      <div><b>技術停損參考</b><span>${safe(d.stop_loss)}</span></div>\n      <div><b>壓力／停利觀察</b><span>${safe(d.take_profit)}</span></div>\n    </div>\n    <div class="signal-wrap">\n      <div class="signal-card"><b>支持操作的訊號</b><ul>${sig}</ul></div>\n      <div class="signal-card"><b>需要小心的風險</b><ul>${risk}</ul></div>\n    </div>\n  </section>`;\n}\n\nasync function loadData(force=false) {\n  const qdate = dateInput.value || twDateString();\n  updateUrl(qdate);\n  loading();\n  meta.innerHTML = `<span class="pill">查詢日期：${safe(qdate)}</span><span class="pill">狀態：抓取中</span>`;\n  try {\n    const res = await fetch(`/api/analyze?date=${encodeURIComponent(qdate)}&refresh=${force ? \'1\':\'0\'}`, {cache:\'no-store\'});\n    const data = await res.json();\n    if (!res.ok || data.error) throw new Error(data.error || \'讀取失敗\');\n    render(data);\n  } catch (err) {\n    content.innerHTML = `<div class="error" style="grid-column:1/-1"><b>讀取失敗</b><br>${safe(err.message)}<br><br>請確認網路連線，或稍後按「重新抓取」。</div>`;\n    meta.innerHTML = `<span class="pill">查詢日期：${safe(qdate)}</span><span class="pill">狀態：失敗</span>`;\n  }\n}\nfunction render(data) {\n  dateInput.value = data.query_date;\n  meta.innerHTML = `<span class="pill">查詢日期：${safe(data.query_date)}</span><span class="pill">最後更新：${safe(data.updated_at)}</span><span class="pill">${safe(data.note)}</span>`;\n  content.innerHTML = data.stocks.map(renderCard).join(\'\');\n}\nfunction renderCard(s) {\n  if (s.status !== \'ok\') {\n    return `<article class="card"><div class="card-head"><div><h2 class="name">${safe(s.name)}</h2><div class="symbol">${safe(s.symbol)}</div></div></div><div class="error">${safe(s.message || \'抓不到資料\')}<br><span class="small">資料來源：${safe(s.source || \'無\')}</span></div></article>`;\n  }\n  const m = s.metrics || {};\n  const f = s.formatted || {};\n  const dateNotice = s.is_exact_date ? \'\' : `<p class="small">你選的日期沒有交易資料，已自動顯示最近交易日：<b>${safe(s.actual_date)}</b></p>`;\n  const newsItems = (s.news || []).slice(0,4).map(n => `<li><a href="${safe(n.link)}" target="_blank" rel="noopener">${safe(n.title)}</a></li>`).join(\'\') || \'<li class="small">目前沒有抓到新聞，可能是網路或 RSS 暫時無回應。</li>\';\n  const reasons = (m.reasons || []).map(r => `<li>${safe(r)}</li>`).join(\'\');\n  const charts = `<div class="chart-area">${makePriceChart(s.chart_data)}${makeVolumeChart(s.chart_data)}</div>`;\n  return `<article class="card">\n    <div class="card-head">\n      <div><h2 class="name">${safe(s.name)}</h2><div class="symbol">${safe(s.symbol)}｜分析交易日 ${safe(s.actual_date)}</div></div>\n      <span class="badge ${badgeClass(m.trend)}">${safe(m.trend)}</span>\n    </div>\n    ${dateNotice}\n    <div class="price-row"><div class="price">${safe(f.close)}</div><div class="change ${moneyClass(m.change_pct)}">${safe(f.change_pct)}（${safe(f.change)}）</div></div>\n    <div class="small">資料來源：${safe(s.source)}｜新聞：${safe(s.news_source)}</div>\n    ${makeDecisionBox(s)}\n    ${charts}\n    <div class="kv">\n      <div><b>開高低</b><span>${safe(f.open)} / ${safe(f.high)} / ${safe(f.low)}</span></div>\n      <div><b>成交量</b><span>${safe(f.volume)}</span></div>\n      <div><b>RSI</b><span>${safe(f.rsi14)}</span></div>\n      <div><b>MA5 / MA20</b><span>${safe(f.ma5)} / ${safe(f.ma20)}</span></div>\n      <div><b>MA60</b><span>${safe(f.ma60)}</span></div>\n      <div><b>支撐 / 壓力</b><span>${safe(f.support)} / ${safe(f.resistance)}</span></div>\n    </div>\n    <h3>今天為什麼這樣走？</h3><p>${safe(s.explanation.why)}</p><ul>${reasons}</ul>\n    <h3>未來 1～5 個交易日觀察</h3><p>${safe(s.explanation.future)}</p><p>${safe(s.explanation.observe)}</p>\n    <h3>一般操作提醒</h3><p>${safe(m.advice)}</p>\n    <h3>新聞重點</h3><ul class="news-list">${newsItems}</ul>\n  </article>`;\n}\n\nviewBtn.addEventListener(\'click\', () => loadData(false));\nrefreshBtn.addEventListener(\'click\', () => loadData(true));\nlatestBtn.addEventListener(\'click\', () => { dateInput.value = twDateString(); loadData(false); });\ndateInput.addEventListener(\'keydown\', e => { if (e.key === \'Enter\') loadData(false); });\n\ndateInput.max = twDateString();\ndateInput.value = getQueryDate();\nloadData(false);\n</script>\n</body>\n</html>\n'

TW_TZ = timezone(timedelta(hours=8))
APP_VERSION = "v2026-05-01-LIVE-FIX-5"

STOCKS = {
    "2330": {
        "name": "台積電",
        "yahoo": "2330.TW",
        "keywords": "台積電 2330 股價 外資 AI 半導體 法說會",
        "focus": ["AI 需求", "先進製程", "外資買賣超", "美股半導體", "大盤權值影響"],
    },
    "2308": {
        "name": "台達電",
        "yahoo": "2308.TW",
        "keywords": "台達電 2308 股價 AI 伺服器 電源 外資 資料中心",
        "focus": ["AI 伺服器電源", "資料中心", "電源管理", "外資買賣超", "估值變化"],
    },
    "2303": {
        "name": "聯電",
        "yahoo": "2303.TW",
        "keywords": "聯電 2303 股價 晶圓代工 成熟製程 外資 法說會",
        "focus": ["成熟製程", "晶圓代工報價", "車用與工業需求", "法說展望", "股息殖利率"],
    },
    "0050": {
        "name": "元大台灣50",
        "yahoo": "0050.TW",
        "keywords": "0050 元大台灣50 台股 大盤 ETF 台積電 外資",
        "focus": ["台股大盤", "台積電權重", "外資動向", "ETF 折溢價", "長期配置"],
    },
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/125.0 Safari/537.36",
    "Accept": "application/json,text/xml,application/xml,text/html;q=0.9,*/*;q=0.8",
}


def tw_today() -> date:
    return datetime.now(TW_TZ).date()


def tw_now() -> datetime:
    return datetime.now(TW_TZ)


def after_twse_update_time(now: Optional[datetime] = None) -> bool:
    """台股收盤資料通常在收盤後陸續更新；收盤 13:30，Yahoo/TWSE 約 15:00 前會更新。"""
    now = now or tw_now()
    return (now.hour, now.minute) >= (15, 0)


def is_current_fetch_window(target: date) -> bool:
    """查詢今天或本月資料時，快取要縮短，避免 18:00 後仍吃到舊資料。"""
    today = tw_today()
    return target >= today - timedelta(days=3)


def dynamic_price_cache_age(target: date) -> int:
    # 18:00 後查最近日期：最多只信 60 秒快取，讓最新收盤價能很快更新。
    # 其他時間或歷史日期：保留快取，避免過度請求資料來源。
    if is_current_fetch_window(target) and after_twse_update_time():
        return 60
    if is_current_fetch_window(target):
        return 5 * 60
    return 60 * 60 * 6


def delete_cache_by_prefix(prefix: str) -> None:
    try:
        for f in CACHE_DIR.glob(prefix + "*"):
            try:
                f.unlink()
            except Exception:
                pass
    except Exception:
        pass


def parse_date(value: str | None) -> date:
    if not value:
        return tw_today()
    value = value.strip().replace("/", "-")
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return tw_today()


def to_unix(d: date) -> int:
    # Yahoo chart 用 Unix timestamp；用台北時間午夜，避免日期偏移。
    return int(datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=TW_TZ).timestamp())


def http_get(url: str, timeout: int = 12) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def cache_path(key: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", key)
    return CACHE_DIR / safe


def read_cache(key: str, max_age_seconds: int) -> Optional[Any]:
    p = cache_path(key)
    if not p.exists():
        return None
    if time.time() - p.stat().st_mtime > max_age_seconds:
        return None
    try:
        return json.loads(p.read_text("utf-8"))
    except Exception:
        return None


def write_cache(key: str, data: Any) -> None:
    try:
        cache_path(key).write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    except Exception:
        pass


def clean_number(x: Any) -> Optional[float]:
    if x is None:
        return None
    if isinstance(x, (int, float)):
        if isinstance(x, float) and math.isnan(x):
            return None
        return float(x)
    s = str(x).strip().replace(",", "")
    s = s.replace("+", "").replace("X", "").replace("x", "")
    if s in ("", "--", "-", "NaN", "nan"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def fmt_price(v: Optional[float]) -> str:
    if v is None:
        return "—"
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def fmt_pct(v: Optional[float]) -> str:
    if v is None:
        return "—"
    sign = "+" if v > 0 else ""
    return f"{sign}{v:.2f}%"


def fetch_yahoo_history(yahoo_symbol: str, target: date, force_refresh: bool = False) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """回傳 target 之前約 220 天的日 K。"""
    start = target - timedelta(days=260)
    end = target + timedelta(days=2)
    key = f"yahoo_{yahoo_symbol}_{start.isoformat()}_{end.isoformat()}.json"
    cached = None if force_refresh else read_cache(key, dynamic_price_cache_age(target))
    if cached is not None:
        return cached, "Yahoo Finance Chart API（快取）"

    encoded = urllib.parse.quote(yahoo_symbol)
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}"
        f"?period1={to_unix(start)}&period2={to_unix(end)}"
        f"&interval=1d&events=history&includeAdjustedClose=true"
    )
    try:
        raw = http_get(url)
        data = json.loads(raw.decode("utf-8"))
        result = data.get("chart", {}).get("result") or []
        if not result:
            return [], None
        item = result[0]
        timestamps = item.get("timestamp") or []
        quote = (item.get("indicators", {}).get("quote") or [{}])[0]
        adj = (item.get("indicators", {}).get("adjclose") or [{}])[0]

        rows: List[Dict[str, Any]] = []
        for i, ts in enumerate(timestamps):
            dt = datetime.fromtimestamp(int(ts), tz=TW_TZ).date()
            close = clean_number((quote.get("close") or [None])[i] if i < len(quote.get("close") or []) else None)
            if close is None:
                continue
            open_ = clean_number((quote.get("open") or [None])[i] if i < len(quote.get("open") or []) else None)
            high = clean_number((quote.get("high") or [None])[i] if i < len(quote.get("high") or []) else None)
            low = clean_number((quote.get("low") or [None])[i] if i < len(quote.get("low") or []) else None)
            volume = clean_number((quote.get("volume") or [None])[i] if i < len(quote.get("volume") or []) else None)
            adj_close = clean_number((adj.get("adjclose") or [None])[i] if i < len(adj.get("adjclose") or []) else None)
            rows.append({
                "date": dt.isoformat(),
                "open": open_,
                "high": high,
                "low": low,
                "close": close,
                "adj_close": adj_close,
                "volume": int(volume or 0),
                "source": "Yahoo Finance",
            })
        rows.sort(key=lambda r: r["date"])
        if rows:
            write_cache(key, rows)
        return rows, "Yahoo Finance Chart API"
    except Exception:
        return [], None


def roc_to_date(s: str) -> Optional[str]:
    # TWSE 日期常見格式：115/04/29
    try:
        parts = s.strip().split("/")
        if len(parts) != 3:
            return None
        year = int(parts[0]) + 1911
        month = int(parts[1])
        day = int(parts[2])
        return date(year, month, day).isoformat()
    except Exception:
        return None


def iter_months_back(target: date, months: int = 10) -> List[date]:
    out = []
    y, m = target.year, target.month
    for _ in range(months):
        out.append(date(y, m, 1))
        m -= 1
        if m == 0:
            y -= 1
            m = 12
    out.reverse()
    return out


def fetch_twse_month(symbol: str, month_start: date, target: Optional[date] = None, force_refresh: bool = False) -> List[Dict[str, Any]]:
    ymd = month_start.strftime("%Y%m%d")
    key = f"twse_{symbol}_{ymd}.json"
    cache_target = target or month_start
    refresh_this_month = False
    if force_refresh and target is not None:
        this_month = date(target.year, target.month, 1)
        prev_y, prev_m = target.year, target.month - 1
        if prev_m == 0:
            prev_y -= 1
            prev_m = 12
        prev_month = date(prev_y, prev_m, 1)
        refresh_this_month = month_start in (this_month, prev_month)
    cached = None if refresh_this_month else read_cache(key, dynamic_price_cache_age(cache_target))
    if cached is not None:
        return cached

    urls = [
        f"https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY?date={ymd}&stockNo={symbol}&response=json",
        f"https://www.twse.com.tw/exchangeReport/STOCK_DAY?response=json&date={ymd}&stockNo={symbol}",
    ]
    for url in urls:
        try:
            raw = http_get(url)
            data = json.loads(raw.decode("utf-8"))
            status = str(data.get("stat", ""))
            if "OK" not in status and "ok" not in status.lower():
                continue
            rows = []
            for item in data.get("data", []):
                if len(item) < 7:
                    continue
                d = roc_to_date(item[0])
                if not d:
                    continue
                rows.append({
                    "date": d,
                    "open": clean_number(item[3]),
                    "high": clean_number(item[4]),
                    "low": clean_number(item[5]),
                    "close": clean_number(item[6]),
                    "adj_close": clean_number(item[6]),
                    "volume": int(clean_number(item[1]) or 0),
                    "source": "TWSE",
                })
            if rows:
                write_cache(key, rows)
                return rows
        except Exception:
            continue
    return []


def fetch_twse_history(symbol: str, target: date, force_refresh: bool = False) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    all_rows: Dict[str, Dict[str, Any]] = {}
    for m in iter_months_back(target, 10):
        for r in fetch_twse_month(symbol, m, target=target, force_refresh=force_refresh):
            all_rows[r["date"]] = r
    rows = list(all_rows.values())
    rows.sort(key=lambda r: r["date"])
    return rows, "TWSE 官方 STOCK_DAY" if rows else None


def fetch_finmind_history(symbol: str, target: date, force_refresh: bool = False) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """FinMind 備援：用於 Yahoo 延遲、TWSE 月資料暫時沒有更新時，補足最新交易日。
    不需要額外套件，也不需要 token；若來源暫時限制或連線失敗，會安靜略過。
    """
    start = target - timedelta(days=260)
    end = target + timedelta(days=1)
    key = f"finmind_{symbol}_{start.isoformat()}_{end.isoformat()}.json"
    cached = None if force_refresh else read_cache(key, dynamic_price_cache_age(target))
    if cached is not None:
        return cached, "FinMind TaiwanStockPrice（快取）"

    url = "https://api.finmindtrade.com/api/v4/data?" + urllib.parse.urlencode({
        "dataset": "TaiwanStockPrice",
        "data_id": symbol,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
    })
    try:
        raw = http_get(url, timeout=12)
        data = json.loads(raw.decode("utf-8"))
        items = data.get("data") or []
        rows: List[Dict[str, Any]] = []
        for item in items:
            d = str(item.get("date") or "").strip()
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", d):
                continue
            close = clean_number(item.get("close"))
            if close is None:
                continue
            rows.append({
                "date": d,
                "open": clean_number(item.get("open")),
                "high": clean_number(item.get("max")),
                "low": clean_number(item.get("min")),
                "close": close,
                "adj_close": close,
                "volume": int(clean_number(item.get("Trading_Volume")) or 0),
                "source": "FinMind",
            })
        rows.sort(key=lambda r: r["date"])
        if rows:
            write_cache(key, rows)
            return rows, "FinMind TaiwanStockPrice"
    except Exception:
        pass
    return [], None



def fetch_yahoo_quote_latest(yahoo_symbol: str, target: date, force_refresh: bool = False) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """Yahoo 即時 quote 備援：有時 chart 日K晚一天，但 quote 已經有最新收盤。"""
    key = f"yahoo_quote_{yahoo_symbol}_{target.isoformat()}.json"
    cached = None if force_refresh else read_cache(key, dynamic_price_cache_age(target))
    if cached is not None:
        return cached, "Yahoo Finance Quote（快取）"

    url = "https://query1.finance.yahoo.com/v7/finance/quote?" + urllib.parse.urlencode({"symbols": yahoo_symbol})
    try:
        raw = http_get(url, timeout=10)
        data = json.loads(raw.decode("utf-8"))
        result = ((data.get("quoteResponse") or {}).get("result") or [])
        if not result:
            return [], None
        q = result[0]
        ts = q.get("regularMarketTime") or q.get("postMarketTime") or q.get("preMarketTime")
        if not ts:
            return [], None
        d = datetime.fromtimestamp(int(ts), tz=TW_TZ).date()
        # 只接受 target 之前且沒有太舊的 quote，避免休市很久時誤判。
        if d > target or d < target - timedelta(days=10):
            return [], None
        close = clean_number(q.get("regularMarketPrice"))
        if close is None:
            return [], None
        row = {
            "date": d.isoformat(),
            "open": clean_number(q.get("regularMarketOpen")),
            "high": clean_number(q.get("regularMarketDayHigh")),
            "low": clean_number(q.get("regularMarketDayLow")),
            "close": close,
            "adj_close": close,
            "volume": int(clean_number(q.get("regularMarketVolume")) or 0),
            "source": "Yahoo Quote",
        }
        rows = [row]
        write_cache(key, rows)
        return rows, "Yahoo Finance Quote"
    except Exception:
        return [], None


def fetch_twse_mi_index_daily(symbol: str, target: date, force_refresh: bool = False) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """TWSE 每日收盤全市場資料。這是用來補「個股月資料/ Yahoo 還沒更新」的最後防線。"""
    key = f"twse_mi_index_{target.isoformat()}.json"
    cached = None if force_refresh else read_cache(key, dynamic_price_cache_age(target))
    if cached is not None:
        # cache 是整個市場 dict，取出 symbol
        row = cached.get(symbol) if isinstance(cached, dict) else None
        return ([row] if row else []), "TWSE MI_INDEX（快取）" if row else None

    ymd = target.strftime("%Y%m%d")
    urls = [
        f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={ymd}&type=ALLBUT0999&response=json",
        f"https://www.twse.com.tw/exchangeReport/MI_INDEX?response=json&date={ymd}&type=ALLBUT0999",
    ]

    def build_from_fields(fields: List[str], data_rows: List[List[Any]]) -> Dict[str, Dict[str, Any]]:
        out: Dict[str, Dict[str, Any]] = {}
        if not fields or not data_rows:
            return out
        def idx(names: List[str]) -> Optional[int]:
            for name in names:
                if name in fields:
                    return fields.index(name)
            return None
        i_code = idx(["證券代號", "有價證券代號"])
        i_name = idx(["證券名稱", "有價證券名稱"])
        i_vol = idx(["成交股數", "成交股數(股)", "成交量"])
        i_open = idx(["開盤價"])
        i_high = idx(["最高價"])
        i_low = idx(["最低價"])
        i_close = idx(["收盤價"])
        if i_code is None or i_close is None:
            return out
        for item in data_rows:
            if len(item) <= max(i_code, i_close):
                continue
            code = str(item[i_code]).strip()
            close = clean_number(item[i_close])
            if not code or close is None:
                continue
            out[code] = {
                "date": target.isoformat(),
                "open": clean_number(item[i_open]) if i_open is not None and len(item) > i_open else None,
                "high": clean_number(item[i_high]) if i_high is not None and len(item) > i_high else None,
                "low": clean_number(item[i_low]) if i_low is not None and len(item) > i_low else None,
                "close": close,
                "adj_close": close,
                "volume": int(clean_number(item[i_vol]) or 0) if i_vol is not None and len(item) > i_vol else 0,
                "source": "TWSE MI_INDEX",
            }
        return out

    for url in urls:
        try:
            raw = http_get(url, timeout=12)
            data = json.loads(raw.decode("utf-8"))
            status = str(data.get("stat", ""))
            if status and ("OK" not in status and "ok" not in status.lower()):
                continue
            market_rows: Dict[str, Dict[str, Any]] = {}
            # 新版 rwd 常見 tables 結構
            for table in data.get("tables", []) or []:
                fields = table.get("fields") or []
                rows0 = table.get("data") or []
                market_rows.update(build_from_fields(fields, rows0))
            # 舊版常見 fields9/data9 結構
            for k, v in list(data.items()):
                if k.startswith("fields"):
                    suffix = k.replace("fields", "")
                    rows0 = data.get("data" + suffix) or []
                    market_rows.update(build_from_fields(v or [], rows0))
            if market_rows:
                write_cache(key, market_rows)
                row = market_rows.get(symbol)
                return ([row] if row else []), "TWSE MI_INDEX" if row else None
        except Exception:
            continue
    return [], None

def latest_date_of(rows: List[Dict[str, Any]]) -> str:
    return rows[-1].get("date", "無") if rows else "無"


def merge_price_rows(primary: List[Dict[str, Any]], backup: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """合併 Yahoo 與 TWSE。TWSE 官方資料優先補最新交易日，避免 Yahoo 延遲造成只停在前一天。"""
    merged: Dict[str, Dict[str, Any]] = {}
    for r in primary:
        d = r.get("date")
        if d:
            merged[d] = r
    for r in backup:
        d = r.get("date")
        if d:
            # TWSE 是官方收盤資料，若同一天兩邊都有，使用 TWSE 覆蓋。
            merged[d] = r
    rows = list(merged.values())
    rows.sort(key=lambda r: r.get("date", ""))
    return rows


def fetch_history(symbol: str, target: date, force_refresh: bool = False) -> Tuple[List[Dict[str, Any]], str, str]:
    cfg = STOCKS[symbol]

    # 18:00 後或使用者按「重新抓取」時，不吃舊快取，確保能抓到最新收盤資料。
    auto_refresh = force_refresh or (is_current_fetch_window(target) and after_twse_update_time())

    # 來源順序：Yahoo 日K → Yahoo Quote → FinMind → TWSE STOCK_DAY → TWSE MI_INDEX。
    # 最後的 TWSE MI_INDEX 是「指定日期的全市場收盤資料」，最適合補 4/30 這種最新交易日。
    yahoo_rows, yahoo_src = fetch_yahoo_history(cfg["yahoo"], target, force_refresh=auto_refresh)
    yquote_rows, yquote_src = fetch_yahoo_quote_latest(cfg["yahoo"], target, force_refresh=auto_refresh)
    finmind_rows, finmind_src = fetch_finmind_history(symbol, target, force_refresh=auto_refresh)
    twse_rows, twse_src = fetch_twse_history(symbol, target, force_refresh=auto_refresh)
    mi_rows, mi_src = fetch_twse_mi_index_daily(symbol, target, force_refresh=auto_refresh)

    rows: List[Dict[str, Any]] = []
    for src_rows in (yahoo_rows, yquote_rows, finmind_rows, twse_rows, mi_rows):
        if src_rows:
            rows = merge_price_rows(rows, src_rows)

    if rows:
        parts = []
        if yahoo_rows:
            parts.append(f"Yahoo日K最新{latest_date_of(yahoo_rows)}")
        if yquote_rows:
            parts.append(f"Yahoo即時報價最新{latest_date_of(yquote_rows)}")
        if finmind_rows:
            parts.append(f"FinMind最新{latest_date_of(finmind_rows)}")
        if twse_rows:
            parts.append(f"TWSE月資料最新{latest_date_of(twse_rows)}")
        if mi_rows:
            parts.append(f"TWSE全市場日收盤最新{latest_date_of(mi_rows)}")
        return rows, " + ".join(parts) + f"（實際採用最新 {latest_date_of(rows)}）", "ok"

    return [], "無", "price_fetch_failed"

def simple_ma(values: List[float], n: int) -> Optional[float]:
    if len(values) < n:
        return None
    return sum(values[-n:]) / n


def rsi(values: List[float], period: int = 14) -> Optional[float]:
    if len(values) <= period:
        return None
    changes = [values[i] - values[i - 1] for i in range(1, len(values))]
    recent = changes[-period:]
    gains = sum(max(c, 0) for c in recent) / period
    losses = sum(abs(min(c, 0)) for c in recent) / period
    if losses == 0:
        return 100.0
    rs = gains / losses
    return 100 - (100 / (1 + rs))


def ema(values: List[float], period: int) -> Optional[float]:
    if len(values) < period:
        return None
    k = 2 / (period + 1)
    e = sum(values[:period]) / period
    for v in values[period:]:
        e = v * k + e * (1 - k)
    return e


def macd(values: List[float]) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    if len(values) < 35:
        return None, None, None
    macd_series = []
    for i in range(26, len(values) + 1):
        sub = values[:i]
        e12 = ema(sub, 12)
        e26 = ema(sub, 26)
        if e12 is not None and e26 is not None:
            macd_series.append(e12 - e26)
    if not macd_series:
        return None, None, None
    m = macd_series[-1]
    sig = ema(macd_series, 9)
    hist = m - sig if sig is not None else None
    return m, sig, hist


def pick_target_row(rows: List[Dict[str, Any]], target: date) -> Tuple[Optional[int], Optional[str]]:
    target_s = target.isoformat()
    candidates = [i for i, r in enumerate(rows) if r.get("date", "") <= target_s and r.get("close") is not None]
    if not candidates:
        return None, None
    idx = candidates[-1]
    return idx, rows[idx]["date"]



def build_metrics(rows_until_target: List[Dict[str, Any]]) -> Dict[str, Any]:
    row = rows_until_target[-1]
    prev = rows_until_target[-2] if len(rows_until_target) >= 2 else None
    closes = [float(r["close"]) for r in rows_until_target if r.get("close") is not None]
    volumes = [int(r.get("volume") or 0) for r in rows_until_target]

    close = row.get("close")
    prev_close = prev.get("close") if prev else None
    change = close - prev_close if close is not None and prev_close is not None else None
    pct = change / prev_close * 100 if change is not None and prev_close else None

    ma5 = simple_ma(closes, 5)
    ma20 = simple_ma(closes, 20)
    ma60 = simple_ma(closes, 60)
    rsi14 = rsi(closes, 14)
    macd_v, macd_signal, macd_hist = macd(closes)
    vol = int(row.get("volume") or 0)
    vol5 = simple_ma([float(v) for v in volumes], 5)
    vol20 = simple_ma([float(v) for v in volumes], 20)

    lows = [clean_number(r.get("low")) for r in rows_until_target[-20:] if clean_number(r.get("low")) is not None]
    highs = [clean_number(r.get("high")) for r in rows_until_target[-20:] if clean_number(r.get("high")) is not None]
    support = min(lows) if lows else None
    resistance = max(highs) if highs else None

    score = 0
    reasons = []
    if pct is not None:
        if pct >= 1.5:
            score += 2
            reasons.append("今日漲幅明顯，買盤力道較強")
        elif pct > 0:
            score += 1
            reasons.append("今日收紅，短線情緒偏正向")
        elif pct <= -1.5:
            score -= 2
            reasons.append("今日跌幅較明顯，賣壓增加")
        elif pct < 0:
            score -= 1
            reasons.append("今日收黑，短線偏弱整理")
        else:
            reasons.append("今日收盤幾乎持平，市場方向暫不明確")

    if ma20 is not None and close is not None:
        if close > ma20:
            score += 1
            reasons.append("收盤價在月線之上，趨勢尚未明顯轉弱")
        else:
            score -= 1
            reasons.append("收盤價在月線之下，短線較偏保守")

    if ma5 is not None and ma20 is not None:
        if ma5 > ma20:
            score += 1
            reasons.append("5 日線高於 20 日線，短線結構較偏多")
        else:
            score -= 1
            reasons.append("5 日線低於 20 日線，反彈仍需確認")

    if vol20 is not None and vol > 0:
        if vol > vol20 * 1.3 and pct is not None and pct > 0:
            score += 1
            reasons.append("上漲時量能放大，代表有資金承接")
        elif vol > vol20 * 1.3 and pct is not None and pct < 0:
            score -= 1
            reasons.append("下跌時量能放大，代表賣壓需要留意")
        elif vol < vol20 * 0.75:
            reasons.append("成交量偏低，代表市場仍在觀望")

    if rsi14 is not None:
        if rsi14 >= 70:
            score -= 1
            reasons.append("RSI 偏高，短線追價風險較高")
        elif rsi14 <= 30:
            score += 1
            reasons.append("RSI 偏低，可能接近短線超賣區")

    if macd_hist is not None:
        if macd_hist > 0:
            score += 1
            reasons.append("MACD 柱狀體偏正，動能尚可")
        elif macd_hist < 0:
            score -= 1
            reasons.append("MACD 柱狀體偏負，動能仍偏弱")

    if score >= 3:
        trend = "偏多"
        advice = "可續抱觀察；若還沒進場，不建議追高，等回測支撐或量縮整理再分批。"
    elif score <= -3:
        trend = "偏空"
        advice = "以觀望或降低部位為主；若已持有，建議設定支撐跌破後的停損／減碼點。"
    else:
        trend = "震盪觀望"
        advice = "訊號尚未明確，適合等突破壓力或回測支撐後再決定，不要只因單日漲跌就衝動操作。"

    return {
        "change": change,
        "change_pct": pct,
        "ma5": ma5,
        "ma20": ma20,
        "ma60": ma60,
        "rsi14": rsi14,
        "macd": macd_v,
        "macd_signal": macd_signal,
        "macd_hist": macd_hist,
        "vol5": vol5,
        "vol20": vol20,
        "support": support,
        "resistance": resistance,
        "trend": trend,
        "score": score,
        "reasons": reasons[:7],
        "advice": advice,
    }



def build_trade_decision(rows_until_target: List[Dict[str, Any]], metrics: Dict[str, Any]) -> Dict[str, Any]:
    """依技術面產生「我會怎麼做」的操作策略。

    判斷邏輯刻意保守：先看趨勢，再看動能與風險。
    - 趨勢：收盤價相對 MA5/MA20/MA60、MA5 是否高於 MA20
    - 動能：MACD 柱狀體、RSI 區間
    - 量能：放量上漲或放量下跌
    - 風險：距離壓力太近不追、跌破支撐要停損或減碼
    """
    row = rows_until_target[-1]
    close = clean_number(row.get("close"))
    high = clean_number(row.get("high"))
    low = clean_number(row.get("low"))
    pct = metrics.get("change_pct")
    ma5 = metrics.get("ma5")
    ma20 = metrics.get("ma20")
    ma60 = metrics.get("ma60")
    rsi14 = metrics.get("rsi14")
    macd_hist = metrics.get("macd_hist")
    vol20 = metrics.get("vol20")
    support = metrics.get("support")
    resistance = metrics.get("resistance")
    vol = int(row.get("volume") or 0)

    score = 0
    signals: List[str] = []
    risks: List[str] = []

    if close is None:
        return {
            "action": "資料不足",
            "stance": "觀望",
            "score": 0,
            "confidence": "低",
            "summary": "缺少收盤價，暫時不做操作判斷。",
            "strategy": "不操作，等資料完整後再判斷。",
            "entry_zone": "—",
            "stop_loss": "—",
            "take_profit": "—",
            "signals": [],
            "risks": ["資料不足"],
        }

    # 趨勢分數
    if ma20 is not None:
        if close > ma20:
            score += 2
            signals.append("收盤站上 MA20，短線趨勢仍有支撐")
        else:
            score -= 2
            risks.append("收盤跌破 MA20，短線偏弱")
    if ma60 is not None:
        if close > ma60:
            score += 1
            signals.append("收盤仍在 MA60 之上，中期趨勢尚未破壞")
        else:
            score -= 1
            risks.append("收盤在 MA60 之下，中期結構偏保守")
    if ma5 is not None and ma20 is not None:
        if ma5 > ma20:
            score += 1
            signals.append("MA5 高於 MA20，短線排列偏多")
        else:
            score -= 1
            risks.append("MA5 低於 MA20，短線反彈還不夠強")

    # 今日 K 與量能
    if pct is not None:
        if pct >= 1.5:
            score += 1
            signals.append("今日漲幅明顯，買盤較積極")
        elif pct <= -1.5:
            score -= 1
            risks.append("今日跌幅明顯，賣壓較重")
        elif pct > 0:
            score += 0.5
            signals.append("今日收紅，情緒略偏正向")
        elif pct < 0:
            score -= 0.5
            risks.append("今日收黑，短線稍弱")

    if vol20 is not None and vol20 > 0:
        if vol > vol20 * 1.25 and pct is not None and pct > 0:
            score += 1
            signals.append("上漲搭配放量，代表承接力道較明顯")
        elif vol > vol20 * 1.25 and pct is not None and pct < 0:
            score -= 1.5
            risks.append("下跌搭配放量，代表賣壓放大")
        elif vol < vol20 * 0.75:
            risks.append("量能偏低，突破或反彈的可信度較不足")

    # 動能
    if macd_hist is not None:
        if macd_hist > 0:
            score += 1
            signals.append("MACD 柱狀體為正，動能偏多")
        else:
            score -= 1
            risks.append("MACD 柱狀體為負，動能偏弱")
    if rsi14 is not None:
        if rsi14 >= 75:
            score -= 2
            risks.append("RSI 高於 75，短線過熱，不適合追價")
        elif rsi14 >= 65:
            score -= 0.5
            risks.append("RSI 偏高，追高風險增加")
        elif rsi14 <= 25:
            score += 1
            signals.append("RSI 低於 25，可能接近短線超賣區")
        elif rsi14 <= 35:
            score += 0.5
            signals.append("RSI 偏低，若止跌可留意反彈")

    # 價位距離：接近壓力不追，接近支撐才考慮低接
    near_resistance = False
    near_support = False
    if resistance and resistance > 0:
        dist_res = (resistance - close) / close * 100
        if 0 <= dist_res <= 2.0:
            near_resistance = True
            score -= 1
            risks.append("價格距離近 20 日壓力很近，追價空間有限")
    if support and support > 0:
        dist_sup = (close - support) / close * 100
        if 0 <= dist_sup <= 3.0:
            near_support = True
            signals.append("價格接近近 20 日支撐，較適合觀察低接而不是追高")

    # 依分數和風險轉成操作
    if score >= 4 and not near_resistance:
        action = "續抱／可小量加碼"
        stance = "偏多操作"
        strategy = "已持有可續抱；若還沒持有，只能小量試單，不建議一次重倉。"
    elif score >= 2:
        action = "續抱，不追高"
        stance = "偏多但保守"
        strategy = "技術面偏多，但進場點不一定漂亮；比較適合等回測 MA5、MA20 或支撐區再分批。"
    elif score >= 0 and near_support:
        action = "觀察低接"
        stance = "中性偏多"
        strategy = "可以先觀察支撐有沒有守住；若隔日量縮止跌或重新收紅，才考慮小量分批。"
    elif score > -2:
        action = "觀望"
        stance = "中性"
        strategy = "目前訊號不夠明確，我不會急著買，也不會因單日波動就賣，等突破壓力或跌破支撐再做決定。"
    elif score > -4:
        action = "減碼／暫不買進"
        stance = "偏空保守"
        strategy = "技術面偏弱，若已持有可先降低部位；若還沒買，不建議現在進場。"
    else:
        action = "停損／避開"
        stance = "偏空"
        strategy = "多項技術訊號轉弱，我會先避開；若已持有且跌破停損價，應優先控制風險。"

    # 進場、停損、停利區間
    entry_candidates = []
    if ma20 is not None:
        entry_candidates.append(ma20)
    if support is not None:
        entry_candidates.append(support)
    if ma5 is not None and score >= 2:
        entry_candidates.append(ma5)
    if entry_candidates:
        lo = min(entry_candidates)
        hi = max(entry_candidates)
        entry_zone = f"{fmt_price(lo)} ～ {fmt_price(hi)}"
    else:
        entry_zone = "等回測支撐或 MA20"

    stop_base = None
    if support is not None:
        stop_base = support * 0.98
    elif ma20 is not None:
        stop_base = ma20 * 0.97
    elif low is not None:
        stop_base = low * 0.98
    stop_loss = fmt_price(stop_base) if stop_base else "—"

    tp_base = None
    if resistance is not None:
        tp_base = resistance
    elif close is not None:
        tp_base = close * 1.05
    take_profit = fmt_price(tp_base) if tp_base else "—"

    if score >= 4:
        confidence = "高"
    elif score >= 2 or score <= -3:
        confidence = "中"
    else:
        confidence = "低～中"

    summary = f"技術面分數 {score:.1f}，我的判斷是「{action}」。"
    return {
        "action": action,
        "stance": stance,
        "score": round(score, 1),
        "confidence": confidence,
        "summary": summary,
        "strategy": strategy,
        "entry_zone": entry_zone,
        "stop_loss": stop_loss,
        "take_profit": take_profit,
        "signals": signals[:5],
        "risks": risks[:5],
    }

def fetch_news(symbol: str) -> Tuple[List[Dict[str, str]], str]:
    cfg = STOCKS[symbol]
    today_key = tw_today().isoformat()
    key = f"news_{symbol}_{today_key}.json"
    cached = read_cache(key, 60 * 60 * 2)
    if cached is not None:
        return cached, "Google News RSS（快取）"

    query = cfg["keywords"] + " when:7d"
    url = (
        "https://news.google.com/rss/search?"
        + urllib.parse.urlencode({
            "q": query,
            "hl": "zh-TW",
            "gl": "TW",
            "ceid": "TW:zh-Hant",
        })
    )
    try:
        raw = http_get(url, timeout=10)
        root = ET.fromstring(raw)
        news = []
        for item in root.findall(".//item")[:8]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()
            if title:
                # Google RSS 標題常是「新聞標題 - 媒體」，先保留完整標題方便辨識來源。
                news.append({"title": title, "link": link, "pubDate": pub})
        if news:
            write_cache(key, news)
        return news, "Google News RSS"
    except Exception:
        return [], "Google News RSS 連線失敗"


def analyze_news(news: List[Dict[str, str]]) -> Dict[str, Any]:
    positive_words = ["上漲", "大漲", "成長", "創高", "利多", "看好", "買超", "調升", "旺", "需求", "AI", "接單", "獲利", "營收"]
    negative_words = ["下跌", "重挫", "利空", "賣超", "調降", "衰退", "庫存", "修正", "跌破", "保守", "壓力", "減少"]
    pos = neg = 0
    hit_titles = []
    for n in news:
        t = n.get("title", "")
        if any(w in t for w in positive_words):
            pos += 1
            hit_titles.append(t)
        if any(w in t for w in negative_words):
            neg += 1
            hit_titles.append(t)
    if pos > neg:
        tone = "偏利多"
    elif neg > pos:
        tone = "偏利空"
    else:
        tone = "中性或多空混雜"
    return {"tone": tone, "positive_count": pos, "negative_count": neg, "hit_titles": hit_titles[:3]}


def make_explanation(symbol: str, row: Dict[str, Any], metrics: Dict[str, Any], news_info: Dict[str, Any]) -> Dict[str, str]:
    cfg = STOCKS[symbol]
    name = cfg["name"]
    pct = metrics.get("change_pct")
    tone = news_info.get("tone", "中性或多空混雜")
    trend = metrics.get("trend", "震盪觀望")

    if pct is None:
        movement = "今日缺少前一交易日資料，因此無法精準計算漲跌幅。"
    elif pct > 0.3:
        movement = f"{name} 今日收紅，漲幅約 {fmt_pct(pct)}。"
    elif pct < -0.3:
        movement = f"{name} 今日收黑，跌幅約 {fmt_pct(pct)}。"
    else:
        movement = f"{name} 今日小幅震盪，漲跌幅約 {fmt_pct(pct)}。"

    reason_parts = []
    if metrics.get("reasons"):
        reason_parts.extend(metrics["reasons"][:4])
    if tone != "中性或多空混雜":
        reason_parts.append(f"新聞面目前整理為{tone}")
    else:
        reason_parts.append("新聞面沒有單一明確方向，較可能是跟隨大盤與籌碼波動")

    future = ""
    if trend == "偏多":
        future = "短線結構偏多，但若已連續上漲，接下來要觀察是否能帶量突破壓力，否則容易出現獲利了結。"
    elif trend == "偏空":
        future = "短線結構偏弱，接下來要先觀察支撐是否守住，以及跌勢是否量縮；若放量跌破支撐，風險會提高。"
    else:
        future = "目前比較像區間震盪，接下來要看是否突破壓力或跌破支撐，單日漲跌不宜過度解讀。"

    why = movement + " 主要判斷依據是：" + "；".join(reason_parts) + "。"
    support = fmt_price(metrics.get("support"))
    resistance = fmt_price(metrics.get("resistance"))
    observe = f"短線支撐約 {support}，壓力約 {resistance}；這是依近 20 個交易日高低點估算，需搭配隔日量能確認。"

    return {"why": why, "future": future, "observe": observe}


def build_chart_points(rows_until_target: List[Dict[str, Any]], max_points: int = 90) -> List[Dict[str, Any]]:
    """產生前端線圖資料：近 max_points 個交易日，含收盤價、均線、成交量與紅綠量顏色。

    紅綠成交量不是讓前端自己猜，而是在後端逐日先算好：
    - 紅色：今日收盤價 > 前一交易日收盤價
    - 綠色：今日收盤價 < 前一交易日收盤價
    - 灰色：平盤或資料不足
    這樣即使前端只顯示近 45 個交易日，也不會因為缺少第 46 天資料而整張圖變成單色。
    """
    if not rows_until_target:
        return []
    points: List[Dict[str, Any]] = []
    start = max(0, len(rows_until_target) - max_points)
    for i in range(start, len(rows_until_target)):
        r = rows_until_target[i]
        close = clean_number(r.get("close"))
        if close is None:
            continue
        prev_close = None
        if i > 0:
            prev_close = clean_number(rows_until_target[i - 1].get("close"))

        if prev_close is None or close == prev_close:
            volume_color = "#9aa8c2"
            volume_direction = "平盤量"
            volume_side = "flat"
        elif close > prev_close:
            volume_color = "#d64545"  # 台股：漲紅
            volume_direction = "紅量／買盤承接"
            volume_side = "up"
        else:
            volume_color = "#0f9f6e"  # 台股：跌綠
            volume_direction = "綠量／賣壓較強"
            volume_side = "down"

        closes = [float(x["close"]) for x in rows_until_target[: i + 1] if clean_number(x.get("close")) is not None]
        points.append({
            "date": r.get("date"),
            "open": clean_number(r.get("open")),
            "high": clean_number(r.get("high")),
            "low": clean_number(r.get("low")),
            "close": close,
            "prev_close": prev_close,
            "change": close - prev_close if prev_close is not None else None,
            "volume": int(clean_number(r.get("volume")) or 0),
            "volume_color": volume_color,
            "volume_direction": volume_direction,
            "volume_side": volume_side,
            "ma5": simple_ma(closes, 5),
            "ma20": simple_ma(closes, 20),
            "ma60": simple_ma(closes, 60),
        })
    return points


def analyze_symbol(symbol: str, target: date, force_refresh: bool = False) -> Dict[str, Any]:
    # force_refresh 時清掉該 symbol 價格快取不好精準全部刪，直接 fetch 函式快取仍可能存在；這裡先保守不刪，以免速度太慢。
    cfg = STOCKS[symbol]
    rows, source, status = fetch_history(symbol, target, force_refresh=force_refresh)
    idx, actual_date = pick_target_row(rows, target)

    if idx is None or actual_date is None:
        return {
            "symbol": symbol,
            "name": cfg["name"],
            "status": "no_data",
            "message": "目前抓不到這個日期以前的股價資料。請確認網路連線，或稍後再按「重新抓取」。",
            "target_date": target.isoformat(),
            "actual_date": None,
            "source": source,
            "news": [],
        }

    rows_until = rows[: idx + 1]
    if len(rows_until) < 2:
        return {
            "symbol": symbol,
            "name": cfg["name"],
            "status": "not_enough_data",
            "message": "有抓到價格，但歷史資料不足，暫時無法計算完整指標。",
            "target_date": target.isoformat(),
            "actual_date": actual_date,
            "source": source,
            "row": rows[idx],
        }

    row = rows[idx]
    metrics = build_metrics(rows_until)
    trade_decision = build_trade_decision(rows_until, metrics)
    metrics["trade_decision"] = trade_decision
    news, news_source = fetch_news(symbol)
    news_info = analyze_news(news)
    explanation = make_explanation(symbol, row, metrics, news_info)

    return {
        "symbol": symbol,
        "name": cfg["name"],
        "status": "ok",
        "target_date": target.isoformat(),
        "actual_date": actual_date,
        "is_exact_date": actual_date == target.isoformat(),
        "source": source,
        "news_source": news_source,
        "row": row,
        "metrics": metrics,
        "explanation": explanation,
        "news_info": news_info,
        "news": news,
        "focus": cfg["focus"],
        "chart_data": build_chart_points(rows_until),
        "formatted": {
            "close": fmt_price(row.get("close")),
            "open": fmt_price(row.get("open")),
            "high": fmt_price(row.get("high")),
            "low": fmt_price(row.get("low")),
            "volume": f"{int(row.get('volume') or 0):,}",
            "change": fmt_price(metrics.get("change")),
            "change_pct": fmt_pct(metrics.get("change_pct")),
            "ma5": fmt_price(metrics.get("ma5")),
            "ma20": fmt_price(metrics.get("ma20")),
            "ma60": fmt_price(metrics.get("ma60")),
            "rsi14": "—" if metrics.get("rsi14") is None else f"{metrics.get('rsi14'):.1f}",
            "support": fmt_price(metrics.get("support")),
            "resistance": fmt_price(metrics.get("resistance")),
        },
    }


def build_payload(query_date: str | None, force_refresh: bool = False) -> Dict[str, Any]:
    target = parse_date(query_date)
    now = tw_now()
    auto_refresh = force_refresh or (is_current_fetch_window(target) and after_twse_update_time(now))
    results = []
    for symbol in STOCKS:
        results.append(analyze_symbol(symbol, target, force_refresh=auto_refresh))

    actual_dates = [r.get("actual_date") for r in results if r.get("actual_date")]
    latest_actual = max(actual_dates) if actual_dates else "無"
    note = (
        f"版本 {APP_VERSION}｜最新可用交易日：{latest_actual}。"
        "資料會依序檢查 Yahoo 日K、Yahoo 即時報價、FinMind、TWSE 個股月資料、TWSE 全市場日收盤。"
        "台灣股票有開盤的日子 18:00 後會自動跳過舊快取；若選到假日，系統只會顯示最近交易日，不會捏造休市價格。"
    )
    return {
        "query_date": target.isoformat(),
        "updated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "stocks": results,
        "note": note,
    }


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        sys.stdout.write("[%s] %s\n" % (datetime.now().strftime("%H:%M:%S"), format % args))

    def send_json(self, obj: Any, status: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, html: str, status: int = 200) -> None:
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path in ("/", "", "/index.html"):
            self.send_html(EMBEDDED_INDEX_HTML)
            return
        if parsed.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if parsed.path == "/api/version":
            self.send_json({"version": APP_VERSION, "time_tw": tw_now().strftime("%Y-%m-%d %H:%M:%S")})
            return
        if parsed.path == "/api/analyze":
            qs = urllib.parse.parse_qs(parsed.query)
            qdate = (qs.get("date") or [None])[0]
            force = (qs.get("refresh") or ["0"])[0] == "1"
            try:
                payload = build_payload(qdate, force_refresh=force)
                self.send_json(payload)
            except Exception as e:
                self.send_json({"error": str(e)}, status=500)
            return
        if parsed.path in ("/", ""):
            self.path = "/index.html"
        return super().do_GET()


def get_lan_ip() -> str:
    """取得電腦在同一個 Wi-Fi / 區網中的 IP，方便手機測試。"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "你的電腦IP"


def main() -> None:
    lan_ip = get_lan_ip()
    print("=" * 72)
    print("台股收盤 AI 助理網站｜LIVE FIX 2 最新交易日修正版")
    print("單檔版：不需要 static 資料夾；Render 直接跑 python app.py")
    print(f"本機請打開：http://127.0.0.1:{PORT}")
    print(f"同一個 Wi-Fi 的手機可試：http://{lan_ip}:{PORT}")
    print("要關掉網站請按 Ctrl + C；要手機在外面也能開，請部署到 Render。")
    print("=" * 72)
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n網站已關閉")

if __name__ == "__main__":
    main()
