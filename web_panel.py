# -*- coding: utf-8 -*-
import os
import sys
import re
import html
import time
import shutil
import zipfile
import tempfile
import sqlite3
import threading
import subprocess
from datetime import datetime, timedelta
import psutil
from flask import (
    request, jsonify, session, redirect, url_for,
    render_template_string, send_file, send_from_directory
)
from werkzeug.utils import secure_filename

_web_fail = {}
_broadcast_state = {"running": False, "total": 0, "success": 0, "failed": 0, "done": False}
RESERVED_SLUGS = {"login", "logout", "api", "health", "w", "static", "admin"}

STARTER_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
  body{{margin:0;font-family:system-ui,sans-serif;background:#070b14;color:#e2e8f0;min-height:100vh;display:grid;place-items:center;text-align:center}}
  .box{{padding:40px;border-radius:16px;background:#0f172a;border:1px solid #1e293b;max-width:480px}}
  h1{{color:#60a5fa;margin-bottom:10px}} p{{color:#94a3b8}}
</style>
</head>
<body><div class="box"><h1>{title}</h1><p>Hosted with {brand} Web Hosting!</p></div></body>
</html>"""

LOGIN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{{ brand }} • Admin Login</title>
<style>
  *{box-sizing:border-box;margin:0;padding:0}
  body{font-family:system-ui,-apple-system,sans-serif;background:#060a14;background-image:radial-gradient(circle at 20% 20%,rgba(37,99,235,.16),transparent 45%),radial-gradient(circle at 80% 80%,rgba(14,165,233,.12),transparent 45%);color:#e2e8f0;min-height:100vh;display:flex;align-items:center;justify-content:center;padding:20px}
  .card{width:100%;max-width:400px;background:rgba(15,23,42,.92);border:1px solid rgba(59,130,246,.3);border-radius:18px;padding:34px 28px;box-shadow:0 20px 60px rgba(0,0,0,.6)}
  .brand{display:flex;align-items:center;gap:12px;margin-bottom:24px}
  .logo{width:44px;height:44px;border-radius:12px;background:linear-gradient(135deg,#2563eb,#06b6d4);display:flex;align-items:center;justify-content:center;font-weight:800;font-size:18px;color:#fff;box-shadow:0 0 20px rgba(37,99,235,.5)}
  .brand h1{font-size:20px;color:#f8fafc} .brand p{font-size:12px;color:#64748b;margin-top:2px}
  label{display:block;font-size:13px;color:#94a3b8;margin-bottom:8px}
  input[type="password"]{width:100%;padding:12px 14px;border-radius:10px;border:1px solid #1e293b;background:#090e1a;color:#f8fafc;font-size:15px;outline:none}
  input[type="password"]:focus{border-color:#3b82f6;box-shadow:0 0 0 3px rgba(59,130,246,.18)}
  .btn{width:100%;margin-top:18px;padding:12px;border:none;border-radius:10px;background:linear-gradient(135deg,#2563eb,#1d4ed8);color:#fff;font-size:15px;font-weight:600;cursor:pointer;box-shadow:0 6px 20px rgba(37,99,235,.4)}
  .error{margin-bottom:16px;padding:10px 12px;border-radius:10px;background:rgba(239,68,68,.12);border:1px solid rgba(239,68,68,.35);color:#fca5a5;font-size:13px}
  .footer{margin-top:20px;text-align:center;font-size:12px;color:#475569}
</style>
</head>
<body>
  <div class="card">
    <div class="brand"><div class="logo">CF</div><div><h1>{{ brand }}</h1><p>Bot & Website Hosting Panel</p></div></div>
    {% if error %}<div class="error">{{ error }}</div>{% endif %}
    <form method="POST" action="/login">
      <label for="pw">Admin Password</label>
      <input type="password" id="pw" name="password" placeholder="Enter admin password..." required autofocus>
      <button type="submit" class="btn">Unlock Control Panel</button>
    </form>
    <div class="footer">Secured Panel • Owner {{ owner_username }}</div>
  </div>
</body>
</html>"""

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{{ brand }} • Control Panel</title>
<style>
  :root{--bg:#070b14;--sidebar:#0b1120;--card:#0f172a;--card-in:#131d33;--border:#1e293b;--text:#e2e8f0;--muted:#64748b;--blue:#3b82f6;--blue2:#2563eb;--green:#10b981;--amber:#f59e0b;--red:#ef4444;--cyan:#06b6d4}
  *{box-sizing:border-box;margin:0;padding:0}
  body{font-family:system-ui,-apple-system,sans-serif;background:var(--bg);background-image:radial-gradient(circle at 12% 15%,rgba(37,99,235,.10),transparent 35%),radial-gradient(circle at 88% 85%,rgba(6,182,212,.08),transparent 35%);color:var(--text);min-height:100vh;display:flex;overflow-x:hidden}
  .sidebar{width:245px;background:var(--sidebar);border-right:1px solid var(--border);display:flex;flex-direction:column;padding:20px 14px;position:fixed;top:0;bottom:0;left:0;z-index:40;transition:transform .25s ease}
  .s-brand{display:flex;align-items:center;gap:11px;padding:4px 10px 20px;border-bottom:1px solid var(--border);margin-bottom:18px}
  .logo{width:36px;height:36px;border-radius:10px;background:linear-gradient(135deg,#2563eb,#06b6d4);display:flex;align-items:center;justify-content:center;font-weight:800;color:#fff;font-size:15px;box-shadow:0 0 18px rgba(37,99,235,.45)}
  .s-brand .t{font-weight:700;font-size:16px;color:#f8fafc} .s-brand .s{font-size:11px;color:var(--muted)}
  .nav-g{margin-bottom:16px}
  .nav-lbl{font-size:10px;font-weight:700;letter-spacing:1px;color:#475569;padding:0 12px 8px;text-transform:uppercase}
  .nav-item{display:flex;align-items:center;gap:10px;padding:10px 12px;border-radius:10px;color:#94a3b8;font-size:13.5px;font-weight:500;cursor:pointer;text-decoration:none;margin-bottom:3px}
  .nav-item:hover{background:rgba(30,41,59,.6);color:#f8fafc}
  .nav-item.active{background:linear-gradient(90deg,rgba(37,99,235,.22),rgba(37,99,235,.04));color:#60a5fa;border-left:3px solid var(--blue)}
  .s-foot{margin-top:auto;border-top:1px solid var(--border);padding-top:12px}
  .main{margin-left:245px;flex:1;min-width:0;display:flex;flex-direction:column}
  .topbar{height:64px;background:rgba(11,17,32,.85);backdrop-filter:blur(10px);border-bottom:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;padding:0 24px;position:sticky;top:0;z-index:30;gap:12px}
  .tb-l{display:flex;align-items:center;gap:12px} .tb-r{display:flex;align-items:center;gap:10px}
  .menu-btn{display:none;background:var(--card);border:1px solid var(--border);color:var(--text);width:36px;height:36px;border-radius:8px;font-size:18px;cursor:pointer}
  .page-title{font-size:17px;font-weight:600;color:#f8fafc}
  .search-box{background:#090e1a;border:1px solid var(--border);border-radius:9px;padding:7px 12px;color:var(--text);font-size:13px;width:210px;outline:none}
  .pill{display:inline-flex;align-items:center;gap:6px;padding:7px 12px;border-radius:999px;font-size:12px;font-weight:600;border:1px solid var(--border);background:var(--card);color:var(--text);cursor:pointer}
  .pill.on{border-color:rgba(16,185,129,.4);color:#34d399;background:rgba(16,185,129,.08)}
  .pill.lock{border-color:rgba(239,68,68,.4);color:#f87171;background:rgba(239,68,68,.08)}
  .avatar{padding:6px 12px;border-radius:999px;background:rgba(59,130,246,.14);border:1px solid rgba(59,130,246,.3);font-size:12px;color:#93c5fd;font-weight:600}
  .content{padding:24px;max-width:1380px;width:100%;margin:0 auto}
  .view{display:none} .view.active{display:block}
  .stats-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;margin-bottom:20px}
  .stat-card{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:18px;display:flex;align-items:center;gap:14px;box-shadow:0 8px 24px rgba(0,0,0,.25)}
  .s-ic{width:44px;height:44px;border-radius:11px;display:flex;align-items:center;justify-content:center;font-size:19px;flex-shrink:0}
  .ic-b{background:rgba(59,130,246,.16);color:#60a5fa;border:1px solid rgba(59,130,246,.3)}
  .ic-g{background:rgba(16,185,129,.16);color:#34d399;border:1px solid rgba(16,185,129,.3)}
  .ic-a{background:rgba(245,158,11,.16);color:#fbbf24;border:1px solid rgba(245,158,11,.3)}
  .ic-c{background:rgba(6,182,212,.16);color:#22d3ee;border:1px solid rgba(6,182,212,.3)}
  .s-meta span{font-size:12px;color:var(--muted);display:block} .s-meta strong{font-size:22px;color:#f8fafc}
  .dash-grid{display:grid;grid-template-columns:1fr 1.35fr;gap:18px}
  .panel{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:20px;box-shadow:0 10px 28px rgba(0,0,0,.25)}
  .p-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:16px;gap:10px;flex-wrap:wrap}
  .p-head h2{font-size:15.5px;font-weight:600;color:#f8fafc;display:flex;align-items:center;gap:8px}
  .cnt{background:rgba(239,68,68,.18);color:#f87171;border:1px solid rgba(239,68,68,.3);font-size:11px;padding:2px 8px;border-radius:999px}
  .donut-wrap{display:flex;flex-direction:column;align-items:center;padding:8px 0 14px}
  .donut-box{position:relative;width:156px;height:156px}
  .donut-c{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center}
  .donut-c strong{font-size:28px;color:#f8fafc} .donut-c span{font-size:11px;color:var(--muted)}
  .legend{width:100%;margin-top:14px;display:flex;flex-direction:column;gap:8px}
  .leg-row{display:flex;justify-content:space-between;align-items:center;font-size:13px;color:#cbd5e1;padding:6px 10px;background:var(--card-in);border-radius:8px}
  .dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:8px}
  .sys-bars{margin-top:16px;display:flex;flex-direction:column;gap:10px}
  .bar-row{font-size:12px;color:#94a3b8} .bar-h{display:flex;justify-content:space-between;margin-bottom:4px}
  .bar-t{height:7px;background:#1e293b;border-radius:999px;overflow:hidden} .bar-f{height:100%;border-radius:999px;transition:width .4s}
  .bot-list{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px}
  .bot-card{background:var(--card-in);border:1px solid var(--border);border-radius:12px;padding:14px;cursor:pointer;transition:border-color .2s,transform .15s}
  .bot-card:hover{border-color:var(--blue);transform:translateY(-2px)}
  .bc-top{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;gap:8px}
  .b-name{font-weight:600;font-size:14px;color:#f8fafc;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .st{font-size:11px;font-weight:600;padding:3px 9px;border-radius:999px;flex-shrink:0}
  .st-on{background:rgba(16,185,129,.16);color:#34d399;border:1px solid rgba(16,185,129,.35)}
  .st-off{background:rgba(239,68,68,.15);color:#f87171;border:1px solid rgba(239,68,68,.3)}
  .b-sub{font-size:12px;color:var(--muted);display:flex;justify-content:space-between;margin-top:6px}
  .btn{padding:9px 15px;border-radius:9px;border:1px solid transparent;font-size:13px;font-weight:600;cursor:pointer;display:inline-flex;align-items:center;gap:6px;color:#fff;text-decoration:none}
  .btn:hover{opacity:.92}
  .btn-b{background:var(--blue2);box-shadow:0 4px 14px rgba(37,99,235,.35)} .btn-s{background:#1e293b;border-color:#334155;color:#e2e8f0}
  .btn-a{background:#d97706} .btn-r{background:#dc2626} .btn-g{background:#059669} .btn-sm{padding:6px 10px;font-size:12px;border-radius:7px}
  .input,.select,.textarea{width:100%;padding:10px 12px;border-radius:9px;border:1px solid var(--border);background:#090e1a;color:#f8fafc;font-size:13.5px;outline:none}
  .input:focus,.select:focus,.textarea:focus{border-color:var(--blue)}
  .c-head{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;margin-bottom:14px}
  .tabs{display:flex;gap:8px;border-bottom:1px solid var(--border);padding-bottom:12px;margin-bottom:14px;flex-wrap:wrap}
  .tab{padding:7px 14px;border-radius:8px;font-size:13px;font-weight:600;background:transparent;border:1px solid transparent;color:var(--muted);cursor:pointer}
  .tab.active{background:rgba(59,130,246,.14);color:#60a5fa;border-color:rgba(59,130,246,.3)}
  .term{background:#050810;border:1px solid #1e293b;border-radius:12px;padding:14px;font-family:ui-monospace,monospace;font-size:12.5px;line-height:1.55;color:#cbd5e1;height:360px;overflow-y:auto;white-space:pre-wrap;word-break:break-word}
  .tele-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-top:14px}
  .tele{background:var(--card-in);border:1px solid var(--border);border-radius:11px;padding:12px 14px}
  .tele span{font-size:11.5px;color:var(--muted);display:block;margin-bottom:4px} .tele strong{font-size:15px;color:#f8fafc}
  .twrap{overflow-x:auto} table{width:100%;border-collapse:collapse;font-size:13px}
  th,td{padding:11px 12px;text-align:left;border-bottom:1px solid var(--border)} th{color:var(--muted);font-weight:600;font-size:11.5px;text-transform:uppercase}
  .toast{position:fixed;bottom:22px;right:22px;background:#0f172a;border:1px solid var(--blue);color:#f8fafc;padding:12px 18px;border-radius:11px;font-size:13px;box-shadow:0 12px 30px rgba(0,0,0,.5);z-index:99;display:none}
  .overlay{display:none;position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:35} .overlay.show{display:block}
  @media(max-width:1024px){.stats-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.dash-grid{grid-template-columns:1fr}}
  @media(max-width:768px){.sidebar{transform:translateX(-100%)}.sidebar.open{transform:translateX(0)}.main{margin-left:0}.menu-btn{display:inline-flex;align-items:center;justify-content:center}.search-box{display:none}.tele-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.content{padding:14px}}
</style>
</head>
<body>
<div class="overlay" id="overlay" onclick="toggleSidebar(false)"></div>
<aside class="sidebar" id="sidebar">
  <div class="s-brand"><div class="logo">CF</div><div><div class="t">{{ brand }}</div><div class="s">Host Control Panel</div></div></div>
  <div class="nav-g">
    <div class="nav-lbl">Main</div>
    <div class="nav-item active" data-view="dashboard" onclick="switchView('dashboard')">🏠 Dashboard</div>
    <div class="nav-item" data-view="console" onclick="switchView('console')">🖥️ Bot Console</div>
    <div class="nav-item" data-view="websites" onclick="switchView('websites')">🌐 Websites</div>
    <div class="nav-item" data-view="files" onclick="switchView('files')">📁 Bot Files</div>
  </div>
  <div class="nav-g">
    <div class="nav-lbl">Management</div>
    <div class="nav-item" data-view="users" onclick="switchView('users')">👥 Users & Credits</div>
    <div class="nav-item" data-view="broadcast" onclick="switchView('broadcast')">📢 Broadcast</div>
  </div>
  <div class="nav-g">
    <div class="nav-lbl">System</div>
    <div class="nav-item" data-view="logs" onclick="switchView('logs')">📋 Activity Logs</div>
    <div class="nav-item" data-view="settings" onclick="switchView('settings')">⚙️ Settings</div>
  </div>
  <div class="s-foot"><a class="nav-item" href="/logout">🚪 Logout</a></div>
</aside>

<main class="main">
  <header class="topbar">
    <div class="tb-l"><button class="menu-btn" onclick="toggleSidebar(true)">☰</button><div class="page-title" id="pageTitle">Dashboard</div></div>
    <div class="tb-r">
      <input type="text" class="search-box" id="searchInput" placeholder="Search bots, sites, users..." oninput="renderAll()">
      <button class="pill on" id="lockPill" onclick="toggleBotLock()">🟢 Bot Active</button>
      <div class="avatar">{{ owner_username }}</div>
    </div>
  </header>

  <div class="content">
    <section class="view active" id="view-dashboard">
      <div class="stats-grid">
        <div class="stat-card"><div class="s-ic ic-b">🖥️</div><div class="s-meta"><span>Total Hosted Bots</span><strong id="stTotalBots">0</strong></div></div>
        <div class="stat-card"><div class="s-ic ic-g">⚡</div><div class="s-meta"><span>Active Running</span><strong id="stActiveBots">0</strong></div></div>
        <div class="stat-card"><div class="s-ic ic-a">🌐</div><div class="s-meta"><span>Hosted Websites</span><strong id="stTotalSites">0</strong></div></div>
        <div class="stat-card"><div class="s-ic ic-c">👥</div><div class="s-meta"><span>Total Users</span><strong id="stTotalUsers">0</strong></div></div>
      </div>
      <div class="dash-grid">
        <div class="panel">
          <div class="p-head"><h2>Status Server</h2><span style="font-size:12px;color:var(--muted)" id="stUptime">0d 0h</span></div>
          <div class="donut-wrap">
            <div class="donut-box">
              <svg width="156" height="156" viewBox="0 0 156 156">
                <circle cx="78" cy="78" r="62" fill="none" stroke="#1e293b" stroke-width="15"/>
                <circle id="donutArc" cx="78" cy="78" r="62" fill="none" stroke="#10b981" stroke-width="15" stroke-linecap="round" stroke-dasharray="389.56" stroke-dashoffset="389.56" transform="rotate(-90 78 78)"/>
              </svg>
              <div class="donut-c"><strong id="donutTotal">0</strong><span>Total Bots</span></div>
            </div>
            <div class="legend">
              <div class="leg-row"><span><span class="dot" style="background:#10b981"></span>Active</span><span id="legActive">0 (0%)</span></div>
              <div class="leg-row"><span><span class="dot" style="background:#ef4444"></span>Inactive</span><span id="legInactive">0 (0%)</span></div>
            </div>
          </div>
          <div class="sys-bars">
            <div class="bar-row"><div class="bar-h"><span>CPU Usage</span><span id="lblCpu">0%</span></div><div class="bar-t"><div class="bar-f" id="barCpu" style="width:0%;background:#3b82f6"></div></div></div>
            <div class="bar-row"><div class="bar-h"><span>Memory</span><span id="lblMem">0%</span></div><div class="bar-t"><div class="bar-f" id="barMem" style="width:0%;background:#10b981"></div></div></div>
            <div class="bar-row"><div class="bar-h"><span>Disk</span><span id="lblDisk">0%</span></div><div class="bar-t"><div class="bar-f" id="barDisk" style="width:0%;background:#06b6d4"></div></div></div>
          </div>
        </div>
        <div class="panel">
          <div class="p-head">
            <h2>Server Panel <span class="cnt" id="panelCount">0</span></h2>
            <div style="display:flex;gap:8px"><button class="btn btn-s btn-sm" onclick="switchView('websites')">🌐 Websites</button><button class="btn btn-s btn-sm" onclick="switchView('files')">+ Bot</button><button class="btn btn-r btn-sm" onclick="stopAllBots()">Stop All</button></div>
          </div>
          <div class="bot-list" id="dashBotList"></div>
        </div>
      </div>
    </section>

    <section class="view" id="view-console">
      <div class="panel">
        <div class="c-head">
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><select class="select" id="consoleBotSelect" style="width:260px" onchange="selectConsoleBotFromDropdown()"></select><span class="st st-off" id="cStatusPill">stopped</span></div>
          <div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn btn-b" onclick="botAction('start')">▶ Start</button><button class="btn btn-s" onclick="botAction('restart')">🔄 Restart</button><button class="btn btn-r" onclick="botAction('stop')">■ Stop</button><button class="btn btn-s" onclick="downloadSelectedBot()">⬇ Download</button></div>
        </div>
        <div class="tabs"><button class="tab active" onclick="switchConsoleTab('live',this)">Console</button><button class="tab" onclick="switchConsoleTab('editor',this)">File Editor</button></div>
        <div id="tab-live">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px"><span style="font-size:12px;color:var(--muted)" id="cFileLabel">Select a bot</span><button class="btn btn-s btn-sm" onclick="clearBotLogs()">Clear Logs</button></div>
          <div class="term" id="terminalOut">No bot selected.</div>
          <div class="tele-grid">
            <div class="tele"><span>PID / Address</span><strong id="tPid">-</strong></div>
            <div class="tele"><span>Uptime</span><strong id="tUptime">-</strong></div>
            <div class="tele"><span>CPU Load</span><strong id="tCpu">-</strong></div>
            <div class="tele"><span>Memory</span><strong id="tMem">-</strong></div>
            <div class="tele"><span>Disk</span><strong id="tDisk">-</strong></div>
            <div class="tele"><span>Owner ID / Type</span><strong id="tOwner">-</strong></div>
          </div>
        </div>
        <div id="tab-editor" style="display:none">
          <textarea class="textarea" id="codeEditor" rows="18" style="font-family:monospace;font-size:13px;background:#050810"></textarea>
          <div style="display:flex;gap:10px;margin-top:12px;flex-wrap:wrap"><button class="btn btn-b" onclick="saveFileContent(false)">💾 Save File</button><button class="btn btn-g" onclick="saveFileContent(true)">💾 Save & Restart</button><button class="btn btn-r" style="margin-left:auto" onclick="deleteSelectedBot()">🗑 Delete</button></div>
        </div>
      </div>
    </section>

    <section class="view" id="view-websites">
      <div class="panel" style="margin-bottom:18px">
        <div class="p-head"><h2>🌐 Host New Static Website (HTML / CSS / JS / ZIP)</h2></div>
        <form onsubmit="createSite(event)" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;align-items:end">
          <div><label style="font-size:12px;color:var(--muted);display:block;margin-bottom:6px">Site Slug (URL: /w/slug/)</label><input type="text" class="input" id="siteSlug" placeholder="e.g. myshop" pattern="[a-zA-Z0-9-]+" required></div>
          <div><label style="font-size:12px;color:var(--muted);display:block;margin-bottom:6px">Website Title</label><input type="text" class="input" id="siteTitle" placeholder="My Website" required></div>
          <div><label style="font-size:12px;color:var(--muted);display:block;margin-bottom:6px">ZIP or index.html (Optional)</label><input type="file" class="input" id="siteFile" accept=".zip,.html,.htm"></div>
          <button type="submit" class="btn btn-b">🚀 Deploy Website</button>
        </form>
      </div>
      <div class="panel" style="margin-bottom:18px">
        <div class="p-head"><h2>🌍 Hosted Websites</h2><button class="btn btn-s btn-sm" onclick="loadSites()">Refresh</button></div>
        <div class="twrap"><table><thead><tr><th>Title</th><th>Live URL</th><th>Status</th><th>Hits</th><th>Size</th><th>Controls</th></tr></thead><tbody id="sitesTableBody"></tbody></table></div>
      </div>
      <div class="panel" id="siteManagerCard" style="display:none">
        <div class="p-head"><h2>📂 Site Manager: <span id="smSlugLabel" style="color:#60a5fa"></span></h2><div style="display:flex;gap:8px"><a id="smLiveLink" href="#" target="_blank" class="btn btn-g btn-sm">🌐 Open Live</a><button class="btn btn-s btn-sm" onclick="document.getElementById('siteManagerCard').style.display='none'">Close</button></div></div>
        <form onsubmit="uploadSiteExtraFile(event)" style="display:flex;gap:10px;flex-wrap:wrap;align-items:end;margin-bottom:16px">
          <div style="flex:1;min-width:180px"><label style="font-size:12px;color:var(--muted);display:block;margin-bottom:5px">Subfolder (optional)</label><input type="text" class="input" id="smSubfolder" placeholder="e.g. css or images"></div>
          <div style="flex:2;min-width:220px"><label style="font-size:12px;color:var(--muted);display:block;margin-bottom:5px">Upload HTML/CSS/JS/Image/ZIP</label><input type="file" class="input" id="smExtraFile" required></div>
          <button type="submit" class="btn btn-b btn-sm">Upload</button>
        </form>
        <div class="dash-grid">
          <div><div style="font-size:12px;color:var(--muted);margin-bottom:8px">Files:</div><div id="smFileList" style="display:flex;flex-direction:column;gap:6px;max-height:360px;overflow-y:auto"></div></div>
          <div>
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px"><span style="font-size:12px;color:var(--muted)" id="smEditPath">Select a text file</span><button class="btn btn-b btn-sm" onclick="saveSiteFile()">💾 Save</button></div>
            <textarea class="textarea" id="smCodeEditor" rows="15" style="font-family:monospace;font-size:12.5px;background:#050810"></textarea>
          </div>
        </div>
      </div>
    </section>

    <section class="view" id="view-files">
      <div class="panel" style="margin-bottom:18px">
        <div class="p-head"><h2>📤 Upload & Deploy Bot Script</h2></div>
        <form id="uploadForm" onsubmit="uploadFile(event)" style="display:flex;gap:12px;flex-wrap:wrap;align-items:end">
          <div style="flex:1;min-width:170px"><label style="font-size:12px;color:var(--muted);display:block;margin-bottom:6px">Owner User ID</label><input type="number" class="input" id="uploadUid" value="{{ owner_id }}" required></div>
          <div style="flex:2;min-width:220px"><label style="font-size:12px;color:var(--muted);display:block;margin-bottom:6px">File (.py, .js, .zip, .json, .txt, .env)</label><input type="file" class="input" id="uploadFileInput" required></div>
          <button type="submit" class="btn btn-b">Upload File</button>
        </form>
      </div>
      <div class="panel"><div class="p-head"><h2>📂 All Hosted Bot Files</h2></div><div class="twrap"><table><thead><tr><th>File</th><th>Owner ID</th><th>Type</th><th>Status</th><th>Size</th><th>Actions</th></tr></thead><tbody id="filesTableBody"></tbody></table></div></div>
    </section>

    <section class="view" id="view-users">
      <div class="panel" style="margin-bottom:18px">
        <div class="p-head"><h2>🎁 Credits to All Users</h2></div>
        <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:end"><div style="min-width:180px"><label style="font-size:12px;color:var(--muted);display:block;margin-bottom:6px">Amount per User</label><input type="number" class="input" id="bulkCreditAmount" placeholder="e.g. 5" min="1" max="1000"></div><button class="btn btn-g" onclick="giftCreditsAll()">🎁 Send to All</button></div>
      </div>
      <div class="panel"><div class="p-head"><h2>👥 Registered Users</h2><button class="btn btn-s btn-sm" onclick="loadUsers()">Refresh</button></div><div class="twrap"><table><thead><tr><th>User ID</th><th>Username</th><th>Credits</th><th>Sub</th><th>Files/Run</th><th>Status</th><th>Controls</th></tr></thead><tbody id="usersTableBody"></tbody></table></div></div>
    </section>

    <section class="view" id="view-broadcast">
      <div class="panel">
        <div class="p-head"><h2>📢 Send Telegram Broadcast</h2></div>
        <textarea class="textarea" id="broadcastMsg" rows="6" placeholder="Write broadcast message (HTML supported)..."></textarea>
        <div style="display:flex;gap:12px;align-items:center;margin-top:14px;flex-wrap:wrap"><button class="btn btn-b" onclick="sendBroadcast()">📢 Send Broadcast</button><span id="broadcastStatus" style="font-size:13px;color:#94a3b8"></span></div>
      </div>
    </section>

    <section class="view" id="view-logs">
      <div class="panel"><div class="p-head"><h2>📋 Recent Activity Logs</h2><button class="btn btn-s btn-sm" onclick="loadActivityLogs()">Refresh</button></div><div class="twrap"><table><thead><tr><th>Time</th><th>User ID</th><th>Action</th><th>Details</th></tr></thead><tbody id="logsTableBody"></tbody></table></div></div>
    </section>

    <section class="view" id="view-settings">
      <div class="dash-grid">
        <div class="panel">
          <div class="p-head"><h2>🔑 Change Admin Password</h2></div>
          <form onsubmit="changePassword(event)" style="display:flex;flex-direction:column;gap:12px">
            <div><label style="font-size:12px;color:var(--muted);display:block;margin-bottom:5px">Current Password</label><input type="password" class="input" id="curPw" required></div>
            <div><label style="font-size:12px;color:var(--muted);display:block;margin-bottom:5px">New Password (min 6 chars)</label><input type="password" class="input" id="newPw" minlength="6" required></div>
            <button type="submit" class="btn btn-b">Update Password</button>
          </form>
        </div>
        <div class="panel">
          <div class="p-head"><h2>🛡️ System Controls</h2></div>
          <div style="display:flex;flex-direction:column;gap:12px"><button class="btn btn-a" onclick="toggleBotLock()">🔒 Toggle Telegram Bot Lock</button><button class="btn btn-r" onclick="stopAllBots()">🛑 Stop All Running Bots</button><div style="font-size:12.5px;color:var(--muted)">Owner ID: <code>{{ owner_id }}</code><br>Channel: <code>{{ update_channel }}</code></div></div>
        </div>
      </div>
    </section>
  </div>
</main>
<div class="toast" id="toast"></div>

<script>
let state={bots:[],stats:{},counts:{},bot_locked:false},selectedBot=null,currentSiteSlug=null,currentSiteFilePath=null;
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function toast(m){const e=document.getElementById('toast');e.textContent=m;e.style.display='block';clearTimeout(e._t);e._t=setTimeout(()=>e.style.display='none',3200)}
async function api(u,o={}){const r=await fetch(u,o);if(r.status===401){location.href='/login';return null}return await r.json()}
function toggleSidebar(o){document.getElementById('sidebar').classList.toggle('open',o);document.getElementById('overlay').classList.toggle('show',o)}
function switchView(n){
  document.querySelectorAll('.view').forEach(v=>v.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(x=>x.classList.remove('active'));
  document.getElementById('view-'+n).classList.add('active');
  const nav=document.querySelector('.nav-item[data-view="'+n+'"]');if(nav)nav.classList.add('active');
  const titles={dashboard:'Dashboard',console:'Bot Console',websites:'Website Hosting',files:'Bot Files & Upload',users:'Users & Credits',broadcast:'Broadcast',logs:'Activity Logs',settings:'Settings'};
  document.getElementById('pageTitle').textContent=titles[n]||'Panel';toggleSidebar(false);
  if(n==='users')loadUsers();if(n==='logs')loadActivityLogs();if(n==='websites')loadSites();
  if(n==='console'){if(!selectedBot&&state.bots.length)openConsole(state.bots[0].user_id,state.bots[0].file_name);else refreshConsole()}
}
async function loadOverview(){const d=await api('/api/overview');if(!d||!d.ok)return;state=d;renderAll()}
function renderAll(){
  const q=(document.getElementById('searchInput').value||'').toLowerCase(),c=state.counts||{},s=state.stats||{};
  document.getElementById('stTotalBots').textContent=c.total_bots||0;
  document.getElementById('stActiveBots').textContent=c.active_bots||0;
  document.getElementById('stTotalSites').textContent=c.total_sites||0;
  document.getElementById('stTotalUsers').textContent=c.total_users||0;
  document.getElementById('stUptime').textContent='Uptime: '+(s.uptime||'-');
  const lp=document.getElementById('lockPill');lp.className=state.bot_locked?'pill lock':'pill on';lp.textContent=state.bot_locked?'🔒 Bot Locked':'🟢 Bot Active';
  const tot=c.total_bots||0,act=c.active_bots||0,inact=c.inactive_bots||0,pA=tot?Math.round(act/tot*100):0,pI=tot?100-pA:0;
  document.getElementById('donutTotal').textContent=tot;
  document.getElementById('donutArc').setAttribute('stroke-dashoffset',389.56-(389.56*pA/100));
  document.getElementById('legActive').textContent=act+' ('+pA+'%)';
  document.getElementById('legInactive').textContent=inact+' ('+pI+'%)';
  document.getElementById('lblCpu').textContent=(s.cpu||0)+'%';document.getElementById('barCpu').style.width=(s.cpu||0)+'%';
  document.getElementById('lblMem').textContent=(s.memory_used||0)+'% / '+(s.memory_total||'');document.getElementById('barMem').style.width=(s.memory_used||0)+'%';
  document.getElementById('lblDisk').textContent=(s.disk_used||0)+'% / '+(s.disk_total||'');document.getElementById('barDisk').style.width=(s.disk_used||0)+'%';
  const bots=(state.bots||[]).filter(b=>b.file_name.toLowerCase().includes(q)||String(b.user_id).includes(q)||(b.username||'').toLowerCase().includes(q));
  document.getElementById('panelCount').textContent=bots.length;
  document.getElementById('dashBotList').innerHTML=!bots.length?'<div style="color:var(--muted);font-size:13px">No hosted bots found.</div>':bots.map(b=>`<div class="bot-card" onclick="openConsole(${b.user_id},'${esc(b.file_name)}')"><div class="bc-top"><div class="b-name">${b.file_type==='py'?'🐍':b.file_type==='js'?'🟨':'📄'} ${esc(b.file_name)}</div><span class="st ${b.running?'st-on':'st-off'}">${b.running?'active':'stopped'}</span></div><div class="b-sub"><span>Owner: ${b.user_id}</span><span>${b.running?'PID '+b.pid:b.file_type.toUpperCase()}</span></div></div>`).join('');
  const sel=document.getElementById('consoleBotSelect'),pv=sel.value;
  sel.innerHTML=(state.bots||[]).map(b=>`<option value="${b.user_id}::${esc(b.file_name)}">${b.running?'🟢':'🔴'} ${esc(b.file_name)} (${b.user_id})</option>`).join('');
  if(selectedBot)sel.value=selectedBot.user_id+'::'+selectedBot.file_name;else if(pv)sel.value=pv;
  document.getElementById('filesTableBody').innerHTML=bots.map(b=>`<tr><td><strong>${esc(b.file_name)}</strong></td><td><code>${b.user_id}</code></td><td>${esc(b.file_type.toUpperCase())}</td><td><span class="st ${b.running?'st-on':'st-off'}">${b.running?'Running':'Stopped'}</span></td><td>${esc(b.size_str||'-')}</td><td style="display:flex;gap:6px;flex-wrap:wrap"><button class="btn btn-b btn-sm" onclick="openConsole(${b.user_id},'${esc(b.file_name)}')">Console</button>${b.running?`<button class="btn btn-r btn-sm" onclick="quickBotAction('stop',${b.user_id},'${esc(b.file_name)}')">Stop</button>`:`<button class="btn btn-g btn-sm" onclick="quickBotAction('start',${b.user_id},'${esc(b.file_name)}')">Start</button>`}<button class="btn btn-s btn-sm" onclick="quickDelete(${b.user_id},'${esc(b.file_name)}')">Delete</button></td></tr>`).join('');
}
async function loadSites(){
  const r=await api('/api/sites');if(!r||!r.ok)return;
  const q=(document.getElementById('searchInput').value||'').toLowerCase();
  const sites=r.sites.filter(s=>s.slug.toLowerCase().includes(q)||s.title.toLowerCase().includes(q));
  document.getElementById('sitesTableBody').innerHTML=!sites.length?'<tr><td colspan="6" style="color:var(--muted)">No websites yet.</td></tr>':sites.map(s=>`<tr><td><strong>${esc(s.title)}</strong></td><td><a href="/w/${esc(s.slug)}/" target="_blank" style="color:#60a5fa;text-decoration:none">/w/${esc(s.slug)}/ ↗</a></td><td><span class="st ${s.active?'st-on':'st-off'}">${s.active?'Online':'Offline'}</span></td><td>${s.hits}</td><td>${esc(s.size_str)}</td><td style="display:flex;gap:6px;flex-wrap:wrap"><a href="/w/${esc(s.slug)}/" target="_blank" class="btn btn-g btn-sm">Open</a><button class="btn btn-b btn-sm" onclick="openSiteManager('${esc(s.slug)}')">Manage Files</button><button class="btn btn-a btn-sm" onclick="toggleSite('${esc(s.slug)}',${!s.active})">${s.active?'Disable':'Enable'}</button><button class="btn btn-r btn-sm" onclick="deleteSite('${esc(s.slug)}')">Delete</button></td></tr>`).join('');
}
async function createSite(e){
  e.preventDefault();const fd=new FormData();
  fd.append('slug',document.getElementById('siteSlug').value.trim());fd.append('title',document.getElementById('siteTitle').value.trim());
  const f=document.getElementById('siteFile').files[0];if(f)fd.append('file',f);
  const r=await api('/api/sites/create',{method:'POST',body:fd});
  if(r){toast(r.ok?r.message:r.error);if(r.ok){document.getElementById('siteSlug').value='';document.getElementById('siteTitle').value='';document.getElementById('siteFile').value='';loadSites();loadOverview()}}
}
async function toggleSite(slug,active){const r=await api('/api/sites/toggle',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slug,active})});if(r){toast(r.ok?(active?'Website Online!':'Website Offline'):r.error);loadSites()}}
async function deleteSite(slug){if(!confirm('Delete /w/'+slug+'/?'))return;const r=await api('/api/sites/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slug})});if(r){toast(r.ok?'Deleted':r.error);if(currentSiteSlug===slug)document.getElementById('siteManagerCard').style.display='none';loadSites();loadOverview()}}
async function openSiteManager(slug){currentSiteSlug=slug;currentSiteFilePath=null;document.getElementById('smSlugLabel').textContent='/w/'+slug+'/';document.getElementById('smLiveLink').href='/w/'+slug+'/';document.getElementById('smEditPath').textContent='Select a text file';document.getElementById('smCodeEditor').value='';document.getElementById('siteManagerCard').style.display='block';await refreshSiteFiles()}
async function refreshSiteFiles(){
  if(!currentSiteSlug)return;const r=await api('/api/sites/files/'+encodeURIComponent(currentSiteSlug));if(!r||!r.ok)return;
  document.getElementById('smFileList').innerHTML=!r.files.length?'<div style="color:var(--muted);font-size:12px">No files.</div>':r.files.map(f=>`<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 10px;background:var(--card-in);border:1px solid var(--border);border-radius:8px;gap:8px"><span style="font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(f.path)} <small style="color:var(--muted)">(${esc(f.size)})</small></span><div style="display:flex;gap:5px;flex-shrink:0">${f.editable?`<button class="btn btn-b btn-sm" onclick="editSiteFile('${esc(f.path)}')">Edit</button>`:''}<button class="btn btn-r btn-sm" onclick="deleteSiteFile('${esc(f.path)}')">×</button></div></div>`).join('');
}
async function editSiteFile(path){const r=await api('/api/sites/file?slug='+encodeURIComponent(currentSiteSlug)+'&path='+encodeURIComponent(path));if(r&&r.ok){currentSiteFilePath=path;document.getElementById('smEditPath').textContent='Editing: '+path;document.getElementById('smCodeEditor').value=r.content}else toast((r&&r.error)||'Cannot open')}
async function saveSiteFile(){if(!currentSiteSlug||!currentSiteFilePath)return toast('Select a file first');const r=await api('/api/sites/file',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slug:currentSiteSlug,path:currentSiteFilePath,content:document.getElementById('smCodeEditor').value})});if(r){toast(r.ok?'Saved!':r.error);refreshSiteFiles()}}
async function deleteSiteFile(path){if(!confirm('Delete '+path+'?'))return;const r=await api('/api/sites/delete_file',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slug:currentSiteSlug,path})});if(r){toast(r.ok?'Deleted':r.error);refreshSiteFiles()}}
async function uploadSiteExtraFile(e){e.preventDefault();if(!currentSiteSlug)return;const f=document.getElementById('smExtraFile').files[0];if(!f)return;const fd=new FormData();fd.append('slug',currentSiteSlug);fd.append('subfolder',document.getElementById('smSubfolder').value.trim());fd.append('file',f);const r=await api('/api/sites/upload_file',{method:'POST',body:fd});if(r){toast(r.ok?r.message:r.error);if(r.ok){document.getElementById('smExtraFile').value='';refreshSiteFiles();loadSites()}}}
function openConsole(uid,fn){selectedBot={user_id:uid,file_name:fn};switchView('console');document.getElementById('consoleBotSelect').value=uid+'::'+fn;refreshConsole();loadFileEditor()}
function selectConsoleBotFromDropdown(){const v=document.getElementById('consoleBotSelect').value;if(!v)return;const i=v.indexOf('::');selectedBot={user_id:parseInt(v.slice(0,i)),file_name:v.slice(i+2)};refreshConsole();loadFileEditor()}
function switchConsoleTab(t,b){document.querySelectorAll('.tab').forEach(x=>x.classList.remove('active'));b.classList.add('active');document.getElementById('tab-live').style.display=t==='live'?'block':'none';document.getElementById('tab-editor').style.display=t==='editor'?'block':'none';if(t==='editor')loadFileEditor()}
async function refreshConsole(){
  if(!selectedBot)return;const d=await api('/api/bot/console/'+selectedBot.user_id+'/'+encodeURIComponent(selectedBot.file_name));if(!d||!d.ok)return;
  const p=document.getElementById('cStatusPill');p.className='st '+(d.running?'st-on':'st-off');p.textContent=d.running?'active':'stopped';
  document.getElementById('cFileLabel').textContent=selectedBot.file_name+' • Owner '+selectedBot.user_id;
  const t=document.getElementById('terminalOut'),nb=t.scrollTop+t.clientHeight>=t.scrollHeight-40;t.textContent=d.logs||'No logs yet...';if(nb)t.scrollTop=t.scrollHeight;
  document.getElementById('tPid').textContent=d.pid?'PID: '+d.pid:'Offline';document.getElementById('tUptime').textContent=d.uptime||'0s';document.getElementById('tCpu').textContent=d.cpu_str||'0%';document.getElementById('tMem').textContent=d.mem_str||'0 MB';document.getElementById('tDisk').textContent=d.disk_str||'-';document.getElementById('tOwner').textContent=selectedBot.user_id+' • '+(d.file_type||'').toUpperCase();
}
async function botAction(a){if(!selectedBot)return toast('Select a bot first');await quickBotAction(a,selectedBot.user_id,selectedBot.file_name);setTimeout(refreshConsole,900)}
async function quickBotAction(a,uid,fn){const r=await api('/api/bot/'+a,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({user_id:uid,file_name:fn})});if(r){toast(r.ok?(r.message||'Done'):(r.error||'Failed'));setTimeout(loadOverview,700)}}
async function clearBotLogs(){if(!selectedBot)return;const r=await api('/api/bot/clear_logs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(selectedBot)});if(r&&r.ok){toast('Logs cleared');refreshConsole()}}
async function loadFileEditor(){if(!selectedBot)return;const r=await api('/api/bot/file/'+selectedBot.user_id+'/'+encodeURIComponent(selectedBot.file_name));if(r&&r.ok)document.getElementById('codeEditor').value=r.content}
async function saveFileContent(rs){if(!selectedBot)return;const r=await api('/api/bot/file',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({user_id:selectedBot.user_id,file_name:selectedBot.file_name,content:document.getElementById('codeEditor').value})});if(r&&r.ok){toast('File saved!');if(rs)await botAction('restart')}else toast((r&&r.error)||'Failed')}
function downloadSelectedBot(){if(selectedBot)location.href='/api/bot/download/'+selectedBot.user_id+'/'+encodeURIComponent(selectedBot.file_name)}
async function deleteSelectedBot(){if(!selectedBot)return;await quickDelete(selectedBot.user_id,selectedBot.file_name);selectedBot=null;switchView('dashboard')}
async function quickDelete(uid,fn){if(!confirm('Delete '+fn+'?'))return;const r=await api('/api/bot/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({user_id:uid,file_name:fn})});if(r){toast(r.ok?'Deleted!':r.error);loadOverview()}}
async function uploadFile(e){e.preventDefault();const fd=new FormData(),f=document.getElementById('uploadFileInput');if(!f.files.length)return;fd.append('file',f.files[0]);fd.append('user_id',document.getElementById('uploadUid').value);const r=await api('/api/upload',{method:'POST',body:fd});if(r){toast(r.ok?r.message:r.error);if(r.ok){f.value='';loadOverview()}}}
async function stopAllBots(){if(!confirm('Stop ALL running bots?'))return;const r=await api('/api/stopall',{method:'POST'});if(r){toast(r.message||'Stopped');loadOverview()}}
async function toggleBotLock(){const r=await api('/api/settings/lock',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({locked:!state.bot_locked})});if(r&&r.ok){toast(r.locked?'Telegram Bot Locked 🔒':'Telegram Bot Unlocked 🔓');loadOverview()}}
async function loadUsers(){
  const r=await api('/api/users');if(!r||!r.ok)return;const q=(document.getElementById('searchInput').value||'').toLowerCase();
  const users=r.users.filter(u=>String(u.user_id).includes(q)||(u.username||'').toLowerCase().includes(q));
  document.getElementById('usersTableBody').innerHTML=users.map(u=>`<tr><td><code>${u.user_id}</code> ${u.is_owner?'👑':u.is_admin?'⭐':''}</td><td>@${esc(u.username||'Unknown')}</td><td><strong>${u.credits}</strong></td><td>${u.sub_expiry?'<span class="st st-on">'+esc(u.sub_expiry)+'</span>':'Free'}</td><td>${u.files_count}/${u.running_count}</td><td>${u.banned?'<span class="st st-off">Banned</span>':'<span class="st st-on">Active</span>'}</td><td style="display:flex;gap:5px;flex-wrap:wrap"><button class="btn btn-g btn-sm" onclick="editUserCredit(${u.user_id})">±Credit</button><button class="btn btn-b btn-sm" onclick="editUserSub(${u.user_id})">Sub</button>${!u.is_owner?`<button class="btn btn-r btn-sm" onclick="toggleBan(${u.user_id},${!u.banned})">${u.banned?'Unban':'Ban'}</button>`:''}${!u.is_owner?`<button class="btn btn-s btn-sm" onclick="toggleAdmin(${u.user_id},${!u.is_admin})">${u.is_admin?'-Admin':'+Admin'}</button>`:''}</td></tr>`).join('');
}
async function editUserCredit(uid){const v=prompt('Credits to add (negative to remove):');if(v===null||!v.trim())return;const amount=parseInt(v);if(!amount)return toast('Invalid');const r=await api('/api/users/credit',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({user_id:uid,amount})});if(r){toast(r.ok?'Balance: '+r.balance:r.error);loadUsers()}}
async function giftCreditsAll(){const amount=parseInt(document.getElementById('bulkCreditAmount').value);if(!amount||amount<1)return toast('Enter 1-1000');if(!confirm('Give '+amount+' credits to ALL?'))return;const r=await api('/api/users/creditall',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({amount})});if(r){toast(r.ok?r.message:r.error);loadUsers()}}
async function editUserSub(uid){const v=prompt('Subscription days (0 to remove):');if(v===null||!v.trim())return;const days=parseInt(v);if(isNaN(days))return toast('Invalid');const r=await api('/api/users/sub',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({user_id:uid,days})});if(r){toast(r.ok?r.message:r.error);loadUsers()}}
async function toggleBan(uid,ban){const r=await api('/api/users/ban',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({user_id:uid,ban})});if(r){toast(r.ok?r.message:r.error);loadUsers();loadOverview()}}
async function toggleAdmin(uid,make_admin){const r=await api('/api/users/admin',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({user_id:uid,make_admin})});if(r){toast(r.ok?r.message:r.error);loadUsers()}}
async function sendBroadcast(){const message=document.getElementById('broadcastMsg').value.trim();if(!message)return toast('Write a message');if(!confirm('Send to ALL users?'))return;const r=await api('/api/broadcast',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message})});if(r&&r.ok){toast('Sending...');pollBroadcast()}else toast((r&&r.error)||'Failed')}
async function pollBroadcast(){const s=await api('/api/broadcast/status');if(!s)return;document.getElementById('broadcastStatus').textContent=`Total: ${s.total} | Sent: ${s.success} | Failed: ${s.failed} ${s.running?'(Sending...)':'(Done)'}`;if(s.running)setTimeout(pollBroadcast,1000)}
async function loadActivityLogs(){const r=await api('/api/logs');if(!r||!r.ok)return;document.getElementById('logsTableBody').innerHTML=r.logs.map(l=>`<tr><td style="color:var(--muted)">${esc(l.timestamp.slice(0,19).replace('T',' '))}</td><td><code>${l.user_id}</code></td><td><strong>${esc(l.action)}</strong></td><td>${esc(l.details)}</td></tr>`).join('')}
async function changePassword(e){e.preventDefault();const r=await api('/api/settings/password',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({current_password:document.getElementById('curPw').value,new_password:document.getElementById('newPw').value})});if(r){toast(r.ok?'Updated!':r.error);if(r.ok){document.getElementById('curPw').value='';document.getElementById('newPw').value=''}}}

loadOverview();setInterval(loadOverview,4000);
setInterval(()=>{if(document.getElementById('view-console').classList.contains('active')&&selectedBot)refreshConsole()},2000);
</script>
</body>
</html>"""


def _safe_bot_path(ctx, uid, filename):
    fname = os.path.basename(filename or "")
    folder = ctx.get_user_folder(uid)
    target = os.path.realpath(os.path.join(folder, fname))
    if not fname or not target.startswith(os.path.realpath(folder) + os.sep):
        return None, None, None
    return folder, fname, target


def _clean_slug(raw):
    return re.sub(r'[^a-z0-9-]', '', (raw or '').strip().lower())


def _safe_site_subpath(sites_dir, slug, rel_path):
    site_root = os.path.realpath(os.path.join(sites_dir, slug))
    target = os.path.realpath(os.path.join(site_root, (rel_path or '').lstrip('/\\')))
    if not (target == site_root or target.startswith(site_root + os.sep)):
        return site_root, None
    return site_root, target


def _dir_size(path):
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except Exception:
                pass
    return total


def _extract_site_zip(ctx, zip_storage, site_dir):
    with tempfile.TemporaryDirectory() as tmpdir:
        zpath = os.path.join(tmpdir, 'site.zip')
        ex_dir = os.path.join(tmpdir, 'extracted')
        os.makedirs(ex_dir, exist_ok=True)
        zip_storage.save(zpath)
        with zipfile.ZipFile(zpath, 'r') as zref:
            ctx.safe_extract_zip(zref, ex_dir)
        src = ex_dir
        if not os.path.exists(os.path.join(ex_dir, 'index.html')):
            entries = [e for e in os.listdir(ex_dir) if e != '__MACOSX']
            if len(entries) == 1 and os.path.isdir(os.path.join(ex_dir, entries[0])):
                src = os.path.join(ex_dir, entries[0])
        for item in os.listdir(src):
            if item == '__MACOSX':
                continue
            s, d = os.path.join(src, item), os.path.join(site_dir, item)
            if os.path.isdir(s):
                shutil.copytree(s, d, dirs_exist_ok=True)
            else:
                shutil.copy2(s, d)


def _web_run_script(ctx, script_path, uid, user_folder, fname, attempt=1):
    if attempt > 3 or not os.path.exists(script_path):
        return
    script_key = f"{uid}_{fname}"
    log_path = os.path.join(ctx.LOGS_DIR, f"{script_key}.log")
    is_js = fname.endswith('.js')
    if not is_js:
        chk = subprocess.run(
            [sys.executable, '-c',
             'import ast, sys; ast.parse(open(sys.argv[1], encoding="utf-8", errors="ignore").read())',
             script_path],
            capture_output=True, text=True, timeout=10
        )
        if chk.returncode != 0:
            with open(log_path, 'w', encoding='utf-8', errors='ignore') as lf:
                lf.write(f"[Syntax Error]\n{chk.stderr}\n")
            return
    cmd = ['node', script_path] if is_js else [sys.executable, script_path]
    log_file = open(log_path, 'w', encoding='utf-8', errors='ignore')
    try:
        proc = subprocess.Popen(cmd, cwd=user_folder, env=ctx.get_safe_env(), start_new_session=True,
                                stdout=log_file, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='ignore')
    except FileNotFoundError:
        log_file.write("Error: Node.js or Python not found.\n")
        log_file.close()
        return
    ctx.bot_scripts[script_key] = {
        'process': proc, 'file_name': fname, 'user_id': uid, 'start_time': datetime.now(),
        'log_file': log_file, 'log_path': log_path, 'script_key': script_key,
        'script_path': script_path, 'type': 'js' if is_js else 'py'
    }
    time.sleep(2)
    if proc.poll() is None:
        ctx.log_action(uid, "SCRIPT_START", f"Started {fname} from Web (PID: {proc.pid})")
    else:
        log_file.close()
        with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
            err = f.read()[-1000:]
        if not is_js:
            m = re.search(r"ModuleNotFoundError: No module named '(.+?)'", err)
            if m:
                pkg = ctx.TELEGRAM_MODULES.get(m.group(1).strip().lower(), m.group(1).strip())
                if pkg:
                    with open(log_path, 'a', encoding='utf-8') as af:
                        af.write(f"\n[Web Panel] Installing {pkg}...\n")
                    if subprocess.run([sys.executable, '-m', 'pip', 'install', pkg], capture_output=True, text=True, timeout=120).returncode == 0:
                        _web_run_script(ctx, script_path, uid, user_folder, fname, attempt + 1)
                        return
        else:
            m = re.search(r"Cannot find module '(.+?)'", err)
            if m:
                mod = m.group(1).strip()
                with open(log_path, 'a', encoding='utf-8') as af:
                    af.write(f"\n[Web Panel] Installing npm {mod}...\n")
                if subprocess.run(['npm', 'install', mod], cwd=user_folder, capture_output=True, text=True, timeout=120).returncode == 0:
                    _web_run_script(ctx, script_path, uid, user_folder, fname, attempt + 1)
                    return
        ctx.cleanup_script(script_key)


def init_web_panel(app, ctx):
    SITES_DIR = os.path.join(ctx.BASE_DIR, 'hosted_sites')
    os.makedirs(SITES_DIR, exist_ok=True)
    ctx.db_exec('''CREATE TABLE IF NOT EXISTS hosted_websites
        (slug TEXT PRIMARY KEY, user_id INTEGER, title TEXT, active INTEGER DEFAULT 1, hits INTEGER DEFAULT 0, created_at TEXT)''')

    row = ctx.db_fetchone("SELECT value FROM settings WHERE key='flask_secret'")
    if row and row[0]:
        app.secret_key = row[0]
    else:
        secret = os.urandom(32).hex()
        ctx.db_exec("INSERT OR REPLACE INTO settings (key, value) VALUES ('flask_secret', ?)", (secret,))
        app.secret_key = secret

    app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024
    app.permanent_session_lifetime = timedelta(days=7)

    def _is_authed():
        return bool(session.get('web_admin'))

    def _require_api_auth():
        return None if _is_authed() else (jsonify({'ok': False, 'error': 'Unauthorized'}), 401)

    def index():
        if not _is_authed():
            return redirect(url_for('web_login'))
        return render_template_string(DASHBOARD_HTML, brand=ctx.BRAND, owner_username=ctx.YOUR_USERNAME,
                                      owner_id=ctx.OWNER_ID, update_channel=ctx.UPDATE_CHANNEL)

    if 'home' in app.view_functions:
        app.view_functions['home'] = index
    else:
        app.add_url_rule('/', 'home', index)

    @app.route('/w/<slug>')
    def serve_site_redirect(slug):
        return redirect(f'/w/{_clean_slug(slug)}/', code=301)

    @app.route('/w/<slug>/', defaults={'subpath': ''})
    @app.route('/w/<slug>/<path:subpath>')
    def serve_hosted_website(slug, subpath):
        clean = _clean_slug(slug)
        if not clean:
            return "Site not found", 404
        row = ctx.db_fetchone("SELECT active FROM hosted_websites WHERE slug = ?", (clean,))
        if not row:
            return "404 - Hosted Website Not Found", 404
        if not row[0]:
            return "<h2 style='font-family:sans-serif;text-align:center;margin-top:60px'>This website is currently offline.</h2>", 503
        site_root, target = _safe_site_subpath(SITES_DIR, clean, subpath)
        if not target:
            return "Forbidden", 403
        if not subpath or os.path.isdir(target):
            rel_index = os.path.join(subpath, 'index.html').lstrip('/\\') if subpath else 'index.html'
            if os.path.exists(os.path.join(site_root, rel_index)):
                if not subpath:
                    ctx.db_exec("UPDATE hosted_websites SET hits = hits + 1 WHERE slug = ?", (clean,))
                return send_from_directory(site_root, rel_index)
            return "index.html not found in this site.", 404
        if os.path.exists(target) and os.path.isfile(target):
            if subpath == 'index.html':
                ctx.db_exec("UPDATE hosted_websites SET hits = hits + 1 WHERE slug = ?", (clean,))
            return send_from_directory(site_root, subpath.lstrip('/\\'))
        return "404 - File Not Found", 404

    @app.route('/login', methods=['GET', 'POST'])
    def web_login():
        if _is_authed():
            return redirect('/')
        ip = request.remote_addr or 'unknown'
        fail_info = _web_fail.get(ip)
        error = None
        if request.method == 'POST':
            if fail_info and fail_info['locked_until'] and fail_info['locked_until'] > datetime.now():
                mins = int((fail_info['locked_until'] - datetime.now()).total_seconds() // 60) + 1
                error = f"Too many wrong attempts. Try again in {mins} minute(s)."
            else:
                pw = (request.form.get('password') or '').strip()
                if ctx.check_admin_password(pw):
                    _web_fail.pop(ip, None)
                    session.permanent = True
                    session['web_admin'] = True
                    ctx.log_action(ctx.OWNER_ID, "WEB_LOGIN", f"Web panel unlocked from {ip}")
                    return redirect('/')
                cnt = (fail_info['count'] if fail_info else 0) + 1
                if cnt >= 5:
                    _web_fail[ip] = {'count': 0, 'locked_until': datetime.now() + timedelta(minutes=3)}
                    error = "Wrong password 5 times. Locked for 3 minutes."
                else:
                    _web_fail[ip] = {'count': cnt, 'locked_until': None}
                    error = f"Invalid admin password ({cnt}/5)."
        return render_template_string(LOGIN_HTML, brand=ctx.BRAND, owner_username=ctx.YOUR_USERNAME, error=error)

    @app.route('/logout')
    def web_logout():
        session.clear()
        return redirect(url_for('web_login'))

    @app.route('/api/overview')
    def api_overview():
        err = _require_api_auth()
        if err:
            return err
        stats = ctx.get_system_stats()
        file_meta, usernames, total_sites = {}, {}, 0
        try:
            conn = sqlite3.connect(ctx.DATABASE_PATH, check_same_thread=False)
            for uid, fn, ut, fs in conn.execute("SELECT user_id, file_name, upload_time, file_size FROM user_files").fetchall():
                file_meta[(uid, fn)] = (ut, fs or 0)
            for uid, uname in conn.execute("SELECT user_id, username FROM active_users").fetchall():
                usernames[uid] = uname
            total_sites = conn.execute("SELECT COUNT(*) FROM hosted_websites").fetchone()[0]
            conn.close()
        except Exception:
            pass
        bots, active_count = [], 0
        for uid, files in list(ctx.user_files.items()):
            for fname, ftype in list(files):
                key = f"{uid}_{fname}"
                running = ctx.is_bot_running_check(key)
                if running:
                    active_count += 1
                info = ctx.bot_scripts.get(key, {})
                pid = info.get('process').pid if (running and info.get('process')) else None
                utime, fsize = file_meta.get((uid, fname), ("", 0))
                if not fsize:
                    fpath = os.path.join(ctx.get_user_folder(uid), fname)
                    if os.path.exists(fpath):
                        fsize = os.path.getsize(fpath)
                bots.append({'user_id': uid, 'username': usernames.get(uid, ''), 'file_name': fname, 'file_type': ftype,
                             'running': running, 'pid': pid, 'upload_time': utime, 'size_str': ctx.format_size(fsize)})
        bots.sort(key=lambda b: (not b['running'], b['user_id'], b['file_name']))
        total = len(bots)
        active_subs = sum(1 for d in list(ctx.user_subscriptions.values()) if d['expiry'] > datetime.now())
        return jsonify({'ok': True, 'bot_locked': bool(getattr(ctx, 'bot_locked', False)), 'stats': stats,
                        'counts': {'total_bots': total, 'active_bots': active_count, 'inactive_bots': total - active_count,
                                   'total_sites': total_sites, 'total_users': len(ctx.active_users),
                                   'active_subs': active_subs, 'banned_count': len(ctx.banned_users)}, 'bots': bots})

    @app.route('/api/sites')
    def api_sites():
        err = _require_api_auth()
        if err:
            return err
        sites = []
        try:
            conn = sqlite3.connect(ctx.DATABASE_PATH, check_same_thread=False)
            rows = conn.execute("SELECT slug, user_id, title, active, hits, created_at FROM hosted_websites ORDER BY created_at DESC").fetchall()
            conn.close()
            for slug, uid, title, active, hits, created in rows:
                sdir = os.path.join(SITES_DIR, slug)
                sites.append({'slug': slug, 'user_id': uid, 'title': title, 'active': bool(active), 'hits': hits or 0,
                              'created_at': created, 'size_str': ctx.format_size(_dir_size(sdir) if os.path.exists(sdir) else 0)})
        except Exception as e:
            return jsonify({'ok': False, 'error': str(e)}), 500
        return jsonify({'ok': True, 'sites': sites})

    @app.route('/api/sites/create', methods=['POST'])
    def api_sites_create():
        err = _require_api_auth()
        if err:
            return err
        slug = _clean_slug(request.form.get('slug'))
        title = (request.form.get('title') or slug).strip()[:80]
        if len(slug) < 2 or slug in RESERVED_SLUGS:
            return jsonify({'ok': False, 'error': 'Invalid or reserved slug (min 2 chars)'}), 400
        if ctx.db_fetchone("SELECT 1 FROM hosted_websites WHERE slug = ?", (slug,)):
            return jsonify({'ok': False, 'error': 'Slug already exists'}), 409
        site_dir = os.path.join(SITES_DIR, slug)
        os.makedirs(site_dir, exist_ok=True)
        f = request.files.get('file')
        try:
            if f and f.filename:
                fname = secure_filename(f.filename) or 'index.html'
                ext = fname.split('.')[-1].lower() if '.' in fname else ''
                if ext == 'zip':
                    _extract_site_zip(ctx, f, site_dir)
                elif ext in ('html', 'htm'):
                    f.save(os.path.join(site_dir, 'index.html'))
                else:
                    shutil.rmtree(site_dir, ignore_errors=True)
                    return jsonify({'ok': False, 'error': 'Upload a .zip or .html file'}), 400
            else:
                with open(os.path.join(site_dir, 'index.html'), 'w', encoding='utf-8') as out:
                    out.write(STARTER_HTML.format(title=html.escape(title), brand=html.escape(ctx.BRAND)))
        except Exception as e:
            shutil.rmtree(site_dir, ignore_errors=True)
            return jsonify({'ok': False, 'error': str(e)}), 400
        ctx.db_exec("INSERT INTO hosted_websites (slug, user_id, title, active, hits, created_at) VALUES (?, ?, ?, 1, 0, ?)",
                    (slug, ctx.OWNER_ID, title, datetime.now().isoformat()))
        ctx.log_action(ctx.OWNER_ID, "SITE_CREATE", f"Created /w/{slug}/")
        return jsonify({'ok': True, 'message': f'Website deployed at /w/{slug}/'})

    @app.route('/api/sites/toggle', methods=['POST'])
    def api_sites_toggle():
        err = _require_api_auth()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        ctx.db_exec("UPDATE hosted_websites SET active = ? WHERE slug = ?", (1 if data.get('active') else 0, _clean_slug(data.get('slug'))))
        return jsonify({'ok': True})

    @app.route('/api/sites/delete', methods=['POST'])
    def api_sites_delete():
        err = _require_api_auth()
        if err:
            return err
        slug = _clean_slug((request.get_json(silent=True) or {}).get('slug'))
        if not slug:
            return jsonify({'ok': False, 'error': 'Invalid slug'}), 400
        shutil.rmtree(os.path.join(SITES_DIR, slug), ignore_errors=True)
        ctx.db_exec("DELETE FROM hosted_websites WHERE slug = ?", (slug,))
        ctx.log_action(ctx.OWNER_ID, "SITE_DELETE", f"Deleted /w/{slug}/")
        return jsonify({'ok': True})

    @app.route('/api/sites/files/<slug>')
    def api_sites_files(slug):
        err = _require_api_auth()
        if err:
            return err
        site_dir = os.path.join(SITES_DIR, _clean_slug(slug))
        if not os.path.exists(site_dir):
            return jsonify({'ok': False, 'error': 'Site not found'}), 404
        ed = {'.html', '.htm', '.css', '.js', '.json', '.txt', '.svg', '.xml', '.md'}
        files = []
        for root, _, fnames in os.walk(site_dir):
            for fn in sorted(fnames):
                full = os.path.join(root, fn)
                files.append({'path': os.path.relpath(full, site_dir).replace('\\', '/'),
                              'size': ctx.format_size(os.path.getsize(full)),
                              'editable': os.path.splitext(fn)[1].lower() in ed})
        files.sort(key=lambda x: x['path'])
        return jsonify({'ok': True, 'files': files})

    @app.route('/api/sites/file', methods=['GET', 'POST'])
    def api_sites_file_rw():
        err = _require_api_auth()
        if err:
            return err
        if request.method == 'GET':
            _, target = _safe_site_subpath(SITES_DIR, _clean_slug(request.args.get('slug')), request.args.get('path', ''))
            if not target or not os.path.isfile(target):
                return jsonify({'ok': False, 'error': 'File not found'}), 404
            with open(target, 'r', encoding='utf-8', errors='replace') as f:
                return jsonify({'ok': True, 'content': f.read(512 * 1024)})
        data = request.get_json(silent=True) or {}
        _, target = _safe_site_subpath(SITES_DIR, _clean_slug(data.get('slug')), data.get('path', ''))
        if not target or not os.path.isfile(target):
            return jsonify({'ok': False, 'error': 'File not found'}), 404
        with open(target, 'w', encoding='utf-8') as f:
            f.write(data.get('content', ''))
        return jsonify({'ok': True})

    @app.route('/api/sites/delete_file', methods=['POST'])
    def api_sites_delete_file():
        err = _require_api_auth()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        _, target = _safe_site_subpath(SITES_DIR, _clean_slug(data.get('slug')), data.get('path', ''))
        if not target or not os.path.isfile(target):
            return jsonify({'ok': False, 'error': 'File not found'}), 404
        os.remove(target)
        return jsonify({'ok': True})

    @app.route('/api/sites/upload_file', methods=['POST'])
    def api_sites_upload_file():
        err = _require_api_auth()
        if err:
            return err
        slug = _clean_slug(request.form.get('slug'))
        sub = (request.form.get('subfolder') or '').strip('/\\ ')
        f = request.files.get('file')
        if not slug or not f or not f.filename:
            return jsonify({'ok': False, 'error': 'Missing slug or file'}), 400
        site_dir = os.path.join(SITES_DIR, slug)
        if not os.path.exists(site_dir):
            return jsonify({'ok': False, 'error': 'Site not found'}), 404
        fname = secure_filename(f.filename) or os.path.basename(f.filename)
        ext = fname.split('.')[-1].lower() if '.' in fname else ''
        if ext not in {'html', 'htm', 'css', 'js', 'json', 'txt', 'svg', 'png', 'jpg', 'jpeg', 'gif', 'webp', 'ico', 'woff', 'woff2', 'zip'}:
            return jsonify({'ok': False, 'error': f'Unsupported type: .{ext}'}), 400
        rel_dest = os.path.join(sub, fname) if sub else fname
        _, target = _safe_site_subpath(SITES_DIR, slug, rel_dest)
        if not target:
            return jsonify({'ok': False, 'error': 'Invalid path'}), 400
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if ext == 'zip':
            _extract_site_zip(ctx, f, os.path.dirname(target))
            return jsonify({'ok': True, 'message': 'ZIP extracted into website'})
        f.save(target)
        return jsonify({'ok': True, 'message': f'Uploaded {rel_dest}'})

    @app.route('/api/bot/console/<int:uid>/<path:filename>')
    def api_bot_console(uid, filename):
        err = _require_api_auth()
        if err:
            return err
        _, fname, _ = _safe_bot_path(ctx, uid, filename)
        if not fname:
            return jsonify({'ok': False, 'error': 'Invalid filename'}), 400
        key = f"{uid}_{fname}"
        running = ctx.is_bot_running_check(key)
        info = ctx.bot_scripts.get(key, {})
        pid = info.get('process').pid if (running and info.get('process')) else None
        uptime_str, cpu_str, mem_str = "0s", "0%", "0 MB"
        if running and pid:
            if info.get('start_time'):
                uptime_str = str(datetime.now() - info['start_time']).split('.')[0]
            try:
                p = psutil.Process(pid)
                cpu_str, mem_str = f"{p.cpu_percent(interval=0.05):.1f}%", ctx.format_size(p.memory_info().rss)
            except Exception:
                pass
        disk = psutil.disk_usage('/')
        log_path = os.path.join(ctx.LOGS_DIR, f"{key}.log")
        logs = ""
        if os.path.exists(log_path):
            try:
                with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
                    logs = f.read()[-12000:]
            except Exception:
                pass
        return jsonify({'ok': True, 'running': running, 'pid': pid, 'uptime': uptime_str, 'cpu_str': cpu_str, 'mem_str': mem_str,
                        'disk_str': f"{ctx.format_size(disk.used)} / {ctx.format_size(disk.total)}",
                        'file_type': fname.split('.')[-1].lower() if '.' in fname else '', 'logs': logs})

    @app.route('/api/bot/start', methods=['POST'])
    def api_bot_start():
        err = _require_api_auth()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        try:
            uid = int(data.get('user_id'))
        except Exception:
            return jsonify({'ok': False, 'error': 'Invalid user_id'}), 400
        user_folder, fname, script_path = _safe_bot_path(ctx, uid, data.get('file_name'))
        if not script_path or not os.path.exists(script_path):
            return jsonify({'ok': False, 'error': 'File not found'}), 404
        if ctx.is_bot_running(uid, fname):
            return jsonify({'ok': False, 'error': 'Already running'})
        if not fname.endswith(('.py', '.js')):
            return jsonify({'ok': False, 'error': 'Only .py and .js scripts can run'}), 400
        threading.Thread(target=_web_run_script, args=(ctx, script_path, uid, user_folder, fname), daemon=True).start()
        return jsonify({'ok': True, 'message': f'Starting {fname}...'})

    @app.route('/api/bot/stop', methods=['POST'])
    def api_bot_stop():
        err = _require_api_auth()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        try:
            uid = int(data.get('user_id'))
        except Exception:
            return jsonify({'ok': False, 'error': 'Invalid user_id'}), 400
        _, fname, _ = _safe_bot_path(ctx, uid, data.get('file_name'))
        key = f"{uid}_{fname}"
        info = ctx.bot_scripts.get(key)
        if not info:
            return jsonify({'ok': False, 'error': 'Script not running'})
        ctx.kill_process_tree(info)
        ctx.cleanup_script(key)
        ctx.log_action(ctx.OWNER_ID, "WEB_STOP", f"Stopped {uid}/{fname}")
        return jsonify({'ok': True, 'message': f'Stopped {fname}'})

    @app.route('/api/bot/restart', methods=['POST'])
    def api_bot_restart():
        err = _require_api_auth()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        try:
            uid = int(data.get('user_id'))
        except Exception:
            return jsonify({'ok': False, 'error': 'Invalid user_id'}), 400
        user_folder, fname, script_path = _safe_bot_path(ctx, uid, data.get('file_name'))
        if not script_path or not os.path.exists(script_path):
            return jsonify({'ok': False, 'error': 'File not found'}), 404
        if not fname.endswith(('.py', '.js')):
            return jsonify({'ok': False, 'error': 'Unsupported type'}), 400
        key = f"{uid}_{fname}"
        if key in ctx.bot_scripts:
            ctx.kill_process_tree(ctx.bot_scripts[key])
            ctx.cleanup_script(key)
            time.sleep(0.5)
        threading.Thread(target=_web_run_script, args=(ctx, script_path, uid, user_folder, fname), daemon=True).start()
        ctx.log_action(ctx.OWNER_ID, "WEB_RESTART", f"Restarted {uid}/{fname}")
        return jsonify({'ok': True, 'message': f'Restarting {fname}...'})

    @app.route('/api/bot/clear_logs', methods=['POST'])
    def api_clear_logs():
        err = _require_api_auth()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        try:
            uid = int(data.get('user_id'))
        except Exception:
            return jsonify({'ok': False}), 400
        _, fname, _ = _safe_bot_path(ctx, uid, data.get('file_name'))
        lp = os.path.join(ctx.LOGS_DIR, f"{uid}_{fname}.log")
        if os.path.exists(lp):
            with open(lp, 'w', encoding='utf-8') as f:
                f.write('')
        return jsonify({'ok': True})

    @app.route('/api/bot/file/<int:uid>/<path:filename>', methods=['GET'])
    def api_get_file(uid, filename):
        err = _require_api_auth()
        if err:
            return err
        _, _, fpath = _safe_bot_path(ctx, uid, filename)
        if not fpath or not os.path.exists(fpath):
            return jsonify({'ok': False, 'error': 'File not found'}), 404
        with open(fpath, 'r', encoding='utf-8', errors='replace') as f:
            return jsonify({'ok': True, 'content': f.read(512 * 1024)})

    @app.route('/api/bot/file', methods=['POST'])
    def api_save_file():
        err = _require_api_auth()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        try:
            uid = int(data.get('user_id'))
        except Exception:
            return jsonify({'ok': False, 'error': 'Invalid user_id'}), 400
        _, fname, fpath = _safe_bot_path(ctx, uid, data.get('file_name'))
        if not fpath or not os.path.exists(fpath):
            return jsonify({'ok': False, 'error': 'File not found'}), 404
        with open(fpath, 'w', encoding='utf-8') as f:
            f.write(data.get('content', ''))
        ctx.save_user_file_db(uid, fname, fname.split('.')[-1].lower() if '.' in fname else '', os.path.getsize(fpath))
        ctx.log_action(ctx.OWNER_ID, "WEB_EDIT", f"Edited {uid}/{fname}")
        return jsonify({'ok': True})

    @app.route('/api/bot/download/<int:uid>/<path:filename>')
    def api_download_file(uid, filename):
        if not _is_authed():
            return redirect(url_for('web_login'))
        _, fname, fpath = _safe_bot_path(ctx, uid, filename)
        if not fpath or not os.path.exists(fpath):
            return "File not found", 404
        return send_file(fpath, as_attachment=True, download_name=fname)

    @app.route('/api/bot/delete', methods=['POST'])
    def api_delete_file():
        err = _require_api_auth()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        try:
            uid = int(data.get('user_id'))
        except Exception:
            return jsonify({'ok': False, 'error': 'Invalid user_id'}), 400
        _, fname, fpath = _safe_bot_path(ctx, uid, data.get('file_name'))
        if not fpath:
            return jsonify({'ok': False, 'error': 'Invalid path'}), 400
        key = f"{uid}_{fname}"
        if key in ctx.bot_scripts:
            ctx.kill_process_tree(ctx.bot_scripts[key])
            ctx.cleanup_script(key)
        if os.path.exists(fpath):
            os.remove(fpath)
        if uid in ctx.user_files:
            ctx.user_files[uid] = [(n, t) for n, t in ctx.user_files[uid] if n != fname]
        ctx.remove_user_file_db(uid, fname)
        return jsonify({'ok': True})

    @app.route('/api/upload', methods=['POST'])
    def api_upload():
        err = _require_api_auth()
        if err:
            return err
        f = request.files.get('file')
        if not f or not f.filename:
            return jsonify({'ok': False, 'error': 'No file selected'}), 400
        try:
            uid = int(request.form.get('user_id') or ctx.OWNER_ID)
        except Exception:
            uid = ctx.OWNER_ID
        fname = secure_filename(f.filename) or os.path.basename(f.filename)
        fext = fname.split('.')[-1].lower() if '.' in fname else ''
        if fext not in ['py', 'js', 'zip', 'json', 'txt', 'env', 'yml', 'yaml']:
            return jsonify({'ok': False, 'error': f'Unsupported file type: .{fext}'}), 400
        user_folder = ctx.get_user_folder(uid)
        if uid not in ctx.user_files:
            ctx.user_files[uid] = []
        if fext == 'zip':
            with tempfile.NamedTemporaryFile(delete=False, suffix='.zip') as tmp:
                f.save(tmp.name)
                tmp_path = tmp.name
            try:
                with zipfile.ZipFile(tmp_path, 'r') as zref:
                    ctx.safe_extract_zip(zref, user_folder)
                extracted = 0
                for _, _, files in os.walk(user_folder):
                    for ef in files:
                        if ef.endswith(('.py', '.js')):
                            ef_ext = ef.split('.')[-1]
                            ctx.user_files[uid] = [(n, t) for n, t in ctx.user_files[uid] if n != ef]
                            ctx.user_files[uid].append((ef, ef_ext))
                            ctx.save_user_file_db(uid, ef, ef_ext, 0)
                            extracted += 1
                os.unlink(tmp_path)
                return jsonify({'ok': True, 'message': f'ZIP extracted ({extracted} scripts registered)'})
            except Exception as e:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
                return jsonify({'ok': False, 'error': str(e)}), 400
        dest = os.path.join(user_folder, fname)
        f.save(dest)
        ctx.user_files[uid] = [(n, t) for n, t in ctx.user_files[uid] if n != fname]
        ctx.user_files[uid].append((fname, fext))
        ctx.save_user_file_db(uid, fname, fext, os.path.getsize(dest))
        return jsonify({'ok': True, 'message': f'Uploaded {fname}'})

    @app.route('/api/stopall', methods=['POST'])
    def api_stopall():
        err = _require_api_auth()
        if err:
            return err
        stopped = 0
        for key in list(ctx.bot_scripts.keys()):
            try:
                ctx.kill_process_tree(ctx.bot_scripts[key])
                ctx.cleanup_script(key)
                stopped += 1
            except Exception:
                pass
        return jsonify({'ok': True, 'message': f'Stopped {stopped} running bot(s)'})

    @app.route('/api/users')
    def api_users():
        err = _require_api_auth()
        if err:
            return err
        try:
            conn = sqlite3.connect(ctx.DATABASE_PATH, check_same_thread=False)
            db_users = conn.execute("SELECT user_id, username FROM active_users ORDER BY last_seen DESC").fetchall()
            cred_map = dict(conn.execute("SELECT user_id, balance FROM credits").fetchall())
            conn.close()
        except Exception as e:
            return jsonify({'ok': False, 'error': str(e)}), 500
        rows = []
        for uid, uname in db_users:
            sub = ctx.user_subscriptions.get(uid)
            rows.append({
                'user_id': uid, 'username': uname or 'Unknown', 'credits': cred_map.get(uid, 0),
                'sub_expiry': sub['expiry'].strftime('%Y-%m-%d') if (sub and sub['expiry'] > datetime.now()) else None,
                'files_count': ctx.get_user_file_count(uid),
                'running_count': len([k for k in ctx.user_running_keys(uid) if ctx.is_bot_running_check(k)]),
                'banned': uid in ctx.banned_users, 'is_admin': uid in ctx.admin_ids, 'is_owner': uid == ctx.OWNER_ID
            })
        return jsonify({'ok': True, 'users': rows})

    @app.route('/api/users/credit', methods=['POST'])
    def api_user_credit():
        err = _require_api_auth()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        try:
            uid, amount = int(data.get('user_id')), int(data.get('amount'))
            assert amount != 0
        except Exception:
            return jsonify({'ok': False, 'error': 'Invalid user_id or amount'}), 400
        ctx.add_credits(uid, amount)
        bal = ctx.get_credits(uid)
        ctx.log_action(ctx.OWNER_ID, "WEB_CREDITS", f"{amount:+d} -> {uid}")
        if amount > 0:
            try:
                ctx.bot.send_message(uid, f"💰 <b>{amount}</b> credits added to your account!\nBalance: <b>{bal}</b>")
            except Exception:
                pass
        return jsonify({'ok': True, 'balance': bal})

    @app.route('/api/users/creditall', methods=['POST'])
    def api_user_creditall():
        err = _require_api_auth()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        try:
            amount = int(data.get('amount'))
            assert 1 <= amount <= 1000
        except Exception:
            return jsonify({'ok': False, 'error': 'Amount must be 1-1000'}), 400
        targets = ctx.credit_targets()
        ctx.add_credits_bulk(targets, amount)
        ctx.log_action(ctx.OWNER_ID, "WEB_CREDITS_ALL", f"{amount} -> {len(targets)} users")

        def _notify():
            for t in targets:
                try:
                    ctx.bot.send_message(t, f"🎁 <b>{amount}</b> credits were added to your account for free!\nOpen 👤 My Account to see your balance.")
                except Exception:
                    pass
                time.sleep(0.05)
        threading.Thread(target=_notify, daemon=True).start()
        return jsonify({'ok': True, 'message': f'Added {amount} credits to {len(targets)} users!'})

    @app.route('/api/users/ban', methods=['POST'])
    def api_user_ban():
        err = _require_api_auth()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        try:
            uid, ban = int(data.get('user_id')), bool(data.get('ban'))
        except Exception:
            return jsonify({'ok': False, 'error': 'Invalid parameters'}), 400
        if uid == ctx.OWNER_ID:
            return jsonify({'ok': False, 'error': 'Cannot ban owner'}), 400
        if ban:
            ctx.banned_users.add(uid)
            ctx.db_exec('INSERT OR IGNORE INTO banned_users (user_id) VALUES (?)', (uid,))
            for key in ctx.user_running_keys(uid):
                try:
                    ctx.kill_process_tree(ctx.bot_scripts[key])
                    ctx.cleanup_script(key)
                except Exception:
                    pass
            return jsonify({'ok': True, 'message': f'Banned {uid}'})
        ctx.banned_users.discard(uid)
        ctx.db_exec('DELETE FROM banned_users WHERE user_id = ?', (uid,))
        return jsonify({'ok': True, 'message': f'Unbanned {uid}'})

    @app.route('/api/users/sub', methods=['POST'])
    def api_user_sub():
        err = _require_api_auth()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        try:
            uid, days = int(data.get('user_id')), int(data.get('days'))
        except Exception:
            return jsonify({'ok': False, 'error': 'Invalid parameters'}), 400
        if days <= 0:
            ctx.user_subscriptions.pop(uid, None)
            ctx.db_exec('DELETE FROM subscriptions WHERE user_id = ?', (uid,))
            return jsonify({'ok': True, 'message': f'Removed subscription for {uid}'})
        expiry = datetime.now() + timedelta(days=days)
        ctx.user_subscriptions[uid] = {'expiry': expiry}
        ctx.save_subscription(uid, expiry)
        try:
            ctx.bot.send_message(uid, f"🎉 You have been subscribed for {days} days!")
        except Exception:
            pass
        return jsonify({'ok': True, 'message': f'Subscribed {uid} for {days} days'})

    @app.route('/api/users/admin', methods=['POST'])
    def api_user_admin():
        err = _require_api_auth()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        try:
            uid, make_admin = int(data.get('user_id')), bool(data.get('make_admin'))
        except Exception:
            return jsonify({'ok': False, 'error': 'Invalid parameters'}), 400
        if uid == ctx.OWNER_ID:
            return jsonify({'ok': False, 'error': 'Cannot modify owner'}), 400
        if make_admin:
            ctx.admin_ids.add(uid)
            ctx.db_exec('INSERT OR IGNORE INTO admins (user_id) VALUES (?)', (uid,))
            return jsonify({'ok': True, 'message': f'{uid} is now Admin'})
        ctx.admin_ids.discard(uid)
        ctx.db_exec('DELETE FROM admins WHERE user_id = ?', (uid,))
        return jsonify({'ok': True, 'message': f'{uid} removed from Admins'})

    @app.route('/api/broadcast', methods=['POST'])
    def api_broadcast():
        err = _require_api_auth()
        if err:
            return err
        if _broadcast_state['running']:
            return jsonify({'ok': False, 'error': 'Broadcast already running'}), 409
        text = ((request.get_json(silent=True) or {}).get('message') or '').strip()
        if not text:
            return jsonify({'ok': False, 'error': 'Empty message'}), 400
        targets = list(ctx.active_users)
        _broadcast_state.update({'running': True, 'total': len(targets), 'success': 0, 'failed': 0, 'done': False})

        def _send():
            formatted = f"╔══════════════════════════════════════╗\n║      📢 <b>{ctx.BRAND} 🦁 BROADCAST</b> 📢    ║\n╠══════════════════════════════════════╣\n\n{text}\n\n╚══════════════════════════════════════╝"
            for uid in targets:
                try:
                    ctx.bot.send_message(uid, formatted, parse_mode='HTML')
                    _broadcast_state['success'] += 1
                except Exception:
                    _broadcast_state['failed'] += 1
                time.sleep(0.05)
            _broadcast_state['running'] = False
            _broadcast_state['done'] = True
            ctx.log_action(ctx.OWNER_ID, "WEB_BROADCAST", f"Sent to {_broadcast_state['success']}/{len(targets)}")

        threading.Thread(target=_send, daemon=True).start()
        return jsonify({'ok': True})

    @app.route('/api/broadcast/status')
    def api_broadcast_status():
        err = _require_api_auth()
        if err:
            return err
        return jsonify(_broadcast_state)

    @app.route('/api/logs')
    def api_logs():
        err = _require_api_auth()
        if err:
            return err
        try:
            conn = sqlite3.connect(ctx.DATABASE_PATH, check_same_thread=False)
            rows = conn.execute("SELECT user_id, action, details, timestamp FROM bot_logs ORDER BY id DESC LIMIT 50").fetchall()
            conn.close()
            return jsonify({'ok': True, 'logs': [{'user_id': r[0], 'action': r[1], 'details': r[2], 'timestamp': r[3]} for r in rows]})
        except Exception:
            return jsonify({'ok': True, 'logs': []})

    @app.route('/api/settings/lock', methods=['POST'])
    def api_lock():
        err = _require_api_auth()
        if err:
            return err
        locked = bool((request.get_json(silent=True) or {}).get('locked'))
        ctx.bot_locked = locked
        ctx.log_action(ctx.OWNER_ID, "WEB_LOCK", f"Bot locked={locked}")
        return jsonify({'ok': True, 'locked': locked})

    @app.route('/api/settings/password', methods=['POST'])
    def api_password():
        err = _require_api_auth()
        if err:
            return err
        data = request.get_json(silent=True) or {}
        cur, new_pw = (data.get('current_password') or '').strip(), (data.get('new_password') or '').strip()
        if not ctx.check_admin_password(cur):
            return jsonify({'ok': False, 'error': 'Current password is incorrect'}), 400
        if len(new_pw) < 6:
            return jsonify({'ok': False, 'error': 'New password must be at least 6 characters'}), 400
        ctx.db_exec("INSERT OR REPLACE INTO settings (key, value) VALUES ('admin_pass', ?)", (ctx.make_pass_hash(new_pw),))
        ctx.admin_sessions.clear()
        ctx.log_action(ctx.OWNER_ID, "WEB_PASS", "Admin password changed from web panel")
        return jsonify({'ok': True})