#!/usr/bin/env python3
"""Flash Fiber ISP - web application (Python standard library only).

Run:  python app.py            -> http://127.0.0.1:8017
RADIUS/MikroTik and payment-provider checks are simulated /
manual-verification adapters until real credentials are configured.
Session: 45 minutes of inactivity signs the user out; logout ends the
session on the server immediately and pages are served no-store, so the
browser Back button after logout shows the sign-in page, never a
logged-in screen.
"""
import csv
import html
import io
import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

import flashfiber as ff

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("FLASHFIBER_DB", os.path.join(BASE, "data", "flash_fiber.db"))
PORT = int(os.environ.get("PORT", "8017"))
SESSIONS = {}  # DB opened below
LEAD_HITS = {}  # ip -> [timestamps], public form rate limit

ICONS = {
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.2 3.4-5 6.5-5s5.7 1.8 6.5 5"/><circle cx="17.5" cy="9" r="2.5"/><path d="M16 15.2c2.6.2 4.7 1.9 5.4 4.8"/>',
    "plus": '<circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/>',
    "box": '<path d="M12 2.7 21 7.5v9L12 21.3 3 16.5v-9Z"/><path d="M3 7.5 12 12l9-4.5M12 12v9.3"/>',
    "building": '<rect x="5" y="3" width="14" height="18" rx="1"/><path d="M9 7h2m2 0h2M9 11h2m2 0h2M9 15h2m2 0h2M10 21v-3h4v3"/>',
    "receipt": '<path d="M6 2.5h12V21l-2-1.4-2 1.4-2-1.4-2 1.4-2-1.4L6 21Z"/><path d="M9 7h6M9 11h6M9 15h4"/>',
    "card": '<rect x="2.5" y="5" width="19" height="14" rx="2"/><path d="M2.5 10h19M6 15h4"/>',
    "bolt": '<path d="M13 2 4.5 13.5H11L9.5 22 19 10h-6.5Z"/>',
    "signal": '<path d="M4 20v-6M9 20V10M14 20V6M19 20V3"/>',
    "cube": '<path d="M12 2.7 21 7.5v9L12 21.3 3 16.5v-9Z"/><path d="m3.5 7.3 8.5 4.7 8.5-4.7"/>',
    "alert": '<path d="M12 3 22 20H2Z"/><path d="M12 10v4.5M12 17.5v.5"/>',
    "store": '<path d="M4 10v10h16V10M3 6.5 5 3h14l2 3.5c0 2-1.6 3.5-3.5 3.5S14 8.7 14 7c0 1.7-1 3-2 3s-2-1.3-2-3c0 1.7-1.6 3-3.5 3S3 8.5 3 6.5Z"/><path d="M9.5 20v-5h5v5"/>',
    "mail": '<rect x="2.5" y="5" width="19" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
    "chart": '<path d="M3 3v18h18"/><path d="M8 17v-6M13 17V7M18 17v-9"/>',
    "shield": '<path d="M12 2.5 20 5.5v6c0 5-3.4 8.4-8 10-4.6-1.6-8-5-8-10v-6Z"/><path d="m8.8 12 2.2 2.2 4.2-4.4"/>',
    "id": '<rect x="2.5" y="5" width="19" height="14" rx="2"/><circle cx="8" cy="11" r="2.2"/><path d="M5 17c.6-1.8 1.7-2.7 3-2.7s2.4.9 3 2.7M14.5 9.5H19M14.5 13.5H19"/>',
    "gear": '<circle cx="12" cy="12" r="3.2"/><path d="M12 2.8v3M12 18.2v3M2.8 12h3M18.2 12h3M5.5 5.5l2.1 2.1M16.4 16.4l2.1 2.1M18.5 5.5l-2.1 2.1M7.6 16.4l-2.1 2.1"/>',
}


def icon(name, size=19):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
            f'stroke="currentColor" stroke-width="1.9" stroke-linecap="round" '
            f'stroke-linejoin="round">{ICONS.get(name, ICONS["grid"])}</svg>')


def esc(value):
    return html.escape("" if value is None else str(value), quote=True)


def money(value):
    return "PKR " + f"{int(value or 0):,}"


def badge(text):
    t = str(text or "").lower()
    cls = "b-grey"
    if t in ("active", "paid", "verified", "online", "up", "sent",
             "sent_simulated", "complete", "approved", "restored", "in_stock"):
        cls = "b-green"
    elif t in ("pending", "partial", "scheduled", "open", "degraded", "new",
               "survey", "issued"):
        cls = "b-amber"
    elif t in ("suspended", "unpaid", "rejected", "reversed", "faulty",
               "terminated", "failed", "kicked", "written_off", "lost"):
        cls = "b-red"
    elif t in ("converted", "closed", "opted_out", "cancelled", "stopped"):
        cls = "b-blue"
    label = str(text).replace("_", " ").title()
    if t == "sent_simulated":
        label = "Sent (simulated)"
    return f'<span class="badge {cls}">{esc(label)}</span>'


CSS = """
*{box-sizing:border-box}body{margin:0;font-family:Inter,'Segoe UI',Arial,sans-serif;
background:#f3f6fb;color:#12233d}
a{color:#2563eb;text-decoration:none}a:hover{text-decoration:underline}
.sidebar{position:fixed;left:0;top:0;bottom:0;width:250px;overflow-y:auto;
background:linear-gradient(180deg,#0b1f3a,#0a1830);color:#dbe7f7;padding:20px 14px}
.logo{display:flex;gap:11px;align-items:center;padding:2px 6px 16px;
border-bottom:1px solid rgba(255,255,255,.13)}
.logo-mark{width:42px;height:42px;border-radius:11px;flex:none;color:#fff;
background:linear-gradient(135deg,#2563eb,#1d4ed8);display:flex;align-items:center;
justify-content:center;box-shadow:inset 0 0 0 2px rgba(255,255,255,.18)}
.logo b{font-size:19px;color:#fff;display:block;line-height:1.1}
.logo span{font-size:10px;letter-spacing:4px;color:#fb923c;font-weight:800}
.role-tag{font-size:10.5px;letter-spacing:1.4px;color:#8fb3e8;font-weight:800;
margin:16px 8px 8px;text-transform:uppercase}
.nav a{display:flex;gap:11px;align-items:center;color:#c7d8f2;padding:9.5px 11px;
border-radius:10px;font-size:14px;font-weight:600;margin:1px 0}
.nav a:hover{background:rgba(255,255,255,.08);text-decoration:none;color:#fff}
.nav a.on{background:#2563eb;color:#fff;box-shadow:0 6px 16px rgba(37,99,235,.4)}
.userbox{margin-top:18px;background:rgba(255,255,255,.07);border-radius:14px;
padding:13px;display:flex;gap:10px;align-items:center}
.avatar{width:38px;height:38px;border-radius:50%;background:#ea580c;color:#fff;
display:flex;align-items:center;justify-content:center;font-weight:800;flex:none}
.userbox b{color:#fff;font-size:13.5px;display:block}.userbox span{font-size:12px;color:#9db9dd}
.userbox a{margin-left:auto;color:#9db9dd}
.main{margin-left:250px;padding:26px 32px 50px;max-width:1500px}
.top{display:flex;justify-content:space-between;align-items:flex-start;gap:18px;flex-wrap:wrap}
h1{font-size:29px;margin:0;color:#0b1f3a}h2{font-size:18px;margin:0 0 6px;color:#0b1f3a}
h3{font-size:15px;margin:0 0 8px}.sub{color:#64748b;margin:5px 0 0;font-size:14px}
.search{display:flex;gap:9px}.search input{width:290px}
input,select,textarea{padding:10px 12px;border:1.5px solid #d5e0ef;border-radius:10px;
font:inherit;font-size:14px;background:#fff;width:100%}
input:focus,select:focus,textarea:focus{outline:2px solid #93c5fd;border-color:#2563eb}
.btn{display:inline-flex;align-items:center;gap:7px;background:#2563eb;color:#fff;
border:0;padding:10px 17px;border-radius:10px;font-weight:700;font-size:14px;cursor:pointer}
.btn:hover{background:#1d4ed8}.btn.orange{background:#ea580c}.btn.orange:hover{background:#c2410c}
.btn.ghost{background:#fff;color:#1e3a5f;border:1.5px solid #d5e0ef}
.btn.small{padding:6px 11px;font-size:12.5px;border-radius:8px}
.btn.red{background:#dc2626}.btn.green{background:#059669}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin:22px 0}
.kpi{background:#fff;border:1px solid #e2eaf5;border-radius:16px;padding:18px;
box-shadow:0 2px 10px rgba(11,31,58,.04)}
.kpi .lab{font-size:11px;letter-spacing:1.1px;color:#64748b;font-weight:800;text-transform:uppercase}
.kpi .val{font-size:29px;font-weight:850;color:#0b1f3a;margin:5px 0 3px}
.kpi .hint{font-size:12.5px;color:#64748b}
.chip{width:40px;height:40px;border-radius:11px;display:flex;align-items:center;
justify-content:center;margin-bottom:10px}
.c-blue{background:#dbeafe;color:#2563eb}.c-green{background:#d1fae5;color:#059669}
.c-amber{background:#fef3c7;color:#d97706}.c-orange{background:#ffedd5;color:#ea580c}
.grid2{display:grid;grid-template-columns:2fr 1fr;gap:16px}
.card{background:#fff;border:1px solid #e2eaf5;border-radius:16px;padding:20px;
margin:16px 0;box-shadow:0 2px 10px rgba(11,31,58,.04)}
table{width:100%;border-collapse:collapse;font-size:13.5px}
th{text-align:left;color:#64748b;font-size:11px;letter-spacing:.8px;text-transform:uppercase;
padding:9px 8px;border-bottom:2px solid #e2eaf5;white-space:nowrap}
td{padding:9.5px 8px;border-bottom:1px solid #eef2f8;vertical-align:top}
tr:hover td{background:#f8fbff}
.badge{display:inline-block;padding:3px 9px;border-radius:99px;font-size:11.5px;font-weight:750;white-space:nowrap}
.b-green{background:#d1fae5;color:#065f46}.b-amber{background:#fef3c7;color:#92400e}
.b-red{background:#fee2e2;color:#991b1b}.b-blue{background:#dbeafe;color:#1e40af}
.b-grey{background:#e5e7eb;color:#374151}
.form{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:12px}
.form label{font-size:12px;font-weight:700;color:#475569;display:block}
.form label input,.form label select,.form label textarea{margin-top:5px}
.form .wide{grid-column:span 2}.form .full{grid-column:1/-1}
.flash{padding:13px 17px;border-radius:12px;margin:18px 0;font-weight:650;font-size:14px}
.flash.ok{background:#d1fae5;color:#065f46}.flash.err{background:#fee2e2;color:#991b1b}
.note{background:#eff6ff;border:1px solid #bfdbfe;color:#1e40af;border-radius:12px;
padding:13px 16px;font-size:13.5px;margin:14px 0}
.warn{background:#fff7ed;border-color:#fed7aa;color:#9a3412}
.bars{display:flex;align-items:flex-end;gap:9px;height:170px;padding-top:16px}
.bar{flex:1;border-radius:7px 7px 3px 3px;background:#2563eb;min-height:5px;position:relative}
.bar.hot{background:#ea580c}.bar span{position:absolute;bottom:-21px;left:50%;
transform:translateX(-50%);font-size:10px;color:#94a3b8;white-space:nowrap}
.hbar{display:grid;grid-template-columns:130px 1fr 90px;gap:12px;align-items:center;
margin:11px 0;font-size:13.5px}
.track{height:11px;background:#e8eef7;border-radius:99px;overflow:hidden}
.fill{height:100%;border-radius:99px}
.alert-row{display:flex;gap:12px;padding:12px 0;border-bottom:1px solid #eef2f8;font-size:14px}
.empty{color:#94a3b8;padding:22px;text-align:center;font-size:14px}
.login-wrap{min-height:100vh;display:flex;align-items:center;justify-content:center;
background:linear-gradient(135deg,#0b1f3a,#123a75 55%,#ea580c 140%);padding:20px}
.login{background:#fff;border-radius:22px;padding:36px;width:430px;max-width:100%;
box-shadow:0 30px 70px rgba(0,0,0,.35)}
.login .logo{border:0;padding:0 0 8px}.login .logo b{color:#0b1f3a}
font-size:12.5px;color:#475569;margin-top:18px;line-height:1.75}
.kpi{display:block;color:inherit}.kpi:hover{text-decoration:none;
border-color:#93c5fd;box-shadow:0 8px 22px rgba(37,99,235,.13)}
.top-actions{display:flex;gap:10px;flex-wrap:wrap;margin:18px 0 4px}
.filter-row{display:flex;gap:10px;flex-wrap:wrap;align-items:end;
background:#fff;border:1px solid #e2eaf5;border-radius:16px;padding:16px;
margin:16px 0}.filter-row label{font-size:12px;font-weight:700;color:#475569}
.filter-row input,.filter-row select{margin-top:5px;min-width:150px}
dialog{border:0;border-radius:18px;padding:0;width:760px;max-width:94vw;
box-shadow:0 30px 70px rgba(11,31,58,.35)}
dialog::backdrop{background:rgba(11,31,58,.55)}
.dlg{padding:24px}.dlg h2{margin-bottom:4px}
.dlg-actions{display:flex;gap:10px;justify-content:flex-end;margin-top:18px}
.menu{position:relative;display:inline-block}
.menu summary{list-style:none;cursor:pointer}
.menu summary::-webkit-details-marker{display:none}
.menu-items{position:absolute;right:0;z-index:30;background:#fff;
border:1px solid #e2eaf5;border-radius:12px;box-shadow:0 16px 40px
rgba(11,31,58,.18);padding:8px;min-width:210px;display:grid;gap:4px}
.menu-items a,.menu-items button{display:block;width:100%;text-align:left;
background:none;border:0;padding:9px 11px;border-radius:8px;font:inherit;
font-size:13.5px;font-weight:600;color:#1e3a5f;cursor:pointer}
.menu-items a:hover,.menu-items button:hover{background:#eff6ff;
text-decoration:none}
.menu-items .danger{color:#dc2626}
.split-billing{display:grid;grid-template-columns:380px 1fr;gap:16px;
align-items:start}
.result-row{display:block;width:100%;text-align:left;background:#fff;
border:1px solid #e2eaf5;border-radius:12px;padding:12px 14px;margin:8px 0;
cursor:pointer;font:inherit}.result-row:hover{border-color:#93c5fd}
.result-row b{color:#0b1f3a}.pend{color:#dc2626;font-weight:800}
@media(max-width:1000px){.split-billing{grid-template-columns:1fr}}
@media(max-width:1000px){.kpis{grid-template-columns:repeat(2,1fr)}.grid2{grid-template-columns:1fr}
.form{grid-template-columns:1fr 1fr}.sidebar{width:210px}.main{margin-left:210px;padding:20px}}
"""



SEED = os.environ.get("FLASHFIBER_SEED", "1") != "0"
DB = ff.open_db(DB_PATH, seed=SEED)
LOCK = threading.RLock()
SESSION_IDLE = 45 * 60  # 45 minutes of inactivity signs the user out


def can(user, action):
    return user and user["role"] in ff.ACTION_ROLES.get(action, set())


def table(headers, rows):
    if not rows:
        return '<div class="empty">Nothing here yet.</div>'
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>"
                   for r in rows)
    return f"<table><tr>{head}</tr>{body}</table>"


def kpis(items):
    """KPI boxes. A 5th tuple item is a link: clicking the box opens the
    corresponding screen with the matching filter already applied."""
    chips = ["c-blue", "c-green", "c-amber", "c-orange"]
    out = []
    for i, item in enumerate(items):
        label, value, hint, ic = item[:4]
        href = item[4] if len(item) > 4 else ""
        inner = (f'<div class="chip {chips[i % 4]}">{icon(ic, 20)}</div>'
                 f'<div class="lab">{esc(label)}</div>'
                 f'<div class="val">{esc(value)}</div>'
                 f'<div class="hint">{esc(hint)}</div>')
        if href:
            out.append(f'<a class="kpi" href="{esc(href)}">{inner}</a>')
        else:
            out.append(f'<div class="kpi">{inner}</div>')
    return '<div class="kpis">' + "".join(out) + "</div>"


def top_actions(buttons):
    """buttons: list of (label, dialog_id or href, cls)"""
    out = []
    for label, target, cls in buttons:
        if target.startswith("#"):
            out.append(f'<button class="btn {cls}" type="button" '
                       f'onclick="document.getElementById(\'{target[1:]}\')'
                       f'.showModal()">{esc(label)}</button>')
        else:
            out.append(f'<a class="btn {cls}" href="{esc(target)}">'
                       f'{esc(label)}</a>')
    return '<div class="top-actions">' + "".join(out) + "</div>"


def dialog(dlg_id, title, sub, inner_html):
    return (f'<dialog id="{dlg_id}"><div class="dlg"><h2>{esc(title)}</h2>'
            f'<p class="sub">{esc(sub)}</p>{inner_html}</div></dialog>')


def popup_form(action, csrf, fields, submit):
    """Form inside a popup: Cancel closes, submit button at the end."""
    parts = []
    for f in fields:
        name, label, typ = f[0], f[1], f[2]
        val = f[3] if len(f) > 3 else ""
        if typ == "select":
            opts = "".join(
                f'<option value="{esc(v)}"'
                f'{" selected" if len(f) > 4 and str(v) == str(f[4]) else ""}>'
                f'{esc(t)}</option>' for v, t in val)
            parts.append(f'<label>{esc(label)}<select name="{name}">{opts}'
                         f'</select></label>')
        elif typ == "hidden":
            parts.append(f'<input type="hidden" name="{name}" '
                         f'value="{esc(val)}">')
        elif typ == "textarea":
            parts.append(f'<label class="full">{esc(label)}'
                         f'<textarea name="{name}" rows="3">{esc(val)}'
                         f'</textarea></label>')
        else:
            req = " required" if not name.endswith("_opt") else ""
            step = ' step="any"' if typ == "number" else ""
            parts.append(f'<label>{esc(label)}<input type="{typ}" '
                         f'name="{name}" value="{esc(val)}"{req}{step}></label>')
    return (f'<form method="post" action="/action/{action}" class="form">'
            f'<input type="hidden" name="csrf" value="{csrf}">'
            + "".join(parts)
            + '<div class="dlg-actions" style="grid-column:1/-1">'
              '<button class="btn ghost" type="button" '
              'onclick="this.closest(\'dialog\').close()">Cancel</button>'
              f'<button class="btn" type="submit">{esc(submit)}</button>'
              '</div></form>')


def form(action, csrf, fields, submit, cls=""):
    """fields: list of (name,label,type,value/options,extra)"""
    parts = []
    for f in fields:
        name, label, typ = f[0], f[1], f[2]
        val = f[3] if len(f) > 3 else ""
        if typ == "select":
            opts = "".join(
                f'<option value="{esc(v)}"'
                f'{" selected" if len(f) > 4 and str(v) == str(f[4]) else ""}>'
                f'{esc(t)}</option>' for v, t in val)
            parts.append(f'<label>{esc(label)}<select name="{name}">{opts}'
                         f'</select></label>')
        elif typ == "textarea":
            parts.append(f'<label class="full">{esc(label)}'
                         f'<textarea name="{name}" rows="3">{esc(val)}'
                         f'</textarea></label>')
        elif typ == "hidden":
            parts.append(f'<input type="hidden" name="{name}" value="{esc(val)}">')
        else:
            req = " required" if not name.endswith("_opt") else ""
            parts.append(f'<label>{esc(label)}<input type="{typ}" name="{name}" '
                         f'value="{esc(val)}"{req}></label>')
    return (f'<form method="post" action="/action/{action}" class="form {cls}">'
            f'<input type="hidden" name="csrf" value="{csrf}">'
            + "".join(parts)
            + f'<div><button class="btn" type="submit">{esc(submit)}</button>'
              f'</div></form>')


def inline_form(action, csrf, hidden, submit, cls="btn small"):
    h = "".join(f'<input type="hidden" name="{k}" value="{esc(v)}">'
                for k, v in hidden.items())
    return (f'<form method="post" action="/action/{action}" '
            f'style="display:inline"><input type="hidden" name="csrf" '
            f'value="{csrf}">{h}<button class="{cls}" type="submit">'
            f'{esc(submit)}</button></form>')


def layout(user, section, title, sub, body, flash=""):
    nav = []
    for key, label, ic in DB.sections_for(user):
        on = " on" if key == section else ""
        nav.append(f'<a class="{on.strip()}" href="/{key}">{icon(ic)}'
                   f'{esc(label)}</a>')
    initials = "".join(w[0] for w in user["display"].split()[:2]).upper()
    role = ff.ROLE_LABELS.get(user["role"], user["role"])
    banner = ""
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} — Flash Fiber ISP</title><style>{CSS}</style></head><body>
<aside class="sidebar"><div class="logo"><div class="logo-mark">{icon('bolt',24)}</div>
<div><b>Flash Fiber</b><span>ISP</span></div></div>
<div class="role-tag">{esc(role)}</div><nav class="nav">{''.join(nav)}</nav>
<div class="userbox"><div class="avatar">{esc(initials)}</div>
<div><b>{esc(user['display'])}</b><span>{esc(role)}</span></div>
<a href="/logout" title="Sign out">{icon('id',18)}</a></div></aside>
<main class="main"><div class="top"><div><h1>{esc(title)}</h1>
<p class="sub">{esc(sub)}</p></div>
<form class="search" method="get" action="/subscribers">
<input name="q" placeholder="Search Internet ID, name, phone, router SN…">
<button class="btn orange" type="submit">Search</button></form></div>
{banner}{flash}{body}</main></body></html>"""


def flash_html(sess):
    msg = sess.pop("flash", "")
    if not msg:
        return ""
    kind, text = msg
    return f'<div class="flash {kind}">{esc(text)}</div>'


# ------------------------------------------------------------------- pages
def page_dashboard(user, csrf, q):
    d = DB.dashboard(user)
    body = kpis([
        ("New subscribers today", d["new_today"], "Created today — click to view",
         "plus", "/subscribers?filter=new_today"),
        ("Expired today, no renewal", d["expired_today"],
         "Expiry date is today and not renewed", "alert",
         "/subscribers?filter=expired_today"),
        ("Active subscribers", d["active_subscribers"],
         f"{d['total_subscribers']} total • {d['online_sessions']} online now",
         "users", "/subscribers?status=active"),
        ("Inactive subscribers", d["inactive_subscribers"],
         "Pending, suspended, terminated or deleted", "shield",
         "/subscribers?filter=inactive"),
        ("Pending TID checks", d["pending_tid"],
         "Online money does not clear until verified", "receipt",
         "/payments?status=pending"),
        ("Collected today", money(d["collected_today"]),
         f"{money(d['collected_month'])} this month (verified only)", "card",
         "/payments?status=verified"),
        ("Outstanding", money(d["outstanding"]),
         "Unpaid + partial invoices", "alert", "/billing?status=unpaid"),
        ("Open complaints", d["open_tickets"],
         f"{d['expiring_48h']} expiring within 48h", "alert", "/complaints"),
    ])
    mx = max([c["amount"] for c in d["chart"]] + [1])
    bars = "".join(
        f'<a class="bar{" hot" if i >= 11 else ""}" href="/payments?status=verified" '
        f'style="height:{max(4, int(c["amount"] * 100 / mx))}%" '
        f'title="{c["day"]}: {money(c["amount"])} — click for payments">'
        f'<span>{c["day"]}</span></a>'
        for i, c in enumerate(d["chart"]))
    alert_links = [("/payments?status=pending", "TID"),
                   ("/subscribers?filter=expiring", "expire"),
                   ("/audit?filter=suspicious", "Cash variance")]
    alerts = ""
    for a in d["alerts"]:
        href = next((h for h, k in alert_links if k in a), "/reports")
        alerts += (f'<div class="alert-row">{icon("alert",18)}'
                   f'<div><a href="{href}">{esc(a)}</a></div></div>')
    if not alerts:
        alerts = '<div class="empty">No alerts. Everything reconciles.</div>'
    body += (f'<div class="grid2"><div class="card"><h2>Collections — last '
             f'14 days</h2><div class="bars">{bars}</div></div>'
             f'<div class="card"><h2>Needs attention</h2>{alerts}</div></div>')
    if d["by_company"]:
        mxu = max([c["users"] for c in d["by_company"]] + [1])
        rows = "".join(
            f'<a class="hbar" href="/subscribers?status=active">'
            f'<span>{esc(c["name"])}</span>'
            f'<div class="track"><div class="fill" style="width:'
            f'{int(c["users"] * 100 / mxu)}%;background:#2563eb"></div></div>'
            f'<span>{c["users"]} users</span></a>' for c in d["by_company"])
        body += (f'<div class="card"><h2>Active subscribers by company</h2>'
                 f'<p class="sub">Same speed, different company = separate '
                 f'package, price and VLAN profile.</p>{rows}</div>')
    return "Dashboard", "Every box opens its screen with the filter applied", body


def page_subscribers(user, csrf, q):
    filt = q.get("filter", [""])[0]
    status = q.get("status", [""])[0]
    area = q.get("area", [""])[0]
    search = q.get("q", [""])[0]
    rows = DB.list_subscribers(user, search=search, status=status,
                               area=area, filt=filt)
    all_rows = DB.list_subscribers(user)
    body = ""
    if can(user, "subscriber.create"):
        body += top_actions([("+ Create Subscriber", "#dlg-create-sub", "")])
    body += kpis([
        ("Subscribers", len(all_rows), "Click to show all", "users",
         "/subscribers"),
        ("Active", sum(1 for r in all_rows if r["status"] == "active"),
         "Click to filter active", "bolt", "/subscribers?status=active"),
        ("Inactive", sum(1 for r in all_rows if r["status"] != "active"),
         "Click to filter inactive", "shield", "/subscribers?filter=inactive"),
        ("Pending actions", sum(1 for r in all_rows
                                if r["status"] == "pending"
                                or r["pending_amount"] > 0),
         "Pending activation or unpaid bill", "alert",
         "/subscribers?filter=pending_actions"),
        ("Expiring soon", sum(1 for r in all_rows if r["expiry_at"]
                              and r["status"] == "active"
                              and ff.iso(ff.now()) <= r["expiry_at"]
                              <= ff.iso(ff.now() + ff.timedelta(days=3))),
         "Expiry within 3 days", "alert", "/subscribers?filter=expiring"),
        ("Expired", sum(1 for r in all_rows if r["status"] in
                        ("suspended", "terminated")),
         "Click to filter expired", "receipt", "/subscribers?filter=expired"),
        ("New today", sum(1 for r in all_rows
                          if r["created_at"][:10] == ff.now().strftime("%Y-%m-%d")),
         "Created today", "plus",
         "/subscribers?filter=new_today"),
        ("Expired today", sum(1 for r in all_rows if r["expiry_at"]
                              and r["expiry_at"][:10] == ff.now().strftime("%Y-%m-%d")
                              and r["status"] in ("active", "suspended")),
         "No renewal yet", "alert", "/subscribers?filter=expired_today"),
    ])
    areas = DB.list_areas(user)
    area_opts = '<option value="">All areas</option>' + "".join(
        f'<option value="{esc(a)}"{" selected" if a == area else ""}>'
        f'{esc(a)}</option>' for a in areas)
    status_opts = "".join(
        f'<option value="{v}"{" selected" if v == status else ""}>{t}</option>'
        for v, t in [("", "Active / inactive — all"), ("active", "Active"),
                     ("pending", "Pending"), ("suspended", "Suspended"),
                     ("terminated", "Terminated"), ("deleted", "Deleted")])
    filt_opts = "".join(
        f'<option value="{v}"{" selected" if v == filt else ""}>{t}</option>'
        for v, t in [("", "Expiry — all"), ("expiring", "Expiring soon"),
                     ("expired", "Expired"), ("expired_today", "Expired today"),
                     ("new_today", "New today"), ("inactive", "Inactive"),
                     ("pending_actions", "Pending actions")])
    body += f'''<form class="filter-row" method="get" action="/subscribers">
<label>Area<select name="area">{area_opts}</select></label>
<label>Status<select name="status">{status_opts}</select></label>
<label>Expiry / list<select name="filter">{filt_opts}</select></label>
<label style="flex:1">Search phone, NIC, name, area or Internet ID
<input name="q" value="{esc(search)}" placeholder="0300…, name, FF-1001, area, NIC"></label>
<button class="btn" type="submit">Filter</button>
<a class="btn ghost" href="/subscribers">Clear</a></form>'''
    pkgs = DB.list_packages(user)
    pkg_opts = [(p["id"], f"{p['name']} — {p['down_mbps']}Mbps — "
                          f"{money(p['price'])} — VLAN {p['vlan_id']}")
                for p in pkgs]
    trs, dialogs = [], []
    for r in rows:
        menu = ""
        if can(user, "subscriber.edit") or can(user, "subscriber.delete"):
            items = ""
            if can(user, "subscriber.edit"):
                items += (f'<button type="button" onclick="document.'
                          f'getElementById(\'dlg-edit-{r["id"]}\').showModal()">'
                          f'Edit details</button>')
                items += (f'<button type="button" onclick="document.'
                          f'getElementById(\'dlg-pkg-{r["id"]}\').showModal()">'
                          f'Edit package</button>')
            if r["latest_invoice_id"]:
                items += (f'<a href="/print/invoice/{r["latest_invoice_id"]}" '
                          f'target="_blank">Print invoice</a>')
            if can(user, "service.activate") and r["status"] in ("pending", "suspended"):
                items += (f'<form method="post" action="/action/activate">'
                          f'<input type="hidden" name="csrf" value="{csrf}">'
                          f'<input type="hidden" name="sub_id" value="{r["id"]}">'
                          f'<button type="submit">Activate</button></form>')
            if can(user, "service.suspend") and r["status"] == "active":
                items += (f'<form method="post" action="/action/suspend">'
                          f'<input type="hidden" name="csrf" value="{csrf}">'
                          f'<input type="hidden" name="sub_id" value="{r["id"]}">'
                          f'<button type="submit">Suspend</button></form>')
            if can(user, "invoice.create"):
                items += (f'<form method="post" action="/action/invoice">'
                          f'<input type="hidden" name="csrf" value="{csrf}">'
                          f'<input type="hidden" name="sub_id" value="{r["id"]}">'
                          f'<button type="submit">Create invoice</button></form>')
            if can(user, "subscriber.delete") and r["status"] != "deleted":
                items += (f'<button type="button" class="danger" onclick="document.'
                          f'getElementById(\'dlg-del-{r["id"]}\').showModal()">'
                          f'Delete user</button>')
            menu = (f'<details class="menu"><summary class="btn small ghost">'
                    f'Edit ▾</summary><div class="menu-items">{items}</div>'
                    f'</details>')
            dialogs.append(dialog(
                f"dlg-edit-{r['id']}", f"Edit details — {r['internet_id']}",
                "Name, contact, area and router for this connection.",
                popup_form("subscriber_edit", csrf,
                           [("sub_id", "", "hidden", r["id"]),
                            ("name", "Full name", "text", r["name"]),
                            ("phone", "Contact number", "text", r["phone"]),
                            ("area", "Area", "text", r["area"]),
                            ("email_opt", "Email", "email", r["email"]),
                            ("address_opt", "Address", "text", r["address"]),
                            ("router_sn_opt", "Router serial", "text",
                             r["router_sn"]),
                            ("router_mac_opt", "Router MAC", "text",
                             r["router_mac"])], "Save details")))
            dialogs.append(dialog(
                f"dlg-pkg-{r['id']}", f"Edit package — {r['internet_id']}",
                "Sale price applies to new invoices; VLAN and RADIUS "
                "profile follow the package.",
                popup_form("subscriber_package", csrf,
                           [("sub_id", "", "hidden", r["id"]),
                            ("package_id", "Package", "select", pkg_opts,
                             r["package_id"]),
                            ("custom_price_opt",
                             "Custom price PKR (blank = package sale price)",
                             "number", r["custom_price"] or "")],
                           "Save package")))
            dialogs.append(dialog(
                f"dlg-del-{r['id']}", f"Delete user — {r['internet_id']}",
                "The connection stops and the Internet ID is never reused. "
                "Invoices, payments and audit history stay on record.",
                popup_form("subscriber_delete", csrf,
                           [("sub_id", "", "hidden", r["id"]),
                            ("reason_opt", "Reason", "text")],
                           "Delete user")))
        pend = (f'<br><span class="pend">{money(r["pending_amount"])} pending'
                f'</span>') if r["pending_amount"] else ""
        trs.append([f"<b>{esc(r['internet_id'])}</b>", esc(r["name"]) + pend,
                    esc(r["phone_masked"]), esc(r["nic_masked"]), esc(r["area"]),
                    f"{esc(r['package_name'])} {r['down_mbps']}Mbps<br>"
                    f"VLAN {r['vlan_id']} • {esc(r['company_name'])}",
                    esc(r["router_sn"] or "—"), badge(r["status"]),
                    esc((r["expiry_at"] or "—")[:16]), menu])
    body += '<div class="card"><h2>Subscribers</h2>' + table(
        ["Internet ID", "Name", "Contact", "NIC (masked)", "Area",
         "Package / VLAN", "Router SN", "Status", "Expiry", "Edit"], trs) + "</div>"
    body += "".join(dialogs)
    if can(user, "subscriber.create"):
        body += dialog(
            "dlg-create-sub", "Create Subscriber",
            "Internet ID is generated and never reused. NIC is stored "
            "hashed and shown masked.",
            popup_form("subscriber", csrf,
                       [("name", "Full name", "text"),
                        ("nic", "NIC (13 digits)", "text"),
                        ("phone", "Contact number", "text"),
                        ("area", "Area", "text"),
                        ("email_opt", "Email (for expiry alerts)", "email"),
                        ("address_opt", "Address", "text"),
                        ("package_id", "Package", "select", pkg_opts),
                        ("router_sn_opt", "Router serial number", "text"),
                        ("router_mac_opt", "Router MAC", "text"),
                        ("custom_price_opt",
                         "Custom price PKR (reseller floor/ceiling)", "number")],
                       "Create"))
    return "Subscribers", "Boxes and filters open the matching list", body


def page_leads(user, csrf, q):
    rows = DB.list_leads(user)
    filt = q.get("filter", [""])[0]
    if filt:
        rows = [r for r in rows if r["status"] == filt]
    body = top_actions([("+ Add Lead", "#dlg-add-lead", "")]) \
        if can(user, "lead.create") else ""
    all_rows = DB.list_leads(user)
    body += kpis([
        ("New leads", sum(1 for r in all_rows if r["status"] == "new"),
         "Waiting for survey", "plus", "/leads?filter=new"),
        ("In survey", sum(1 for r in all_rows if r["status"] == "survey"),
         "Field worker assigned", "signal", "/leads?filter=survey"),
        ("Converted", sum(1 for r in all_rows if r["status"] == "converted"),
         "Now subscribers", "users", "/leads?filter=converted"),
        ("Closed", sum(1 for r in all_rows if r["status"] == "lost"),
         "Unavailable / no response", "alert", "/leads?filter=lost"),
    ])
    workers = []
    try:
        workers = DB.list_field_workers(
            {**user, "role": "owner"} if user["role"] == "owner" else user) \
            if DB.can_section(user, "staff") else []
    except ff.Denied:
        workers = []
    if not workers:
        workers = DB.q("SELECT display, area FROM users WHERE role IN "
                       "('field_worker','technician') AND active=1")
    worker_opts = [(w["display"], f"{w['display']} — {w.get('area') or ''}")
                   for w in workers] or [("", "No field worker yet — add in "
                                              "Staff & Roles")]
    pkgs = [(p["id"], f"{p['name']} {p['down_mbps']}Mbps")
            for p in DB.list_packages(user)]
    trs, dialogs = [], []
    for r in rows:
        acts = ""
        if r["status"] == "new" and can(user, "lead.create"):
            acts += (f'<button class="btn small" type="button" onclick="'
                     f'document.getElementById(\'dlg-survey-{r["id"]}\')'
                     f'.showModal()">Survey</button>')
            dialogs.append(dialog(
                f"dlg-survey-{r['id']}", f"Survey — {r['name']}",
                "Choose the field worker who will visit this customer.",
                popup_form("lead_survey", csrf,
                           [("lead_id", "", "hidden", r["id"]),
                            ("field_worker", "Field worker", "select",
                             worker_opts),
                            ("appointment_opt", "Appointment", "text",
                             r["appointment"]),
                            ("survey_opt", "Survey note", "text")],
                           "Start survey")))
        elif r["status"] == "survey" and can(user, "lead.create"):
            acts += (f'<details class="menu"><summary class="btn small">'
                     f'Result ▾</summary><div class="menu-items">'
                     f'<button type="button" onclick="document.'
                     f'getElementById(\'dlg-result-{r["id"]}\').showModal()">'
                     f'Convert to Subscriber</button>'
                     f'<form method="post" action="/action/lead_result">'
                     f'<input type="hidden" name="csrf" value="{csrf}">'
                     f'<input type="hidden" name="lead_id" value="{r["id"]}">'
                     f'<input type="hidden" name="outcome" value="unavailable">'
                     f'<button type="submit">Unavailable Service</button></form>'
                     f'<form method="post" action="/action/lead_result">'
                     f'<input type="hidden" name="csrf" value="{csrf}">'
                     f'<input type="hidden" name="lead_id" value="{r["id"]}">'
                     f'<input type="hidden" name="outcome" value="no_response">'
                     f'<button type="submit">Customer Did Not Respond</button>'
                     f'</form></div></details>')
            dialogs.append(dialog(
                f"dlg-result-{r['id']}",
                f"Convert to Subscriber — {r['name']}",
                "NIC and unique router gates apply. Activation still needs "
                "a verified first payment.",
                popup_form("lead_result", csrf,
                           [("lead_id", "", "hidden", r["id"]),
                            ("outcome", "", "hidden", "convert"),
                            ("package_id", "Package", "select", pkgs,
                             r["package_id"]),
                            ("nic", "NIC (13 digits)", "text"),
                            ("router_sn", "Router serial", "text"),
                            ("router_mac_opt", "Router MAC", "text"),
                            ("email_opt", "Email", "email")],
                           "Convert to Subscriber")))
        if can(user, "lead.delete") and r["status"] != "converted":
            acts += " " + inline_form("lead_delete", csrf,
                                      {"lead_id": r["id"]}, "Delete",
                                      "btn small red")
        stage = {"new": "New", "survey": "Survey"}.get(
            r["status"], r.get("result") or r["status"].title())
        trs.append([esc(r["name"]), esc(r["phone"]), esc(r["area"]),
                    esc(r["source"]), esc(r["package_name"] or "—"),
                    badge(r["status"]) + f"<br>{esc(stage)}",
                    esc(r.get("field_worker") or r["assigned"] or "—"),
                    esc(r["appointment"] or "—"), acts])
    body += '<div class="card"><h2>Leads &amp; installations</h2>' + table(
        ["Name", "Phone", "Area", "Source", "Package", "Stage",
         "Field worker", "Appointment", "Action"], trs) + "</div>"
    body += "".join(dialogs)
    if can(user, "lead.create"):
        body += dialog(
            "dlg-add-lead", "Add Lead", "New enquiry for a connection.",
            popup_form("lead", csrf,
                       [("name", "Name", "text"), ("phone", "Phone", "text"),
                        ("area", "Area", "text"),
                        ("source", "Source", "select",
                         [(s, s) for s in ("Walk-in", "Phone",
                                           "Facebook Marketplace enquiry",
                                           "Referral", "Reseller", "Website")]),
                        ("package_id", "Interested package", "select", pkgs),
                        ("appointment_opt", "Appointment", "text")],
                       "Add Lead"))
    return "Leads & Installations", "New → Survey (field worker) → Result", body


def page_packages(user, csrf, q):
    rows = DB.list_packages(user)
    owner = user["role"] == "owner"
    body = top_actions([("+ Add Package", "#dlg-add-pkg", ""),
                        ("+ Add VLAN", "#dlg-add-vlan", "orange")]) \
        if can(user, "package.manage") else ""
    body += ('<div class="note">Packages run 3–100 Mbps. Marketplace Seller '
             'and Online Working packages sit on dedicated VLANs (201/202) '
             'with priority QoS — sold on measurable features, never a '
             'guaranteed Facebook/Meta result. Purchase price is visible '
             'to the Owner only; the sale price is used on invoices and '
             'every other screen.</div>')
    comps = [(c["id"], c["name"]) for c in DB.list_companies(user)] \
        if owner else []
    trs, dialogs = [], []
    for r in rows:
        edit = ""
        if can(user, "package.manage"):
            edit = (f'<button class="btn small ghost" type="button" onclick="'
                    f'document.getElementById(\'dlg-pkg-{r["id"]}\')'
                    f'.showModal()">Edit</button>')
            dialogs.append(dialog(
                f"dlg-pkg-{r['id']}", f"Edit package — {r['name']}",
                "Purchase price stays Owner-only; sale price drives "
                "invoices.",
                popup_form("package_edit", csrf,
                           [("package_id", "", "hidden", r["id"]),
                            ("company_id", "Company", "select", comps,
                             r["company_id"]),
                            ("name", "Package name", "text", r["name"]),
                            ("category", "Type", "select",
                             [(c, c) for c in ("Home", "Marketplace",
                                               "Online Working", "Business",
                                               "Hotspot")], r["category"]),
                            ("down", "Download Mbps (3–100)", "number",
                             r["down_mbps"]),
                            ("up", "Upload Mbps", "number", r["up_mbps"]),
                            ("price", "Sale price PKR/month", "number",
                             r["price"]),
                            ("cost", "Purchase price PKR (Owner only)",
                             "number", r["cost"] or 0),
                            ("vlan_id", "VLAN ID (registered)", "number",
                             r["vlan_id"]),
                            ("qos_opt", "QoS", "text", r["qos"]),
                            ("published", "Published", "select",
                             [("1", "Yes"), ("0", "No")], r["published"]),
                            ("active", "Active", "select",
                             [("1", "Yes"), ("0", "No")], r["active"])],
                           "Save package")))
        trs.append([f"<b>{esc(r['name'])}</b>", esc(r["company_name"]),
                    esc(r["category"]), f"{r['down_mbps']}/{r['up_mbps']} Mbps",
                    money(r["price"]),
                    money(r["cost"]) if owner else "—",
                    f"VLAN {r['vlan_id']}", esc(r["radius_profile"]),
                    esc(r["qos"]), "Yes" if r["static_ip"] else "No", edit])
    body += '<div class="card"><h2>Packages &amp; VLAN binding</h2>' + table(
        ["Package", "Company", "Type", "Down/Up", "Sale price",
         "Purchase price (Owner only)", "VLAN", "RADIUS profile", "QoS",
         "Static IP", ""], trs) + "</div>"
    vlans = DB.list_vlans(user)
    vtrs = []
    for r in vlans:
        edit = ""
        if can(user, "package.manage"):
            edit = (f'<button class="btn small ghost" type="button" onclick="'
                    f'document.getElementById(\'dlg-vlan-{r["id"]}\')'
                    f'.showModal()">Edit</button>')
            dialogs.append(dialog(
                f"dlg-vlan-{r['id']}", f"Edit VLAN {r['vlan_id']}", "",
                popup_form("vlan_edit", csrf,
                           [("row_id", "", "hidden", r["id"]),
                            ("name", "Name", "text", r["name"]),
                            ("purpose_opt", "Purpose", "text", r["purpose"]),
                            ("ip_pool_opt", "IP pool", "text", r["ip_pool"]),
                            ("policy_opt", "Policy", "text", r["policy"])],
                           "Save VLAN")))
        vtrs.append([r["vlan_id"], esc(r["name"]), esc(r["purpose"]),
                     esc(r["ip_pool"]), esc(r["policy"]), edit])
    body += '<div class="card"><h2>VLAN registry</h2>' + table(
        ["VLAN", "Name", "Purpose", "IP pool", "Policy", ""], vtrs) + "</div>"
    body += "".join(dialogs)
    if can(user, "package.manage"):
        body += dialog(
            "dlg-add-pkg", "Add Package", "Company + VLAN + RADIUS profile "
            "are bound together; staff never type speed or VLAN manually.",
            popup_form("package", csrf,
                       [("company_id", "Company", "select", comps),
                        ("name", "Package name", "text"),
                        ("category", "Type", "select",
                         [(c, c) for c in ("Home", "Marketplace",
                                           "Online Working", "Business",
                                           "Hotspot")]),
                        ("down", "Download Mbps (3–100)", "number"),
                        ("up", "Upload Mbps", "number"),
                        ("price", "Sale price PKR/month", "number"),
                        ("cost", "Purchase price PKR (Owner only)", "number"),
                        ("vlan_id", "VLAN ID (registered)", "number")],
                       "Create package"))
        body += dialog(
            "dlg-add-vlan", "Add VLAN", "One VLAN per package type.",
            popup_form("vlan", csrf,
                       [("vlan_id", "VLAN ID", "number"),
                        ("name", "Name", "text"),
                        ("purpose_opt", "Purpose", "text"),
                        ("ip_pool_opt", "IP pool", "text"),
                        ("policy_opt", "Policy", "text")], "Register VLAN"))
    return "Packages & VLANs", "Sale price everywhere • purchase price Owner only", body


def page_companies(user, csrf, q):
    rows = DB.list_companies(user)
    body = top_actions([("+ Add Company", "#dlg-add-company", "")]) \
        if can(user, "company.manage") else ""
    trs, dialogs = [], []
    for r in rows:
        edit = ""
        if can(user, "company.manage"):
            edit = (f'<button class="btn small ghost" type="button" onclick="'
                    f'document.getElementById(\'dlg-comp-{r["id"]}\')'
                    f'.showModal()">Edit</button>')
            dialogs.append(dialog(
                f"dlg-comp-{r['id']}", f"Edit company — {r['name']}", "",
                popup_form("company_edit", csrf,
                           [("company_id", "", "hidden", r["id"]),
                            ("name", "Name", "text", r["name"]),
                            ("kind", "Kind", "select",
                             [("Bandwidth provider", "Bandwidth provider"),
                              ("Dealer panel", "Dealer panel")], r["kind"]),
                            ("capacity", "Capacity Mbps", "number",
                             r["capacity_mbps"]),
                            ("deal_price", "Deal price PKR/month", "number",
                             r.get("deal_price") or 0),
                            ("contact_opt", "Contact", "text", r["contact"]),
                            ("contract_end_opt", "Contract end", "text",
                             r["contract_end"]),
                            ("status", "Status", "select",
                             [("active", "Active"), ("inactive", "Inactive")],
                             r["status"]),
                            ("note_opt", "Note", "text", r["note"])],
                           "Save company")))
        per_mbps = (money(r["deal_price"] // r["capacity_mbps"])
                    if r.get("deal_price") and r["capacity_mbps"] else "—")
        trs.append([f"<b>{esc(r['name'])}</b>", esc(r["kind"]),
                    f"{r['capacity_mbps']} Mbps",
                    money(r.get("deal_price") or 0), per_mbps,
                    esc(r["contact"] or "—"), badge(r["status"]),
                    esc(r["note"]), edit])
    body += '<div class="card"><h2>Companies &amp; upstream</h2>' + table(
        ["Company", "Kind", "Capacity", "Deal price / month",
         "Deal / Mbps", "Contact", "Status", "Note", ""], trs) + "</div>"
    body += ('<div class="note warn">Zalpro is modelled as a dealer/reseller '
             'panel, not a bandwidth provider, unless a direct contract '
             'proves otherwise.</div>')
    body += "".join(dialogs)
    if can(user, "company.manage"):
        body += dialog(
            "dlg-add-company", "Add Company", "Upstream capacity and the "
            "monthly deal price agreed with this company.",
            popup_form("company", csrf,
                       [("name", "Name", "text"),
                        ("kind", "Kind", "select",
                         [("Bandwidth provider", "Bandwidth provider"),
                          ("Dealer panel", "Dealer panel")]),
                        ("capacity", "Capacity Mbps", "number"),
                        ("deal_price", "Deal price PKR/month", "number"),
                        ("contact_opt", "Contact", "text"),
                        ("contract_end_opt", "Contract end", "text"),
                        ("note_opt", "Note", "text")], "Add Company"))
    return "Companies & Upstream", "Capacity, deal price and contract per company", body


def page_billing(user, csrf, q):
    status_f = q.get("status", [""])[0]
    rows = DB.list_invoices(user)
    if status_f:
        rows = [r for r in rows if r["status"] == status_f or
                (status_f == "unpaid" and r["status"] in ("unpaid", "partial"))]
    body = kpis([
        ("Invoices", len(DB.list_invoices(user)), "Click to show all",
         "receipt", "/billing"),
        ("Paid", sum(1 for r in DB.list_invoices(user)
                     if r["status"] == "paid"), "Cleared bills", "card",
         "/billing?status=paid"),
        ("Unpaid / partial",
         sum(1 for r in DB.list_invoices(user)
             if r["status"] in ("unpaid", "partial")),
         money(sum(r["balance"] for r in DB.list_invoices(user)
                   if r["status"] in ("unpaid", "partial"))), "alert",
         "/billing?status=unpaid"),
        ("Collected", money(sum(r["paid"] for r in DB.list_invoices(user))),
         "Verified payments only", "chart", "/payments?status=verified"),
    ])
    if user["role"] == "reporting":
        body += ('<div class="note">View-only: NIC never shown, phone masked, '
                 'no changes possible.</div>')
    # Left: real-time search (hashing index on the server). Right: selected
    # user bills + advance-payment checkout.
    sub_id = q.get("sub", [""])[0]
    right = '<div class="card"><h2>Select a user</h2><p class="sub">' \
            'Search on the left and select a user to see unpaid and paid ' \
            'bills and the payment checkout.</p></div>'
    if sub_id.isdigit() and user["role"] != "reporting":
        try:
            sub, bills, outstanding = DB.subscriber_bills(user, int(sub_id))
        except ff.Denied:
            sub = None
        if sub:
            btrs = []
            for r in bills:
                acts = (f'<a class="btn small ghost" target="_blank" '
                        f'href="/print/invoice/{r["id"]}">Print</a>')
                if can(user, "invoice.unpaid") and r["status"] in ("paid", "partial"):
                    acts += " " + inline_form(
                        "invoice_unpaid", csrf,
                        {"invoice_id": r["id"], "reason": "Made unpaid from "
                         "billing screen"}, "Make unpaid", "btn small red")
                btrs.append([f"<b>{esc(r['serial'])}</b>", esc(r["period"]),
                             esc(r["created_at"][:10]), money(r["total"]),
                             money(r["paid"]), money(r["balance"]),
                             badge(r["status"]), acts])
            right = (f'<div class="card"><h2>{esc(sub["name"])} — '
                     f'{esc(sub["internet_id"])}</h2><p class="sub">'
                     f'{esc(sub["package_name"])} {sub["down_mbps"]}Mbps • '
                     f'{esc(sub["area"])} • sale price '
                     f'{money(sub["effective_price"])}/month</p>'
                     + table(["Invoice", "Month", "Date", "Amount", "Paid",
                              "Balance", "Status", ""], btrs) + "</div>")
            if can(user, "payment.record"):
                price = int(sub["effective_price"])
                right += f'''<div class="card"><h2>Payment checkout</h2>
<form method="post" action="/action/checkout" class="form">
<input type="hidden" name="csrf" value="{csrf}">
<input type="hidden" name="sub_id" value="{sub['id']}">
<label>Customer<input value="{esc(sub['name'])} — {esc(sub['internet_id'])}" readonly></label>
<label>Total outstanding<input id="co-out" value="{outstanding}" readonly></label>
<label>Payment type<select id="co-type" name="pay_type"
 onchange="coType()"><option value="full">Full</option>
<option value="partial">Partial</option></select></label>
<label>Amount to collect PKR<input id="co-amount" name="amount"
 type="number" min="0" value="{outstanding}" oninput="coTotal()"></label>
<label>Advance payment PKR
<span style="display:flex;gap:6px"><input id="co-advance" name="advance"
 type="number" min="0" step="{price}" value="0" oninput="coTotal()">
<button class="btn small orange" type="button" title="Add one month package price"
 onclick="coAdvance()">+ {money(price)}</button></span></label>
<label>Total to take PKR<input id="co-total" readonly value="{outstanding}"></label>
<label>Method<select name="method"><option value="cash">Cash (receipt serial)</option>
<option value="online">Online (TID verification)</option></select></label>
<label>Online provider<select name="provider">
{''.join(f'<option>{esc(p)}</option>' for p in ff.ONLINE_PROVIDERS)}</select></label>
<label>Merchant / receiving account<input name="merchant_opt"></label>
<label>TID / transaction ID (vTID)<input name="tid_opt"></label>
<label>Payer (masked)<input name="payer_opt"></label>
<div><button class="btn" type="submit">Collect payment</button></div>
</form>
<p class="sub">Full enters the total outstanding. Advance starts at zero;
each + adds one month of the activated package price and creates the next
month invoice.</p></div>
<script>
function coTotal(){{var a=+document.getElementById('co-amount').value||0;
var v=+document.getElementById('co-advance').value||0;
document.getElementById('co-total').value=a+v;}}
function coType(){{var t=document.getElementById('co-type').value;
if(t==='full'){{document.getElementById('co-amount').value=
document.getElementById('co-out').value;}}coTotal();}}
function coAdvance(){{var e=document.getElementById('co-advance');
e.value=(+e.value||0)+{price};coTotal();}}
</script>'''
    left = '''<div class="card" style="margin-top:34px"><h2>Find user</h2>
<p class="sub">Real-time search by Internet ID, name, phone, NIC or area.
Pending amount shows with every match.</p>
<input id="bill-q" placeholder="Search ID, name, phone, NIC, area…"
 autocomplete="off" oninput="billSearch()">
<div id="bill-results"></div></div>
<script>
var billTimer=null;
function billSearch(){clearTimeout(billTimer);billTimer=setTimeout(function(){
var q=document.getElementById('bill-q').value.trim();
var box=document.getElementById('bill-results');
if(q.length<2){box.innerHTML='';return;}
fetch('/api/billing-search?q='+encodeURIComponent(q)).then(function(r){
return r.json();}).then(function(rows){
if(!rows.length){box.innerHTML='<div class="empty">No matching user.</div>';return;}
box.innerHTML=rows.map(function(r){
return '<a class="result-row" href="/billing?sub='+r.id+'"><b>'+r.name+
'</b> — '+r.internet_id+'<br>'+r.package+' • '+r.area+' • '+r.phone+
(r.pending_amount>0?'<br><span class="pend">Pending PKR '+
r.pending_amount.toLocaleString()+'</span>':'<br>No pending amount')+
'</a>';}).join('');});},160);}
</script>'''
    body += f'<div class="split-billing"><div>{left}</div><div>{right}</div></div>'
    trs = []
    for r in rows:
        acts = (f'<a class="btn small" href="/billing?sub={r["subscriber_id"]}">'
                f'Open</a> <a class="btn small ghost" target="_blank" '
                f'href="/print/invoice/{r["id"]}">Print</a>')
        trs.append([f"<b>{esc(r['serial'])}</b>",
                    f"{esc(r['sub_name'])}<br>{esc(r['internet_id'])}",
                    esc(r["phone_masked"]), esc(r["package_snapshot"]),
                    esc(r["period"]), money(r["total"]), money(r["paid"]),
                    money(r["balance"]), badge(r["status"]),
                    esc(r["created_by_name"] or "—"), acts])
    body += '<div class="card"><h2>All invoices</h2>' + table(
        ["Invoice", "Customer", "Phone", "Package", "Month", "Total",
         "Paid", "Balance", "Status", "Made by", ""], trs) + "</div>"
    if can(user, "invoice.create"):
        body += ('<div class="card"><h2>Monthly invoice generation</h2>'
                 '<p class="sub">Re-running creates no duplicates for the '
                 'same period.</p>'
                 + inline_form("generate_invoices", csrf, {},
                               "Generate this month's invoices", "btn") + "</div>")
    return "Billing & Invoices", "Cashier takes money — activation is a different officer", body


def page_payments(user, csrf, q):
    status_f = q.get("status", [""])[0]
    all_rows = DB.list_payments(user)
    rows = [r for r in all_rows if not status_f or r["status"] == status_f]
    pending = [r for r in all_rows if r["status"] == "pending"]
    body = kpis([
        ("Payments", len(all_rows), "Cash + online — click for all", "card",
         "/payments"),
        ("Pending TID verification", len(pending),
         "Does not clear invoice yet", "alert", "/payments?status=pending"),
        ("Verified", sum(1 for r in all_rows if r["status"] == "verified"),
         money(sum(r["amount"] for r in all_rows
                   if r["status"] == "verified")), "shield",
         "/payments?status=verified"),
        ("Reversed / rejected",
         sum(1 for r in all_rows if r["status"] in ("reversed", "rejected")),
         "TID stays consumed forever", "receipt", "/payments?status=reversed"),
    ])
    body += ('<div class="note">Online payments need provider + merchant '
             'account + timestamp + TID/vTID. One TID settles one payment '
             'globally. Maker is never checker.</div>')
    trs, dialogs = [], []
    for r in rows:
        acts = ""
        if can(user, "payment.edit"):
            acts += (f'<button class="btn small ghost" type="button" onclick="'
                     f'document.getElementById(\'dlg-pay-{r["id"]}\')'
                     f'.showModal()">Edit</button> ')
            dialogs.append(dialog(
                f"dlg-pay-{r['id']}", f"Edit payment — {r['receipt_serial']}",
                "Change details or status. Verified-money edits are "
                "Owner-only and recalculate the invoice.",
                popup_form("payment_edit", csrf,
                           [("payment_id", "", "hidden", r["id"]),
                            ("amount", "Amount PKR", "number", r["amount"]),
                            ("status", "Status", "select",
                             [(v, v.title()) for v in
                              ("pending", "verified", "rejected", "reversed")],
                             r["status"]),
                            ("provider_opt", "Provider", "text", r["provider"]),
                            ("merchant_opt", "Merchant account", "text",
                             r["merchant"]),
                            ("tid_opt", "TID / vTID", "text", r["tid_raw"]),
                            ("payer_opt", "Payer (masked)", "text",
                             r["payer_masked"]),
                            ("paid_at_opt", "Paid at", "text", r["paid_at"]),
                            ("note_opt", "Note / reason", "text", r["note"])],
                           "Save payment")))
        if r["status"] == "pending" and can(user, "payment.verify"):
            acts += inline_form("verify", csrf, {"payment_id": r["id"]},
                                "Verify", "btn small green")
            acts += " " + inline_form("reject", csrf, {"payment_id": r["id"]},
                                      "Reject", "btn small red")
        if r["status"] == "verified" and can(user, "payment.reverse"):
            acts += inline_form("reverse", csrf,
                                {"payment_id": r["id"],
                                 "reason": "Owner reversal from payments screen"},
                                "Reverse", "btn small red")
        trs.append([f"<b>{esc(r['receipt_serial'])}</b>",
                    f"{esc(r['sub_name'])}<br>{esc(r['internet_id'])}",
                    esc(r["inv_serial"]), money(r["amount"]),
                    esc(r["provider"]), esc(r["tid_raw"] or "—"),
                    esc(r["paid_at"][:16]), badge(r["status"]),
                    esc(r["collector_name"] or "—"), acts])
    body += '<div class="card"><h2>Payments &amp; TID verification</h2>' + table(
        ["Receipt", "Customer", "Invoice", "Amount", "Provider", "TID/vTID",
         "Paid at", "Status", "Collector", "Edit"], trs) + "</div>"
    body += "".join(dialogs)
    if can(user, "payment.record"):
        invs = [(r["id"], f"{r['serial']} — {r['sub_name']} — balance "
                          f"{money(r['balance'])}")
                for r in DB.list_invoices(user) if r["status"] != "paid"]
        if invs:
            body += '<div class="card"><h2>Record payment</h2>' + form(
                "payment", csrf,
                [("invoice_id", "Invoice", "select", invs),
                 ("amount", "Amount PKR", "number"),
                 ("method", "Type", "select",
                  [("cash", "Cash (receipt serial)"),
                   ("online", "Online (TID verification)")]),
                 ("provider", "Online provider", "select",
                  [(p, p) for p in ff.ONLINE_PROVIDERS]),
                 ("merchant_opt", "Merchant / receiving account", "text"),
                 ("tid_opt", "TID / transaction ID (vTID)", "text"),
                 ("payer_opt", "Payer (masked)", "text")],
                "Record payment") + "</div>"
        body += '<div class="card"><h2>Daily cash closing</h2>' + form(
            "cash_close", csrf,
            [("counted", "Counted cash PKR", "number")],
            "Close & reconcile") + "</div>"
    return "Payments & TID", "Cash by receipt serial • Online by verified TID", body


def page_activation(user, csrf, q):
    subs = DB.list_subscribers(user)
    waiting = [r for r in subs if r["status"] in ("pending", "suspended")]
    sessions = DB.list_sessions(user)
    body = kpis([
        ("Waiting activation", len(waiting), "Gates checked server-side",
         "bolt", "/subscribers?filter=pending_actions"),
        ("Online sessions", sum(1 for s in sessions if s["status"] == "online"),
         "RADIUS accounting sessions", "signal", "/network"),
        ("Active subscribers", sum(1 for r in subs if r["status"] == "active"),
         "Paid + gated", "users", "/subscribers?status=active"),
        ("Drift kicked", sum(1 for s in sessions if s["status"] == "kicked"),
         "Suspended/expired/unknown", "shield", "/audit?filter=suspicious"),
    ])
    body += ('<div class="note">Best-practice flow (Splynx / Sonar / UISP '
             'pattern): gate checklist → PPPoE credentials from package '
             'profile → RADIUS authorize → accounting start/interim → '
             'CoA/disconnect on suspend or expiry → 15-minute drift '
             'reconciliation. RADIUS/MikroTik runs through the adapter '
             'until real FreeRADIUS/MikroTik credentials are configured '
             'in Settings. Activation cannot take money.</div>')
    trs, dialogs = [], []
    for r in waiting:
        gates = DB.activation_gates(DB.get_subscriber(user, r["id"]))
        gate_txt = "<br>".join(
            ("✓ " if ok else "✗ ") + esc(g) for g, ok, _ in gates)
        act = ""
        if can(user, "service.activate"):
            act = (f'<button class="btn small" type="button" onclick="'
                   f'document.getElementById(\'dlg-act-{r["id"]}\')'
                   f'.showModal()">Activate</button>')
            dialogs.append(dialog(
                f"dlg-act-{r['id']}", f"Activate — {r['internet_id']}",
                "Install checklist and speed test are recorded with the job.",
                popup_form("activate", csrf,
                           [("sub_id", "", "hidden", r["id"]),
                            ("speed_test_opt", "Speed test result", "text"),
                            ("checklist_opt",
                             "Checklist (fiber, router scan, PPPoE test)",
                             "text", "fiber ok, router scanned, PPPoE ok")],
                           "Activate connection")))
        trs.append([f"<b>{esc(r['internet_id'])}</b>", esc(r["name"]),
                    esc(r["package_name"]), f"VLAN {r['vlan_id']}",
                    badge(r["status"]), gate_txt, act])
    body += '<div class="card"><h2>Activation queue &amp; gates</h2>' + table(
        ["Internet ID", "Customer", "Package", "VLAN", "Status", "Gates", ""],
        trs) + "</div>"
    body += "".join(dialogs)
    body += '<div class="card"><h2>RADIUS sessions</h2>' + table(
        ["Internet ID", "Customer", "NAS", "IP", "VLAN", "Profile", "Status"],
        [[esc(s["internet_id"]), esc(s["sub_name"] or "—"), esc(s["nas"]),
          esc(s["ip"]), s["vlan_id"], esc(s["profile"]), badge(s["status"])]
         for s in sessions[:60]]) + "</div>"
    if can(user, "radius.reconcile"):
        body += ('<div class="card"><h2>Reconciliation</h2><p class="sub">'
                 'Kicks suspended / terminated / expired / unknown users '
                 'found online. Runs automatically every 15 minutes.</p>'
                 + inline_form("reconcile", csrf, {}, "Run reconciliation",
                               "btn") + "</div>")
    return "Activation & RADIUS", "Activation switches internet — it cannot collect money", body


def page_network(user, csrf, q):
    nodes = DB.list_nodes(user)
    util = DB.vlan_utilisation(user)
    filt = q.get("status", [""])[0]
    shown = [n for n in nodes if not filt or n["status"] == filt]
    body = kpis([
        ("Nodes up", sum(1 for n in nodes if n["status"] == "up"),
         "Click to filter", "signal", "/network?status=up"),
        ("Degraded", sum(1 for n in nodes if n["status"] == "degraded"),
         "Watch utilisation", "alert", "/network?status=degraded"),
        ("Down", sum(1 for n in nodes if n["status"] == "down"),
         "Declare outage if area affected", "alert", "/network?status=down"),
        ("VLANs in use", len(util), "Package-type separation", "box",
         "/packages"),
    ])
    if can(user, "network.manage"):
        body += top_actions([("+ Add / Update Node", "#dlg-node", "")])
    body += '<div class="card"><h2>Network nodes</h2>' + table(
        ["Node", "Kind", "Area", "Status", "Utilisation", "Last seen"],
        [[f"<b>{esc(n['name'])}</b>", esc(n["kind"]), esc(n["area"]),
          badge(n["status"]),
          f'<div class="track" style="width:140px"><div class="fill" '
          f'style="width:{n["utilisation"]}%;background:'
          f'{"#dc2626" if n["utilisation"] >= 85 else "#2563eb"}"></div></div>'
          f'{n["utilisation"]}%',
          esc(n["last_seen"][:16])] for n in shown]) + "</div>"
    body += '<div class="card"><h2>VLAN utilisation</h2>' + table(
        ["VLAN", "Package type", "Subscribers", "Active"],
        [[u["vlan_id"], esc(u["category"]), u["subscribers"], u["active"]]
         for u in util]) + "</div>"
    body += ('<div class="note">Monitoring pattern: NAS/OLT/node polling '
             '(SNMP/syslog when credentials are connected), capacity '
             'alerts at 85% utilisation, drift detection against RADIUS '
             'accounting. Resellers see own-tenant service status only.</div>')
    if can(user, "network.manage"):
        body += dialog(
            "dlg-node", "Add / Update Node", "Same name updates the node.",
            popup_form("node", csrf,
                       [("name", "Node name", "text"),
                        ("kind", "Kind", "select",
                         [(k, k) for k in ("NAS/BNG", "OLT", "Node",
                                           "Switch", "Tower")]),
                        ("area_opt", "Area", "text"),
                        ("status", "Status", "select",
                         [("up", "Up"), ("degraded", "Degraded"),
                          ("down", "Down")]),
                        ("utilisation", "Utilisation %", "number", 0)],
                       "Save node"))
    return "Network Monitoring", "NAS / OLT / node health and VLAN load", body


def page_inventory(user, csrf, q):
    rows = DB.list_inventory(user)
    owner = user["role"] == "owner"
    filt = q.get("status", [""])[0]
    shown = [r for r in rows if not filt or r["status"] == filt]
    buttons = []
    if can(user, "inventory.issue"):
        buttons.append(("Issue Device", "#dlg-issue", ""))
    if can(user, "inventory.manage"):
        buttons.append(("+ Add to Inventory", "#dlg-add-inv", "orange"))
    body = top_actions(buttons) if buttons else ""
    body += kpis([
        ("In stock", sum(1 for r in rows if r["status"] == "in_stock"),
         "Ready to issue", "cube", "/inventory?status=in_stock"),
        ("Issued", sum(1 for r in rows if r["status"] == "issued"),
         "With customers / field workers", "users",
         "/inventory?status=issued"),
        ("Faulty / repair",
         sum(1 for r in rows if r["status"] in ("faulty", "repair")),
         "Not issuable", "alert", "/inventory?status=faulty"),
        ("Total items", len(rows), "All categories", "box", "/inventory"),
    ])
    if user["role"] == "billing":
        body += ('<div class="note">Cashier view: stock and charges only — '
                 'no issue/return and no purchase price.</div>')
    trs = []
    for r in shown:
        acts = ""
        if can(user, "inventory.issue") and r["status"] == "issued":
            acts = inline_form("inv_return", csrf, {"item_id": r["id"]},
                               "Return", "btn small ghost")
        if can(user, "inventory.writeoff") and r["status"] != "written_off":
            acts += " " + inline_form("inv_writeoff", csrf,
                                      {"item_id": r["id"],
                                       "reason": "Owner write-off"},
                                      "Write off", "btn small red")
        issued_to = esc(r["internet_id"] or r.get("issued_to_name") or "—")
        if r.get("issued_to_type"):
            issued_to += f"<br>{esc(r['issued_to_type'].replace('_', ' '))}"
        trs.append([f"<b>{esc(r['serial'])}</b>", esc(r["category"]),
                    esc(r["model"]), esc(r["mac"]),
                    money(r["cost"]) if owner else "—",
                    badge(r["status"]), issued_to, esc(r["location"]), acts])
    body += '<div class="card"><h2>Inventory &amp; CPE</h2>' + table(
        ["Serial", "Category", "Model / item", "MAC",
         "Purchase price (Owner only)", "Status", "Issued to", "Location", ""],
        trs) + "</div>"
    if can(user, "inventory.issue"):
        stock = [(r["id"], f"{r['category']} — {r['model']} — {r['serial']}")
                 for r in rows if r["status"] == "in_stock"]
        subs = [(r["id"], f"{r['internet_id']} — {r['name']} ({r['area']})")
                for r in DB.list_subscribers(user)]
        leads = [(r["id"], f"{r['name']} — {r['area']} — {r['phone']}")
                 for r in DB.list_leads(user)
                 if r["status"] not in ("converted", "lost")] \
            if DB.can_section(user, "leads") else []
        body += dialog(
            "dlg-issue", "Issue Device",
            "Android box, remote, PowerBeam, LiteBeam, steel wire or router "
            "— to a field worker for a new connection, a new customer, a "
            "walk-in customer or a subscriber.",
            popup_form("inv_issue", csrf,
                       [("item_id", "Device / item", "select", stock),
                        ("to_type", "Issue to", "select",
                         [("field_worker", "Field worker (new connection)"),
                          ("lead", "New customer (lead)"),
                          ("walk_in", "Walk-in customer"),
                          ("subscriber", "Subscriber")]),
                        ("sub_id_opt", "Subscriber", "select",
                         [("", "—")] + subs),
                        ("lead_id_opt", "New customer (lead)", "select",
                         [("", "—")] + leads),
                        ("to_name_opt", "Field worker / walk-in name", "text"),
                        ("to_contact_opt", "Contact", "text")],
                       "Issue device"))
    if can(user, "inventory.manage"):
        body += dialog(
            "dlg-add-inv", "Add to Inventory", "Serial and MAC are unique; "
            "leave blank for consumables and the system generates them.",
            popup_form("inv_add", csrf,
                       [("category", "Category", "select",
                        [(c, c) for c in ff.FlashFiber.INVENTORY_CATEGORIES]),
                        ("model", "Model / item name", "text"),
                        ("serial_opt", "Serial number", "text"),
                        ("mac_opt", "MAC", "text"),
                        ("cost", "Purchase price PKR", "number"),
                        ("location_opt", "Location", "text", "Main store")],
                       "Add to Inventory"))
    return "Inventory & CPE", "Issue to field workers, new and walk-in customers", body


def page_complaints(user, csrf, q):
    rows = DB.list_tickets(user)
    outages = DB.list_outages(user)
    filt = q.get("status", [""])[0]
    shown = [r for r in rows if not filt or r["status"] == filt]
    buttons = []
    if can(user, "ticket.create") and user["role"] != "customer":
        buttons.append(("Create Ticket", "#dlg-ticket", ""))
    if can(user, "outage.manage"):
        buttons.append(("Declare Outage", "#dlg-outage", "orange"))
    body = top_actions(buttons) if buttons else ""
    body += kpis([
        ("Open", sum(1 for r in rows if r["status"] == "open"),
         "Waiting assignment", "alert", "/complaints?status=open"),
        ("In progress", sum(1 for r in rows if r["status"] == "in_progress"),
         "Technician working", "signal", "/complaints?status=in_progress"),
        ("Closed", sum(1 for r in rows if r["status"] == "closed"),
         "Resolved tickets", "shield", "/complaints?status=closed"),
        ("Active outages",
         sum(1 for o in outages if o["status"] == "active"),
         "Area incidents", "bolt", "/complaints"),
    ])
    workers = DB.q("SELECT display FROM users WHERE role IN "
                   "('field_worker','technician') AND active=1")
    worker_opts = [(w["display"], w["display"]) for w in workers] + \
        [("", "Other (type in resolution)")]
    trs, dialogs = [], []
    for r in shown:
        acts = ""
        if can(user, "ticket.resolve") and r["status"] != "closed":
            acts += (f'<button class="btn small green" type="button" onclick="'
                     f'document.getElementById(\'dlg-res-{r["id"]}\')'
                     f'.showModal()">Resolve</button> ')
            dialogs.append(dialog(
                f"dlg-res-{r['id']}", f"Resolve ticket #{r['id']}",
                "Who fixed it, where, and how to reach them.",
                popup_form("ticket_resolve", csrf,
                           [("ticket_id", "", "hidden", r["id"]),
                            ("technician", "Technician / field worker",
                             "select", worker_opts),
                            ("area_opt", "Area", "text", r["area"]),
                            ("contact_opt", "Contact", "text"),
                            ("resolution", "Resolution", "text")],
                           "Resolve ticket")))
        if can(user, "ticket.edit"):
            acts += (f'<button class="btn small ghost" type="button" onclick="'
                     f'document.getElementById(\'dlg-tedit-{r["id"]}\')'
                     f'.showModal()">Edit</button> ')
            acts += (f'<details class="menu"><summary class="btn small ghost">'
                     f'Status ▾</summary><div class="menu-items">'
                     + "".join(
                         f'<form method="post" action="/action/ticket_status">'
                         f'<input type="hidden" name="csrf" value="{csrf}">'
                         f'<input type="hidden" name="ticket_id" value="{r["id"]}">'
                         f'<input type="hidden" name="status" value="{st}">'
                         f'<button type="submit">{st.replace("_", " ").title()}'
                         f'</button></form>'
                         for st in ("open", "in_progress", "resolved", "closed"))
                     + '</div></details>')
            dialogs.append(dialog(
                f"dlg-tedit-{r['id']}", f"Edit ticket #{r['id']}", "",
                popup_form("ticket_edit", csrf,
                           [("ticket_id", "", "hidden", r["id"]),
                            ("subject", "Subject", "text", r["subject"]),
                            ("category", "Category", "select",
                             [(c, c) for c in DB.TICKET_ROUTING],
                             r["category"]),
                            ("priority", "Priority", "select",
                             [(p, p) for p in ("Urgent", "High", "Normal",
                                               "Low")], r["priority"]),
                            ("technician_opt", "Technician / field worker",
                             "text", r.get("technician") or ""),
                            ("area_opt", "Area", "text", r["area"]),
                            ("contact_opt", "Contact", "text",
                             r.get("contact") or "")],
                           "Save ticket")))
        trs.append([f"#{r['id']}", esc(r["sub_name"] or "—"),
                    esc(r["category"]), esc(r["priority"]), badge(r["status"]),
                    esc(r["subject"]), esc(r["assignee_role"]),
                    esc(r.get("technician") or "—"),
                    esc(r["sla_due"][:16]) + (" ⚠ breached"
                                               if r["sla_breached"] else ""),
                    acts])
    body += '<div class="card"><h2>Complaints (SLA queue)</h2>' + table(
        ["Ticket", "Customer", "Category", "Priority", "Status", "Subject",
         "Routed to", "Technician", "SLA due", "Action"], trs) + "</div>"
    body += '<div class="card"><h2>Area outages</h2>' + table(
        ["Area", "Title", "VLAN", "Status", "Started", "Notice", ""],
        [[esc(o["area"]), esc(o["title"]), o["vlan_id"] or "—",
          badge(o["status"]), esc(o["started_at"][:16]), esc(o["notice"]),
          inline_form("outage_restore", csrf,
                      {"outage_id": o["id"], "root_cause": "Restored"},
                      "Restore", "btn small green")
          if can(user, "outage.manage") and o["status"] == "active" else ""]
         for o in outages]) + "</div>"
    body += "".join(dialogs)
    if can(user, "ticket.create") and user["role"] != "customer":
        subs = [(r["id"], f"{r['internet_id']} — {r['name']}")
                for r in DB.list_subscribers(user)]
        body += dialog(
            "dlg-ticket", "Create Ticket", "Category decides which officer "
            "owns it — billing tickets never go to Activation and the "
            "reverse.",
            popup_form("ticket", csrf,
                       [("sub_id", "Subscriber", "select", subs),
                        ("category", "Category", "select",
                         [(c, c) for c in DB.TICKET_ROUTING]),
                        ("priority", "Priority", "select",
                         [(p, p) for p in ("Urgent", "High", "Normal", "Low")]),
                        ("subject", "Subject", "text")], "Create Ticket"))
    if can(user, "outage.manage"):
        body += dialog(
            "dlg-outage", "Declare Outage", "Area incident with customer "
            "notice.",
            popup_form("outage", csrf,
                       [("area", "Area", "text"), ("title", "Title", "text"),
                        ("vlan_id_opt", "VLAN (optional)", "number"),
                        ("notice_opt", "Customer notice", "text")],
                       "Declare Outage"))
    return "Complaints & Outages", "Create Ticket and Declare Outage on top", body


def page_resellers(user, csrf, q):
    rows = DB.list_resellers(user)
    body = top_actions([("+ Add Reseller", "#dlg-add-reseller", "")]) \
        if can(user, "reseller.manage") else ""
    if user["role"] == "billing":
        body += ('<div class="note">Cashier view: reseller settlements only '
                 '— no reseller management.</div>')
    elif user["role"] == "reseller":
        body += ('<div class="note">Your earnings: commission on verified '
                 'collected money only. You see only your own tenant.</div>')
    if can(user, "reseller.manage"):
        reqs = DB.list_reseller_requests(user)
        pending = [r for r in reqs if r["status"] == "pending"]
        if pending:
            rtrs = []
            for r in pending:
                acts = inline_form("reseller_request_decide", csrf,
                                   {"request_id": r["id"], "approve": "1"},
                                   "Approve", "btn small green")
                acts += " " + inline_form(
                    "reseller_request_decide", csrf,
                    {"request_id": r["id"], "approve": "0"}, "Reject",
                    "btn small red")
                rtrs.append([f"<b>{esc(r['business'] or r['name'])}</b>",
                             esc(r["name"]), esc(r["contact"]), esc(r["area"]),
                             r["estimated_customers"],
                             esc(r["description"] or "—"),
                             esc(r["created_at"][:10]), acts])
            body += ('<div class="card"><h2>Reselling requests from '
                     'homepage</h2>' + table(
                         ["Business", "Name", "Contact", "Area",
                          "Est. customers", "Description", "Date", ""],
                         rtrs) + "</div>")
    trs, dialogs = [], []
    for r in rows:
        act = ""
        if can(user, "reseller.manage"):
            act = (f'<button class="btn small ghost" type="button" onclick="'
                   f'document.getElementById(\'dlg-res-{r["id"]}\')'
                   f'.showModal()">Edit</button> ')
            act += inline_form("reseller_suspend", csrf,
                               {"tenant_id": r["id"],
                                "suspend": "0" if r["status"] == "suspended"
                                else "1"},
                               "Reactivate" if r["status"] == "suspended"
                               else "Suspend", "btn small ghost")
            dialogs.append(dialog(
                f"dlg-res-{r['id']}", f"Edit reseller — {r['name']}",
                "Details and bandwidth deal pricing.",
                popup_form("reseller_edit", csrf,
                           [("tenant_id", "", "hidden", r["id"]),
                            ("name", "Name / business", "text", r["name"]),
                            ("territory_opt", "Territory / area", "text",
                             r["territory"]),
                            ("contact_opt", "Contact", "text",
                             r.get("contact") or ""),
                            ("email_opt", "Email", "email",
                             r.get("email") or ""),
                            ("bandwidth_mbps", "Bandwidth deal Mbps",
                             "number", r.get("bandwidth_mbps") or 0),
                            ("deal_price", "Bandwidth deal price PKR/month",
                             "number", r.get("deal_price") or 0),
                            ("commission_pct", "Commission %", "number",
                             r["commission_pct"]),
                            ("status", "Status", "select",
                             [("active", "Active"),
                              ("suspended", "Suspended")], r["status"])],
                           "Save reseller")))
        deal = (f"{r.get('bandwidth_mbps') or 0} Mbps • "
                f"{money(r.get('deal_price') or 0)}/month")
        trs.append([f"<b>{esc(r['name'])}</b>", esc(r["code"]),
                    esc(r["territory"]), esc(r.get("contact") or "—"),
                    deal, r["active_customers"], money(r["collected"]),
                    f"{r['commission_pct']}%", money(r["commission_earned"]),
                    money(r["wallet"]), badge(r["status"]), act])
    body += '<div class="card"><h2>Resellers / settlements</h2>' + table(
        ["Reseller", "Code", "Territory", "Contact", "Bandwidth deal",
         "Active customers", "Verified collected", "Commission %",
         "Commission earned", "Wallet", "Status", ""], trs) + "</div>"
    body += "".join(dialogs)
    if can(user, "reseller.manage"):
        body += dialog(
            "dlg-add-reseller", "Add Reseller",
            "Owner rights on own customers only — never the main company.",
            popup_form("reseller", csrf,
                       [("code", "Code", "text"),
                        ("name", "Name / business", "text"),
                        ("territory_opt", "Territory / area", "text"),
                        ("contact_opt", "Contact", "text"),
                        ("email_opt", "Email", "email"),
                        ("bandwidth_mbps", "Bandwidth deal Mbps", "number"),
                        ("deal_price", "Bandwidth deal price PKR/month",
                         "number"),
                        ("commission_pct", "Commission %", "number"),
                        ("username_opt", "Login username", "text"),
                        ("password_opt", "Login password (min 8)", "password")],
                       "Create reseller"))
    return "Resellers", "Add/edit details and bandwidth deal pricing", body


def page_email(user, csrf, q):
    rows = DB.list_email_alerts(user)
    filt = q.get("status", [""])[0]
    shown = [r for r in rows if not filt or r["status"] == filt or
             (filt == "sent" and r["status"].startswith("sent"))]
    buttons = []
    if can(user, "email.run"):
        buttons.append(("Run Scheduler", "#dlg-run-sched", ""))
    if can(user, "settings.manage"):
        buttons.append(("Sender Settings", "#dlg-sender", "orange"))
    body = top_actions(buttons) if buttons else ""
    body += kpis([
        ("Alerts", len(rows), "2d / 1d / 4h + renewal", "mail", "/email"),
        ("Scheduled", sum(1 for r in rows if r["status"] == "scheduled"),
         "From expiry date/time", "alert", "/email?status=scheduled"),
        ("Sent", sum(1 for r in rows if r["status"].startswith("sent")),
         "SMTP when configured", "shield", "/email?status=sent"),
        ("Failed / opted out",
         sum(1 for r in rows if r["status"] in ("failed", "opted_out")),
         "Retry + fallback worklist", "receipt", "/email?status=failed"),
    ])
    body += ('<div class="note">Expiry reminders go 2 days, 1 day and 4 '
             'hours before expiration; renewal confirmation sends '
             'immediately after verified payment. Re-running the scheduler '
             'never duplicates an email.</div>')
    trs = []
    for r in shown:
        act = inline_form("email_resend", csrf, {"alert_id": r["id"]},
                          "Resend", "btn small ghost") \
            if can(user, "email.resend") and r["status"] in ("failed",
                                                             "scheduled") else ""
        trs.append([esc(r["alert_type"]), f"{esc(r['sub_name'])}<br>"
                    f"{esc(r['internet_id'])}", esc(r["recipient_masked"]),
                    esc(r["subject"]), esc(r["scheduled_at"][:16]),
                    esc((r["sent_at"] or "—")[:16]), badge(r["status"]),
                    r["attempts"], act])
    body += '<div class="card"><h2>Email alerts &amp; delivery log</h2>' + table(
        ["Type", "Customer", "Recipient", "Subject", "Scheduled", "Sent",
         "Status", "Tries", ""], trs) + "</div>"
    if can(user, "email.run"):
        body += dialog(
            "dlg-run-sched", "Run Scheduler",
            "Sends every due alert once. Safe to run repeatedly.",
            popup_form("email_run", csrf, [], "Run Scheduler"))
    if can(user, "settings.manage"):
        s = DB.public_settings(user)
        body += dialog(
            "dlg-sender", "Sender Settings",
            "SMTP account that sends alerts from the company name. "
            "Password is write-only and never shown back.",
            popup_form("sender", csrf,
                       [("smtp_from", "From address", "text", s["smtp_from"]),
                        ("smtp_host_opt", "SMTP host", "text", s["smtp_host"]),
                        ("smtp_port", "SMTP port", "number", s["smtp_port"]),
                        ("smtp_user_opt", "SMTP user", "text", s["smtp_user"]),
                        ("smtp_pass_opt",
                         "SMTP password (blank keeps current)", "password")],
                       "Save sender"))
    return "Email Alerts", "Run Scheduler and Sender on top", body


def page_reports(user, csrf, q):
    r = DB.report_summary(user)
    if "my_jobs" in r:
        body = kpis([
            ("My jobs", sum(j["n"] for j in r["my_jobs"]),
             "Your activation work", "bolt", "/activation"),
            ("Completed", sum(j["n"] for j in r["my_jobs"]
                              if j["status"] == "complete"),
             "Click for queue", "shield", "/activation"),
        ])
        body += '<div class="card"><h2>Recent jobs — click a customer</h2>' \
            + table(["Internet ID", "Customer", "Speed test", "Status",
                     "Completed"],
                    [[f'<a href="/subscribers?q={esc(j["internet_id"])}">'
                      f'{esc(j["internet_id"])}</a>', esc(j["sub_name"]),
                      esc(j["speed_test"] or "—"), badge(j["status"]),
                      esc((j["completed_at"] or "—")[:16])]
                     for j in r["recent_jobs"]]) + "</div>"
        return "Reports (my jobs)", "Your activation work only — no money data", body
    d = r["dashboard"]
    body = kpis([
        ("Collected this month", money(d["collected_month"]),
         "Verified only — click for payments", "card",
         "/payments?status=verified"),
        ("Outstanding", money(d["outstanding"]), "Unpaid + partial",
         "alert", "/billing?status=unpaid"),
        ("Active subscribers", d["active_subscribers"], "Click for list",
         "users", "/subscribers?status=active"),
        ("Pending TID", d["pending_tid"], "Awaiting verification",
         "receipt", "/payments?status=pending"),
        ("New today", d["new_today"], "Click for list", "plus",
         "/subscribers?filter=new_today"),
        ("Expired today", d["expired_today"], "No renewal yet", "alert",
         "/subscribers?filter=expired_today"),
        ("Open complaints", d["open_tickets"], "Click for queue", "alert",
         "/complaints?status=open"),
        ("Inactive", d["inactive_subscribers"], "Click for list", "shield",
         "/subscribers?filter=inactive"),
    ])
    body += '<div class="grid2"><div class="card"><h2>Collections by provider</h2>' \
        + table(["Provider", "Payments", "Total"],
                [[f'<a href="/payments?status=verified">{esc(x["provider"])}</a>',
                  x["n"], money(x["total"])] for x in r["by_method"]]) + "</div>"
    body += '<div class="card"><h2>Subscribers by status</h2>' + table(
        ["Status", "Count"],
        [[f'<a href="/subscribers?status={esc(x["status"])}">'
          f'{badge(x["status"])}</a>', x["n"]] for x in r["by_status"]]) \
        + "</div></div>"
    body += '<div class="grid2"><div class="card"><h2>Active by area</h2>' + table(
        ["Area", "Active"],
        [[f'<a href="/subscribers?status=active&area={esc(x["area"])}">'
          f'{esc(x["area"])}</a>', x["n"]] for x in r["by_area"]]) + "</div>"
    body += '<div class="card"><h2>Active by package</h2>' + table(
        ["Type", "Speed", "Active"],
        [[f'<a href="/packages">{esc(x["category"])}</a>',
          f"{x['down_mbps']} Mbps", x["n"]] for x in r["by_package"]]) \
        + "</div></div>"
    body += ('<p><a class="btn ghost" href="/export/invoices.csv">Export '
             'invoices CSV</a> <a class="btn ghost" '
             'href="/export/payments.csv">Export payments CSV</a></p>')
    return "Reports", "Everything clicks through to its details", body


def page_audit(user, csrf, q):
    filt = q.get("filter", [""])[0]
    rows = DB.list_audit(user, limit=100, filt=filt)
    ok = DB.verify_audit_chain()
    body = kpis([
        ("All entries", "View", "Full trail", "shield", "/audit"),
        ("Suspicious", "Filter", "Denied, duplicate, blocked, alerts",
         "alert", "/audit?filter=suspicious"),
        ("Failed", "Filter", "Failed, denied, rejected", "alert",
         "/audit?filter=failed"),
        ("Double operations", "Filter",
         "Same action twice in one minute / duplicates", "receipt",
         "/audit?filter=double"),
    ])
    body += (f'<div class="note{" warn" if not ok else ""}">Hash chain: '
             f'<b>{"VERIFIED ✓" if ok else "BROKEN ✗ — investigate"}</b>. '
             f'Edit, reverse and delete append a linked correction entry; '
             f'the original row is never changed or removed, so the chain '
             f'always verifies.</div>')
    trs, dialogs = [], []
    for r in rows:
        acts = ""
        if can(user, "audit.correct"):
            acts = (f'<details class="menu"><summary class="btn small ghost">'
                    f'Edit ▾</summary><div class="menu-items">'
                    + "".join(
                        f'<button type="button" onclick="document.'
                        f'getElementById(\'dlg-audit-{r["id"]}-{kind}\')'
                        f'.showModal()">{kind.title()}</button>'
                        for kind in ("edit", "reverse", "delete"))
                    + '</div></details>')
            for kind in ("edit", "reverse", "delete"):
                dialogs.append(dialog(
                    f"dlg-audit-{r['id']}-{kind}",
                    f"{kind.title()} audit entry #{r['id']}",
                    "A correction entry is appended and linked to this "
                    "row. The original stays and the hash chain verifies.",
                    popup_form("audit_correct", csrf,
                               [("audit_id", "", "hidden", r["id"]),
                                ("kind", "", "hidden", kind),
                                ("note_opt", "Note / corrected detail",
                                 "text")],
                               kind.title() + " entry")))
        marks = ", ".join(r.get("corrections") or [])
        trs.append([esc(r["ts"][:16]), esc(r["username"]), esc(r["role"]),
                    esc(r["action"]),
                    f"{esc(r['entity'])} {esc(r['entity_id'])}",
                    esc(r["detail"]) + (f"<br><b>{esc(marks)}</b>"
                                        if marks else ""),
                    esc(r["hash"][:10]) + "…", acts])
    body += '<div class="card"><h2>Audit trail</h2>' + table(
        ["Time", "User", "Role", "Action", "Entity", "Detail", "Hash", ""],
        trs) + "</div>"
    body += "".join(dialogs)
    return "Audit Trail", "Suspicious, failed and double-operation filters", body


ROLE_FORMS = [
    ("field_worker", "Field Worker",
     [("phone", "Contact number"), ("area", "Working area"),
      ("vehicle_opt", "Vehicle / bike"), ("cnic_opt", "CNIC")]),
    ("technician", "Technician",
     [("phone", "Contact number"), ("area", "Working area"),
      ("skill_opt", "Skill (fiber / wireless / router)"),
      ("cnic_opt", "CNIC")]),
    ("billing", "Cashier (Billing Officer)",
     [("phone", "Contact number"), ("counter_opt", "Counter / branch"),
      ("cnic_opt", "CNIC")]),
    ("activation", "Activation Officer",
     [("phone", "Contact number"), ("area", "Working area"),
      ("cnic_opt", "CNIC")]),
    ("network_officer", "Network Monitoring Officer",
     [("phone", "Contact number"), ("shift_opt", "Shift"),
      ("cnic_opt", "CNIC")]),
    ("inventory_manager", "Inventory Manager",
     [("phone", "Contact number"), ("store_opt", "Store / warehouse"),
      ("cnic_opt", "CNIC")]),
    ("auditor", "Auditor",
     [("phone", "Contact number"), ("firm_opt", "Firm / department")]),
    ("reporting", "Reporting Officer",
     [("phone", "Contact number"), ("department_opt", "Department")]),
    ("owner", "Owner",
     [("phone", "Contact number"), ("cnic_opt", "CNIC")]),
    ("reseller", "Reseller",
     [("phone", "Contact number"), ("territory_opt", "Territory / area"),
      ("bandwidth_mbps", "Bandwidth deal Mbps"),
      ("deal_price", "Bandwidth deal price PKR/month"),
      ("commission_pct", "Commission %")]),
]


def page_staff(user, csrf, q):
    rows = DB.list_staff(user)
    body = top_actions([("Create Account", "#dlg-staff", "")]) \
        if can(user, "staff.manage") else ""
    body += '<div class="card"><h2>Staff &amp; roles</h2>' + table(
        ["Name", "Username", "Role", "Contact", "Area", "Tenant", "Active",
         "Since", ""],
        [[esc(r["display"]), esc(r["username"]),
          esc(ff.ROLE_LABELS.get(r["role"], r["role"])),
          esc(r.get("phone") or "—"), esc(r.get("area") or "—"),
          esc(r.get("tenant_name") or "—"),
          "Yes" if r["active"] else "No", esc(r["created_at"][:10]),
          (f'<button class="btn small ghost" type="button" onclick="'
           f'document.getElementById(\'dlg-staffedit-{r["id"]}\')'
           f'.showModal()">Edit</button>'
           if can(user, "staff.manage") else "")]
         for r in rows]) + "</div>"
    dialogs = []
    if can(user, "staff.manage"):
        for r in rows:
            dialogs.append(dialog(
                f"dlg-staffedit-{r['id']}",
                f"Edit account — {r['username']}",
                "Username and password are editable; blank password keeps "
                "the current one.",
                popup_form("staff_edit", csrf,
                           [("user_id", "", "hidden", r["id"]),
                            ("display", "Full name", "text", r["display"]),
                            ("username", "Username", "text", r["username"]),
                            ("password_opt", "New password (min 8)",
                             "password"),
                            ("phone_opt", "Contact", "text",
                             r.get("phone") or ""),
                            ("area_opt", "Area", "text", r.get("area") or ""),
                            ("active", "Active", "select",
                             [("1", "Yes"), ("0", "No")], r["active"])],
                           "Save account")))
    workers = DB.list_field_workers(user)
    body += '<div class="card"><h2>Field Workers</h2>' + table(
        ["Name", "Username", "Role", "Contact", "Area", "Active"],
        [[esc(r["display"]), esc(r["username"]),
          esc(ff.ROLE_LABELS.get(r["role"], r["role"])),
          esc(r.get("phone") or "—"), esc(r.get("area") or "—"),
          "Yes" if r["active"] else "No"] for r in workers]) + "</div>"
    body += ('<div class="note">One primary role per account — roles never '
             'collide. Cashier cannot activate; Activation cannot take '
             'money; field and technical roles cannot touch prices, '
             'settings or other tenants; Auditor/Reporting cannot change '
             'anything.</div>')
    body += "".join(dialogs)
    if can(user, "staff.manage"):
        forms = ROLE_FORMS if user["role"] == "owner" else [
            f for f in ROLE_FORMS if f[0] in ("billing", "activation",
                                              "field_worker", "technician")]
        role_opts = "".join(f'<option value="{k}">{esc(t)}</option>'
                            for k, t, _ in forms)
        sections = ""
        for key, label, fields in forms:
            inputs = "".join(
                f'<label>{esc(fl)}<input name="f_{key}_{fn}" '
                f'type="{"number" if fn in ("bandwidth_mbps", "deal_price", "commission_pct") else "text"}">'
                f'</label>' for fn, fl in fields)
            sections += (f'<div class="role-fields" id="rf-{key}" '
                         f'style="display:none"><div class="form">{inputs}'
                         f'</div></div>')
        body += dialog(
            "dlg-staff", "Create Account",
            "Each role has its own registration form and its own "
            "permission boundary.",
            f'''<form method="post" action="/action/staff" >
<input type="hidden" name="csrf" value="{csrf}">
<div class="form">
<label>Role<select name="role" id="staff-role" onchange="staffRole()">
{role_opts}</select></label>
<label>Full name<input name="display" required></label>
<label>Username<input name="username" required></label>
<label>Password (min 8)<input name="password" type="password" required></label>
</div>{sections}
<div class="dlg-actions">
<button class="btn ghost" type="button"
 onclick="this.closest('dialog').close()">Cancel</button>
<button class="btn" type="submit">Create Account</button></div></form>
<script>function staffRole(){{var v=document.getElementById('staff-role').value;
document.querySelectorAll('.role-fields').forEach(function(e){{
e.style.display=(e.id==='rf-'+v)?'block':'none';}});}}staffRole();</script>''')
    return "Staff & Roles", "Different registration form per role", body


def page_settings(user, csrf, q):
    s = DB.public_settings(user)
    me = DB.one("SELECT * FROM users WHERE id=?", (user["id"],))
    body = '<div class="card"><h2>My account</h2>' + form(
        "profile", csrf,
        [("display", "Full name", "text", me["display"]),
         ("username", "Username", "text", me["username"]),
         ("password_opt", "New password (blank keeps current)", "password"),
         ("phone_opt", "Contact", "text", me.get("phone") or ""),
         ("area_opt", "Area", "text", me.get("area") or "")],
        "Save my account") + \
        '<p class="sub">Session signs out after 45 minutes of inactivity. ' \
        'Logout ends the session immediately.</p></div>'
    if user["role"] == "reseller":
        body += ('<div class="card"><h2>My profile</h2><p class="sub">'
                 f"{esc(user['display'])} — reseller tenant owner. "
                 "Main-company settings, staff, upstream costs and other "
                 "resellers are outside your tenant and never shown.</p>"
                 "</div>")
        return "My Profile", "Own tenant only", body
    if can(user, "settings.manage"):
        body += '<div class="card"><h2>Company settings — everything editable</h2>' + form(
            "settings", csrf,
            [("company_name", "Company name", "text", s["company_name"]),
             ("support_phone_opt", "Support phone", "text",
              s.get("support_phone") or ""),
             ("support_email_opt", "Support email", "email",
              s.get("support_email") or ""),
             ("office_address_opt", "Office address", "text",
              s.get("office_address") or ""),
             ("tax_pct", "Tax %", "number", s["tax_pct"]),
             ("grace_days_opt", "Grace days before suspension", "number",
              s.get("grace_days") or 0),
             ("session_minutes_opt", "Session inactivity minutes", "number",
              s.get("session_minutes") or 45),
             ("smtp_host_opt", "SMTP host", "text", s["smtp_host"]),
             ("smtp_port", "SMTP port", "number", s["smtp_port"]),
             ("smtp_user_opt", "SMTP user", "text", s["smtp_user"]),
             ("smtp_pass_opt", "SMTP password (blank keeps current)",
              "password"),
             ("smtp_from", "From address", "text", s["smtp_from"]),
             ("radius_mode", "RADIUS mode", "select",
              [("simulated", "Adapter (simulated)"),
               ("freeradius", "FreeRADIUS / MikroTik")], s["radius_mode"]),
             ("radius_host_opt", "RADIUS / MikroTik host", "text",
              s.get("radius_host") or ""),
             ("radius_secret_opt", "RADIUS secret (blank keeps current)",
              "password")],
            "Save settings") + "</div>"
        body += (f'<div class="note">Last backup: '
                 f'{esc(DB.get_setting("last_backup", "never"))}. Passwords '
                 f'and secrets are write-only and never displayed back.</div>')
        body += ('<div class="card"><h2>Backup &amp; restore</h2>'
                 '<p class="sub">Backup writes a timestamped SQLite copy '
                 'with SHA-256. Restore validates the file, takes a safety '
                 'backup of live data first, then reconciles RADIUS so '
                 'unpaid/suspended users never come back online.</p>'
                 + inline_form("backup", csrf, {}, "Create backup now", "btn")
                 + form("restore", csrf,
                        [("backup_name", "Backup file name (in backups/)",
                          "text"),
                         ("confirmation", "Type RESTORE to confirm", "text"),
                         ("reason", "Reason", "text")],
                        "Restore backup") + "</div>")
    else:
        body += '<div class="card"><h2>Company</h2>' + table(
            ["Setting", "Value"],
            [[esc(k), esc(v)] for k, v in s.items()
             if not k.endswith("_set")]) + "</div>"
    return "Settings & Backup", "Username, password and everything editable", body


def page_portal(user, csrf, q):
    sub = DB.get_subscriber(user, user["subscriber_id"])
    invs = DB.q("SELECT * FROM invoices WHERE subscriber_id=? ORDER BY id DESC",
                (sub["id"],))
    pays = DB.q("SELECT * FROM payments WHERE subscriber_id=? ORDER BY id DESC",
                (sub["id"],))
    body = kpis([
        ("My package", f"{sub['down_mbps']} Mbps", sub["package_name"], "box"),
        ("Status", sub["status"].title(),
         f"Expiry {(sub['expiry_at'] or '—')[:16]}", "bolt"),
        ("Balance due", money(sum(i["total"] - i["paid"] for i in invs)),
         "Pay cash or online with TID", "card"),
        ("Internet ID", sub["internet_id"], sub["area"], "users"),
    ])
    body += '<div class="card"><h2>My bills</h2>' + table(
        ["Invoice", "Month", "Total", "Paid", "Status", ""],
        [[esc(i["serial"]), esc(i["period"]), money(i["total"]),
          money(i["paid"]), badge(i["status"]),
          f'<a class="btn small ghost" target="_blank" '
          f'href="/print/invoice/{i["id"]}">Print</a>'] for i in invs]) + "</div>"
    body += '<div class="card"><h2>My payments</h2>' + table(
        ["Receipt", "Amount", "Provider", "TID", "Status"],
        [[esc(p["receipt_serial"]), money(p["amount"]), esc(p["provider"]),
          esc(p["tid_raw"] or "—"), badge(p["status"])] for p in pays]) + "</div>"
    body += '<div class="card"><h2>Email alerts &amp; complaint</h2>' + \
        inline_form("optout", csrf,
                    {"sub_id": sub["id"],
                     "optout": "0" if sub["email_optout"] else "1"},
                    "Resume expiry reminders" if sub["email_optout"]
                    else "Stop expiry reminders (renewal email still sends)",
                    "btn ghost") + form(
            "ticket", csrf,
            [("sub_id", "", "hidden", sub["id"]),
             ("category", "Category", "select",
              [(c, c) for c in DB.TICKET_ROUTING]),
             ("priority", "Priority", "select",
              [(p, p) for p in ("Urgent", "High", "Normal", "Low")]),
             ("subject", "Describe the problem", "text")],
            "Submit complaint") + "</div>"
    return "My Account", "Customer portal — your connection only", body



PAGES = {"dashboard": page_dashboard, "subscribers": page_subscribers,
         "leads": page_leads, "packages": page_packages,
         "companies": page_companies, "billing": page_billing,
         "payments": page_payments, "activation": page_activation,
         "network": page_network, "inventory": page_inventory,
         "complaints": page_complaints, "resellers": page_resellers,
         "email": page_email, "reports": page_reports, "audit": page_audit,
         "staff": page_staff, "settings": page_settings,
         "portal": page_portal}


# ------------------------------------------------------------------- actions
def do_action(user, name, f):
    g = lambda k, d="": f.get(k, [d])[0]
    gi = lambda k, d=0: int(float(g(k) or d))
    if name == "subscriber":
        sid = DB.create_subscriber(
            user, g("name"), g("nic"), g("phone"), g("area"), gi("package_id"),
            email=g("email_opt"), address=g("address_opt"),
            router_sn=g("router_sn_opt"), router_mac=g("router_mac_opt"),
            custom_price=gi("custom_price_opt") or None)
        return f"Subscriber created (id {sid}). Invoice + verified payment, then Activation can switch on."
    if name == "subscriber_edit":
        DB.update_subscriber(user, gi("sub_id"), g("name"), g("phone"),
                             g("area"), g("email_opt"), g("address_opt"),
                             g("router_sn_opt"), g("router_mac_opt"))
        return "Subscriber details saved."
    if name == "subscriber_package":
        DB.change_package(user, gi("sub_id"), gi("package_id"),
                          gi("custom_price_opt") or None)
        return "Package updated; sale price applies to new invoices."
    if name == "subscriber_delete":
        DB.delete_subscriber(user, gi("sub_id"), g("reason_opt"))
        return "User deleted (history and Internet ID retained)."
    if name == "lead":
        DB.create_lead(user, g("name"), g("phone"), g("area"), g("source"),
                       gi("package_id"), g("appointment_opt"))
        return "Lead added."
    if name == "lead_status":
        DB.update_lead(user, gi("lead_id"), g("status"))
        return "Lead updated."
    if name == "lead_survey":
        DB.update_lead(user, gi("lead_id"), "survey",
                       survey=g("survey_opt"),
                       field_worker=g("field_worker"),
                       appointment=g("appointment_opt"))
        return f"Survey started — field worker {g('field_worker')} assigned."
    if name == "lead_result":
        DB.lead_result(user, gi("lead_id"), g("outcome"), nic=g("nic"),
                       router_sn=g("router_sn"),
                       router_mac=g("router_mac_opt"), email=g("email_opt"),
                       package_id=gi("package_id") or None)
        return {"convert": "Lead converted to subscriber (pending "
                            "activation).",
                "unavailable": "Lead closed: Unavailable Service.",
                "no_response": "Lead closed: Customer Did Not Respond."
                }.get(g("outcome"), "Lead updated.")
    if name == "lead_delete":
        DB.delete_lead(user, gi("lead_id"))
        return "Lead deleted."
    if name == "lead_convert":
        DB.convert_lead(user, gi("lead_id"), g("nic"), g("router_sn"),
                        g("router_mac_opt"), email=g("email_opt"))
        return "Lead converted to subscriber (pending activation)."
    if name == "package":
        DB.create_package(user, gi("company_id"), g("name"), g("category"),
                          gi("down"), gi("up"), gi("price"), gi("cost"),
                          gi("vlan_id"))
        return "Package created with VLAN + RADIUS profile binding."
    if name == "package_edit":
        DB.update_package(user, gi("package_id"), gi("company_id"),
                          g("name"), g("category"), gi("down"), gi("up"),
                          gi("price"), gi("cost"), gi("vlan_id"),
                          qos=g("qos_opt") or "Standard",
                          published=gi("published", 1), active=gi("active", 1))
        return "Package saved. Sale price applies everywhere; purchase "
        "price stays Owner-only."
    if name == "vlan":
        DB.create_vlan(user, gi("vlan_id"), g("name"), g("purpose_opt"),
                       g("ip_pool_opt"), g("policy_opt"))
        return "VLAN registered."
    if name == "vlan_edit":
        DB.update_vlan(user, gi("row_id"), g("name"), g("purpose_opt"),
                       g("ip_pool_opt"), g("policy_opt"))
        return "VLAN saved."
    if name == "company":
        DB.create_company(user, g("name"), g("kind"),
                          contact=g("contact_opt"), capacity=gi("capacity"),
                          note=g("note_opt"), deal_price=gi("deal_price"),
                          contract_end=g("contract_end_opt"))
        return "Company added."
    if name == "company_edit":
        DB.update_company(user, gi("company_id"), g("name"), g("kind"),
                          g("contact_opt"), gi("capacity"),
                          gi("deal_price"), g("note_opt"), g("status"),
                          g("contract_end_opt"))
        return "Company saved."
    if name == "invoice":
        DB.create_invoice(user, gi("sub_id"))
        return "Invoice created."
    if name == "generate_invoices":
        n = DB.generate_monthly_invoices(user)
        return f"{n} invoice(s) generated. Re-running creates no duplicates."
    if name == "invoice_unpaid":
        DB.mark_invoice_unpaid(user, gi("invoice_id"), g("reason"))
        return "Invoice made unpaid; verified payments reversed and "
        "audit-logged."
    if name == "checkout":
        receipts = DB.checkout(
            user, gi("sub_id"), gi("amount"), gi("advance"),
            method=g("method"), provider=g("provider"),
            merchant=g("merchant_opt"), tid=g("tid_opt"),
            payer=g("payer_opt"))
        return (f"Checkout complete: {len(receipts)} receipt(s) recorded"
                + (" with advance for the next month."
                   if gi("advance") else "."))
    if name == "payment_edit":
        DB.edit_payment(user, gi("payment_id"), amount=gi("amount"),
                        provider=g("provider_opt") or None,
                        merchant=g("merchant_opt") or None,
                        tid=g("tid_opt") or None,
                        payer=g("payer_opt") or None,
                        paid_at=g("paid_at_opt") or None,
                        note=g("note_opt") or None,
                        new_status=g("status"))
        return "Payment saved."
    if name == "discount_req":
        DB.request_discount(user, gi("invoice_id"), gi("amount"), g("reason"))
        return "Discount requested — Owner (not the maker) must approve."
    if name == "payment":
        pid = DB.record_payment(
            user, gi("invoice_id"), gi("amount"), method=g("method"),
            provider=g("provider"), merchant=g("merchant_opt"),
            tid=g("tid_opt"), payer=g("payer_opt"),
            idempotency_key=g("idem_opt") or None)
        pay = DB.one("SELECT status, receipt_serial FROM payments WHERE id=?",
                     (pid,))
        return (f"Payment {pay['receipt_serial']} recorded — status "
                f"{pay['status']}" + (" (TID verification pending; invoice "
                "not cleared yet)" if pay["status"] == "pending" else ""))
    if name == "verify":
        DB.verify_payment(user, gi("payment_id"), approve=True)
        return "Payment verified and applied. Renewal email queued."
    if name == "reject":
        DB.verify_payment(user, gi("payment_id"), approve=False)
        return "Payment rejected. TID remains consumed."
    if name == "reverse":
        DB.reverse_payment(user, gi("payment_id"), g("reason"))
        return "Payment reversed (record kept, TID stays consumed)."
    if name == "cash_close":
        r = DB.cash_closing(user, gi("counted"))
        return (f"Cash closed: expected {money(r['expected'])}, counted "
                f"{money(r['counted'])}, variance {money(r['variance'])}"
                + (" — ALERT above PKR 500" if r["alert"] else ""))
    if name == "activate":
        DB.activate(user, gi("sub_id"),
                    speed_test=g("speed_test_opt") or "checked at install",
                    checklist={"note": g("checklist_opt")})
        return "Activated (RADIUS session started)."
    if name == "node":
        DB.upsert_node(user, g("name"), g("kind"), g("area_opt"),
                       g("status"), gi("utilisation"))
        return "Network node saved."
    if name == "suspend":
        DB.suspend(user, gi("sub_id"))
        return "Suspended; live session kicked (simulated)."
    if name == "reconcile":
        drift = DB.radius_reconcile(user)
        return f"Reconciliation done: {len(drift)} drift session(s) kicked."
    if name == "inv_add":
        DB.add_inventory(user, g("serial_opt"), g("mac_opt"), g("model"),
                         gi("cost"), category=g("category"),
                         location=g("location_opt") or "Main store")
        return "Item added to inventory."
    if name == "inv_issue":
        DB.issue_inventory(user, gi("item_id"),
                           gi("sub_id_opt") or None,
                           to_type=g("to_type"),
                           to_name=g("to_name_opt"),
                           to_contact=g("to_contact_opt"),
                           lead_id=gi("lead_id_opt") or None)
        return "Device issued."
    if name == "inv_return":
        DB.return_inventory(user, gi("item_id"))
        return "Device returned to stock."
    if name == "inv_writeoff":
        DB.writeoff_inventory(user, gi("item_id"), g("reason"))
        return "Device written off (Owner)."
    if name == "ticket":
        DB.create_ticket(user, gi("sub_id"), g("category"), g("subject"),
                         g("priority"))
        return "Complaint created and routed by category."
    if name == "ticket_resolve":
        DB.resolve_ticket(user, gi("ticket_id"), g("resolution"),
                          technician=g("technician"), area=g("area_opt"),
                          contact=g("contact_opt"))
        return "Ticket resolved."
    if name == "ticket_edit":
        DB.edit_ticket(user, gi("ticket_id"), subject=g("subject"),
                       category=g("category"), priority=g("priority"),
                       technician=g("technician_opt"), area=g("area_opt"),
                       contact=g("contact_opt"))
        return "Ticket saved."
    if name == "ticket_status":
        DB.edit_ticket(user, gi("ticket_id"), status=g("status"))
        return "Ticket status updated."
    if name == "outage":
        DB.create_outage(user, g("area"), g("title"),
                         gi("vlan_id_opt") or None, g("notice_opt"))
        return "Outage declared."
    if name == "outage_restore":
        DB.restore_outage(user, gi("outage_id"), g("root_cause"))
        return "Outage restored."
    if name == "reseller":
        DB.create_reseller(user, g("code"), g("name"), g("territory_opt"),
                           gi("commission_pct"), g("username_opt") or None,
                           g("password_opt") or None,
                           contact=g("contact_opt"), email=g("email_opt"),
                           bandwidth_mbps=gi("bandwidth_mbps"),
                           deal_price=gi("deal_price"))
        return "Reseller tenant created (isolated)."
    if name == "reseller_edit":
        DB.update_reseller(user, gi("tenant_id"), g("name"),
                           g("territory_opt"), gi("commission_pct"),
                           g("contact_opt"), g("email_opt"),
                           gi("bandwidth_mbps"), gi("deal_price"),
                           g("status"))
        return "Reseller saved with bandwidth deal pricing."
    if name == "reseller_request_decide":
        DB.decide_reseller_request(user, gi("request_id"),
                                   g("approve") == "1")
        return ("Reselling request approved — reseller tenant created."
                if g("approve") == "1" else "Reselling request rejected.")
    if name == "sender":
        DB.update_settings(user, {
            "smtp_from": g("smtp_from"), "smtp_host": g("smtp_host_opt"),
            "smtp_port": g("smtp_port"), "smtp_user": g("smtp_user_opt"),
            "smtp_pass": g("smtp_pass_opt")})
        return "Sender settings saved."
    if name == "audit_correct":
        DB.audit_correction(user, gi("audit_id"), g("kind"), g("note_opt"))
        return "Correction entry appended; hash chain still verifies."
    if name == "reseller_suspend":
        DB.suspend_reseller(user, gi("tenant_id"), g("suspend") == "1")
        return "Reseller status updated; logins toggled."
    if name == "email_run":
        r = DB.run_email_scheduler(user)
        return (f"Scheduler: sent {r['sent']}, skipped {r['skipped']}, "
                f"failed {r['failed']} (simulated unless SMTP configured).")
    if name == "email_resend":
        DB.resend_email(user, gi("alert_id"))
        return "Alert re-queued for next scheduler run."
    if name == "optout":
        DB.set_email_optout(user, gi("sub_id"), g("optout") == "1")
        return "Email reminder preference saved."
    if name == "staff":
        role = g("role")
        profile = {}
        phone = area = ""
        for key, val in f.items():
            if key.startswith(f"f_{role}_"):
                field = key[len(role) + 3:]
                profile[field] = val[0]
                if field == "phone":
                    phone = val[0]
                if field in ("area", "territory_opt"):
                    area = val[0]
        if role == "reseller" and user["role"] == "owner":
            code = "RSL-" + "".join(
                c for c in g("username").upper() if c.isalnum())[:10]
            DB.create_reseller(
                user, code, g("display"), profile.get("territory_opt", ""),
                int(float(profile.get("commission_pct") or 10)),
                g("username"), g("password"), contact=phone,
                bandwidth_mbps=int(float(profile.get("bandwidth_mbps") or 0)),
                deal_price=int(float(profile.get("deal_price") or 0)))
            return "Reseller account created with its own tenant."
        if user["role"] == "reseller":
            role = {"billing": "reseller_billing",
                    "activation": "reseller_activation"}.get(role, role)
            tenant = user["tenant_id"]
        else:
            tenant = DB.main_tenant_id()
        DB.create_user(user, g("username"), g("password"), g("display"),
                       role, tenant_id=tenant, phone=phone, area=area,
                       profile=profile)
        return "Account created (one role only, own registration form)."
    if name == "staff_edit":
        DB.update_staff(user, gi("user_id"), display=g("display"),
                        username=g("username"),
                        password=g("password_opt") or None,
                        phone=g("phone_opt"), area=g("area_opt"),
                        active=g("active") == "1")
        return "Account saved."
    if name == "profile":
        DB.update_staff(user, user["id"], display=g("display"),
                        username=g("username"),
                        password=g("password_opt") or None,
                        phone=g("phone_opt"), area=g("area_opt"))
        return "Your account is saved."
    if name == "settings":
        DB.update_settings(user, {
            "company_name": g("company_name"), "tax_pct": g("tax_pct"),
            "support_phone": g("support_phone_opt"),
            "support_email": g("support_email_opt"),
            "office_address": g("office_address_opt"),
            "grace_days": g("grace_days_opt"),
            "session_minutes": g("session_minutes_opt") or "45",
            "smtp_host": g("smtp_host_opt"), "smtp_port": g("smtp_port"),
            "smtp_user": g("smtp_user_opt"), "smtp_pass": g("smtp_pass_opt"),
            "smtp_from": g("smtp_from"), "radius_mode": g("radius_mode"),
            "radius_host": g("radius_host_opt"),
            "radius_secret": g("radius_secret_opt")})
        return "Settings saved (audit-logged; secrets never shown back)."
    if name == "backup":
        dest, digest = DB.create_backup(
            user, os.path.join(BASE, "data", "backups"))
        return f"Backup created: {os.path.basename(dest)} sha256 {digest[:16]}…"
    if name == "restore":
        path = os.path.join(BASE, "data", "backups",
                            os.path.basename(g("backup_name")))
        drift = DB.restore_backup(user, path, g("confirmation"), g("reason"))
        return (f"Restored. Safety backup taken first; reconciliation "
                f"kicked {len(drift)} session(s). Please sign in again.")
    raise ff.Invalid("Unknown action.")


HOME_CSS = """
:root{--blue:#2563eb;--blue2:#3b82f6;--orange:#ea580c;--ink:#1e293b;
--mut:#475569;--line:#e2e8f0;--bg:#f8fafc;--light:#eff6ff;--green:#16a34a}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;color:var(--ink);background:var(--bg);line-height:1.55;
font-family:'Plus Jakarta Sans',Inter,'Segoe UI',system-ui,Arial,sans-serif}
a{text-decoration:none}:focus-visible{outline:3px solid #93c5fd;outline-offset:2px}
.wrap{max-width:1280px;margin:0 auto;padding:0 24px}
.topbar{position:sticky;top:0;z-index:50;background:rgba(255,255,255,.9);
backdrop-filter:blur(14px);border-bottom:1px solid var(--line)}
.topbar .wrap{display:flex;align-items:center;gap:26px;min-height:84px}
.brand{display:flex;gap:14px;align-items:center;color:var(--ink);margin-right:auto}
.brand .mark{width:48px;height:48px;border-radius:14px;color:#fff;flex:none;
background:linear-gradient(135deg,var(--blue),var(--blue2));display:flex;
align-items:center;justify-content:center;box-shadow:0 10px 24px rgba(37,99,235,.35)}
.brand b{font-size:24px;display:block;line-height:1.05;letter-spacing:-.3px}
.brand>span>span{font-size:10px;letter-spacing:3px;color:var(--orange);font-weight:800}
.topbar nav{display:flex;gap:6px;align-items:center}
.topbar nav a{color:var(--mut);font-weight:600;font-size:15px;padding:11px 13px;
border-radius:10px;transition:.2s}
.topbar nav a:hover{color:var(--blue);background:var(--light)}
.signin{background:var(--orange);color:#fff!important;font-weight:700!important;
padding:13px 26px!important;border-radius:14px!important;min-height:48px;
display:inline-flex;align-items:center;box-shadow:0 10px 24px rgba(234,88,12,.35)}
.signin:hover{filter:brightness(1.08)}
.hero{position:relative;overflow:hidden;
background:radial-gradient(560px 560px at 96% -18%,rgba(59,130,246,.22),transparent 62%),
radial-gradient(420px 420px at -8% 96%,rgba(234,88,12,.16),transparent 62%),
linear-gradient(180deg,#eaf1fe 0%,var(--bg) 100%)}
.hero .wrap{position:relative;z-index:2;padding:76px 24px 84px;display:grid;
grid-template-columns:1.05fr .95fr;gap:56px;align-items:center}
.fiber{display:none}
.pill{display:inline-flex;gap:9px;align-items:center;background:var(--light);
color:var(--blue);font-weight:700;font-size:13.5px;padding:9px 18px;border-radius:99px}
.pill i{width:8px;height:8px;border-radius:50%;background:var(--blue);display:block}
.hero h1{font-size:clamp(40px,5vw,64px);line-height:1.12;margin:26px 0 18px;
letter-spacing:-1px;font-weight:800;color:var(--ink)}
.hero h1 em{font-style:normal;color:var(--ink)}
.hero p.lead{font-size:19px;color:var(--mut);max-width:560px;margin:0 0 32px;line-height:1.6}
.cta{display:flex;gap:14px;flex-wrap:wrap}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:52px;
padding:14px 30px;border-radius:14px;font-weight:700;font-size:16px;transition:.2s;
cursor:pointer;border:0}
.btn-main{background:var(--orange);color:#fff;box-shadow:0 12px 28px rgba(234,88,12,.35)}
.btn-main:hover{transform:translateY(-2px);filter:brightness(1.07)}
.cta .btn-main{background:var(--blue);box-shadow:0 12px 28px rgba(37,99,235,.35)}
.btn-glass{background:#fff;color:var(--ink);border:1.5px solid var(--line)}
.btn-glass:hover{border-color:#bfdbfe;color:var(--blue)}
.hero-card{background:rgba(255,255,255,.86);border:1px solid #fff;border-radius:28px;
padding:36px;backdrop-filter:blur(14px);box-shadow:0 24px 56px rgba(15,23,42,.12)}
.hero-card h3{margin:0 0 10px;font-size:12.5px;letter-spacing:1.6px;
text-transform:uppercase;color:var(--orange);font-weight:800}
.hero-card .big{font-size:32px;font-weight:800;line-height:1.25;margin:0 0 22px;color:var(--ink)}
.speed-row{display:flex;gap:14px;align-items:center;padding:16px 18px;margin-top:12px;
background:var(--bg);border-radius:16px}
.speed-row:before{content:"";width:12px;height:12px;border-radius:50%;
background:var(--green);flex:none}
.speed-row b{font-size:16px;font-weight:700;color:var(--ink);display:block}
.speed-row b small{font-size:13px;color:var(--mut);font-weight:600}
.speed-row span{color:var(--mut);font-size:13.5px}
.meter{display:none}
.price-tag{font-size:12.5px;color:var(--mut);margin-top:14px}
.strip{padding:0 0 8px}
.strip .wrap{display:grid;grid-template-columns:repeat(4,1fr);gap:18px;
background:#fff;border-radius:20px;padding:30px 40px;margin-top:-8px;
box-shadow:0 16px 40px rgba(15,23,42,.08);width:calc(100% - 48px)}
.strip div{padding-left:8px}.strip div+div{border-left:1px solid var(--line);padding-left:32px}
.strip b{color:var(--blue);font-size:28px;display:block;font-weight:800}
.strip span{font-size:14px;color:var(--mut);font-weight:600}
section{padding:72px 0}
.kicker{color:var(--orange);font-weight:800;letter-spacing:2px;font-size:13px;
text-transform:uppercase}
h2.title{font-size:clamp(30px,3.6vw,42px);margin:10px 0 12px;color:var(--ink);
letter-spacing:-.6px;font-weight:800}
.sub2{color:var(--mut);max-width:640px;margin:0 0 40px;font-size:16.5px}
.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:26px;align-items:stretch}
.pkg{background:#fff;border:1px solid var(--line);border-radius:24px;padding:34px;
position:relative;transition:.22s;display:flex;flex-direction:column;
box-shadow:0 16px 40px rgba(15,23,42,.07)}
.pkg:hover{transform:translateY(-5px);box-shadow:0 26px 50px rgba(15,23,42,.13)}
.pkg.pop{background:linear-gradient(160deg,var(--blue),#1d4ed8);border-color:var(--blue);
color:#fff;box-shadow:0 26px 54px rgba(37,99,235,.35)}
.pop-tag{position:absolute;top:-17px;left:50%;transform:translateX(-50%);
background:var(--orange);color:#fff;font-size:12px;font-weight:800;letter-spacing:.8px;
padding:8px 20px;border-radius:99px;white-space:nowrap}
.pkg .cat{font-size:17px;font-weight:700;color:var(--mut)}
.pkg.pop .cat{color:#dbeafe}
.pkg .spd{font-size:68px;font-weight:800;color:var(--ink);line-height:1.08;margin:10px 0 2px}
.pkg.pop .spd{color:#fff}
.pkg .spd small{font-size:20px;color:var(--mut);font-weight:700}
.pkg.pop .spd small{color:#dbeafe}
.pkg .up{color:var(--mut);font-size:14px}
.pkg.pop .up{color:#dbeafe}
.pkg .price{font-size:20px;font-weight:800;margin:16px 0 2px;color:var(--blue)}
.pkg.pop .price{color:#fff}
.pkg .price small{font-size:14px;font-weight:600}
.pkg ul{list-style:none;padding:0;margin:18px 0 26px;color:var(--mut);
font-size:15px;flex:1}
.pkg.pop ul{color:#e0ebff}
.pkg li{padding:7px 0 7px 28px;position:relative}
.pkg li:before{content:"✓";position:absolute;left:2px;top:6px;color:var(--green);font-weight:800}
.pkg .btn{justify-content:center;background:var(--light);color:var(--blue);width:100%}
.pkg.pop .btn{background:var(--orange);color:#fff}
.feats{display:grid;grid-template-columns:repeat(3,1fr);gap:26px}
.feat{background:#fff;border:1px solid var(--line);border-radius:20px;padding:30px;
transition:.22s;box-shadow:0 12px 32px rgba(15,23,42,.06)}
.feat:hover{transform:translateY(-4px);box-shadow:0 22px 44px rgba(15,23,42,.11)}
.feat .ic{width:52px;height:52px;border-radius:16px;display:flex;align-items:center;
justify-content:center;margin-bottom:18px;background:var(--light)!important;color:var(--blue)!important}
.feat h3{margin:0 0 8px;font-size:19px;color:var(--ink)}
.feat p{margin:0;color:var(--mut);font-size:14.5px}
.alt{background:transparent}
.steps{display:grid;grid-template-columns:repeat(3,1fr);gap:26px;counter-reset:st;margin-top:14px}
.step{position:relative;padding-top:84px}
.step:before{counter-increment:st;content:counter(st);position:absolute;top:0;left:0;
width:64px;height:64px;border-radius:50%;color:#fff;font-weight:800;font-size:26px;
display:flex;align-items:center;justify-content:center;background:var(--orange);
box-shadow:0 14px 30px rgba(234,88,12,.35)}
.step h3{margin:0 0 8px;color:var(--ink);font-size:20px}
.step p{margin:0;color:var(--mut);font-size:15px;max-width:340px}
.split{display:grid;grid-template-columns:1fr 1fr;gap:26px;align-items:stretch}
.reseller{border-radius:28px;padding:44px;color:#fff;position:relative;overflow:hidden;
background:linear-gradient(150deg,var(--blue),#1e40af)}
.reseller h2{margin:8px 0 14px;font-size:34px;font-weight:800;line-height:1.2}
.reseller p{color:#dbeafe;margin:0 0 26px;font-size:16.5px}
.contact{background:#fff;border:1px solid var(--line);border-radius:28px;padding:38px;
box-shadow:0 20px 48px rgba(15,23,42,.09)}
.contact h2{margin:0 0 8px;font-size:28px;color:var(--ink);font-weight:800}
.contact p{color:var(--mut);margin:0 0 22px;font-size:15px}
.contact label{display:block;font-size:14px;font-weight:700;color:var(--ink);margin-bottom:14px}
.contact input,.contact select,.contact textarea{width:100%;margin-top:7px;padding:13px 15px;min-height:52px;
border:1.5px solid var(--line);border-radius:12px;font:inherit;font-size:15px;background:#fff}
.contact input:focus,.contact select:focus{outline:2px solid #93c5fd;border-color:var(--blue)}
.contact .btn{width:100%}
.ok-msg{background:#dcfce7;color:#166534;border-radius:12px;padding:14px 16px;
font-weight:700;margin-bottom:16px}
.err-msg{background:#fee2e2;color:#991b1b;border-radius:12px;padding:14px 16px;
font-weight:700;margin-bottom:16px}
.hp{position:absolute;left:-9999px;opacity:0;height:0}
footer{background:#0f172a;color:#94a3b8;padding:48px 0 32px;margin-top:20px}
footer .wrap{display:flex;gap:30px;flex-wrap:wrap;justify-content:space-between;align-items:flex-start}
footer .brand{color:#fff}
footer a{color:#cbd5e1}footer a:hover{color:#fff}
.foot-links{display:flex;gap:24px;flex-wrap:wrap;font-size:15px;font-weight:600;padding-top:12px}
.copy{border-top:1px solid rgba(255,255,255,.12);margin-top:30px;padding-top:18px;
font-size:13.5px;width:100%}
@media(max-width:960px){.hero .wrap{grid-template-columns:1fr;padding:52px 24px 64px}
.cards,.feats,.steps{grid-template-columns:1fr 1fr}.split{grid-template-columns:1fr}
.strip .wrap{grid-template-columns:1fr 1fr}.topbar nav a:not(.signin){display:none}}
@media(max-width:600px){.cards,.feats,.steps{grid-template-columns:1fr}
section{padding:52px 0}.hero p.lead{font-size:16.5px}.cta .btn{width:100%}
.strip .wrap{grid-template-columns:1fr 1fr;padding:24px}.strip div+div{border:0;padding-left:8px}
.pkg .spd{font-size:52px}}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}
.btn,.pkg,.feat{transition:none}}
"""


def _home_packages():
    """Representative public packages: cheapest published per speed for
    Home (max 3 cards incl. a popular middle), plus special categories."""
    rows = DB.public_packages()
    home, special = {}, []
    for r in rows:
        if r["category"] == "Home":
            cur = home.get(r["down_mbps"])
            if cur is None or r["price"] < cur["price"]:
                home[r["down_mbps"]] = r
        elif r["category"] in ("Marketplace", "Online Working"):
            special.append(r)
    speeds = sorted(home)
    picks = []
    if speeds:
        chosen = {speeds[0], speeds[-1]}
        mid = min(speeds, key=lambda s: abs(s - 20))
        chosen.add(mid)
        picks = [home[s] for s in sorted(chosen)]
    return picks, special[:2], rows


def homepage(sent="", error=""):
    picks, special, all_rows = _home_packages()
    price_tag = ""
    price_note = ""
    cards = []
    for i, r in enumerate(picks):
        pop = len(picks) > 1 and i == len(picks) // 2
        feats = [f"{r['down_mbps']} Mbps download / {r['up_mbps']} Mbps upload",
                 "Fiber connection to your home",
                 "Expiry reminders before your package ends",
                 "Local support team"]
        if r["static_ip"]:
            feats.append("Static IP available")
        cards.append(f"""
<article class="pkg{' pop' if pop else ''}">
{'<span class="pop-tag">MOST POPULAR</span>' if pop else ''}
<div class="cat">{esc(r['category'])} Fiber</div>
<div class="spd">{r['down_mbps']}<small> Mbps</small></div>
<div class="up">up to {r['up_mbps']} Mbps upload</div>
<div class="price">PKR {int(r['price']):,}<small> /month{price_note}</small></div>
<ul>{''.join(f'<li>{esc(f)}</li>' for f in feats)}</ul>
<a class="btn" href="#contact">Get this package</a></article>""")
    if not cards:
        cards = ['<article class="pkg"><div class="cat">Packages</div>'
                 '<div class="spd">3–100<small> Mbps</small></div>'
                 '<p class="up">Package list is being updated — send an '
                 'enquiry and we will share current plans and prices.</p>'
                 '<a class="btn" href="#contact">Ask for prices</a></article>']
    special_html = ""
    if special:
        items = "".join(
            f'<div class="speed-row"><div><b>{esc(r["category"])} — {r["down_mbps"]} Mbps</b>'
            f'<span>PKR {int(r["price"]):,}/month{price_note}</span></div></div>' for r in special)
        special_html = f"""
<div class="hero-card"><h3>Marketplace / Online-Working</h3><p class="big">Built for people who earn online.</p>{items}
<div class="meter"><i style="width:72%"></i></div>{price_tag}</div>"""
    else:
        special_html = f"""
<div class="hero-card"><h3>Marketplace / Online-Working</h3><p class="big">Built for people who earn online.</p>
<div class="speed-row"><b>3–100<small> Mbps</small></b>
<span>Home, work &amp; business plans</span></div>{price_tag}</div>"""
    opts = "".join(
        f'<option value="{r["id"]}">{esc(r["name"])} — {r["down_mbps"]} Mbps'
        f'</option>' for r in all_rows)
    msg = ""
    if sent:
        msg = ('<div class="ok-msg">Thank you — your enquiry is saved. '
               'Our team will contact you for a survey.</div>')
    if error:
        msg = f'<div class="err-msg">{esc(error)}</div>'
    fiber_svg = """<svg class="fiber" viewBox="0 0 1440 620" preserveAspectRatio="none"
aria-hidden="true"><g fill="none" stroke="#38bdf8" stroke-width="1.6">
<path d="M-40 520 C 320 420, 520 560, 820 430 S 1280 300, 1500 360"/>
<path d="M-40 140 C 360 220, 640 90, 960 190 S 1320 260, 1500 180" stroke="#fb923c"/>
<path d="M-40 330 C 420 300, 760 400, 1100 300 S 1360 220, 1500 250"/></g>
<g fill="#7dd3fc"><circle cx="820" cy="430" r="5"/><circle cx="960" cy="190" r="5"/>
<circle cx="1100" cy="300" r="4"/><circle cx="420" cy="478" r="4"/></g></svg>"""
    feat_data = [
        ("bolt", "#ffedd5", "#ea580c", "Fast fiber, honest speeds",
         "Packages from 3 to 100 Mbps for homes, online work and business — "
         "pick the speed your house actually needs."),
        ("signal", "#dbeafe", "#2563eb", "Made for online work & selling",
         "Dedicated Marketplace Seller and Online Working plans with "
         "priority upload queues for shops and freelancers."),
        ("mail", "#d1fae5", "#059669", "No surprise disconnections",
         "Expiry reminders reach you before your package ends, and renewal "
         "is confirmed the moment your payment is verified."),
        ("card", "#fef3c7", "#d97706", "Easy payments",
         "Pay cash or online with your transaction ID — every payment gets "
         "a numbered receipt you can check anytime."),
        ("shield", "#e0e7ff", "#4f46e5", "Your account stays yours",
         "Customer portal shows your package, invoices and receipts. "
         "Your personal details are never shown to other customers."),
        ("store", "#fce7f3", "#db2777", "Local resellers, local support",
         "Area resellers who know your street handle installation and "
         "first-line support — no far-away call centre runaround."),
    ]
    feats = "".join(f"""
<div class="feat"><div class="ic" style="background:{bg};color:{fg}">{icon(ic,26)}</div>
<h3>{esc(t)}</h3><p>{esc(d)}</p></div>""" for ic, bg, fg, t, d in feat_data)
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="Flash Fiber ISP — fiber internet packages
3 to 100 Mbps for home, online work and business.">
<title>Flash Fiber ISP — Fast Fiber Internet</title>
<style>{HOME_CSS}</style></head><body>
<header class="topbar"><div class="wrap">
<a class="brand" href="/"><span class="mark">{icon('bolt',24)}</span>
<span><b>Flash Fiber</b><span>FIBER INTERNET</span></span></a>
<nav aria-label="Main"><a href="#packages">Packages</a>
<a href="#why">Why Flash Fiber</a><a href="#how">How it works</a>
<a href="#reseller">Resellers</a><a href="#contact">Contact</a>
<a class="signin" href="/login">Sign in</a></nav></div></header>

<div class="hero">{fiber_svg}<div class="wrap">
<div><span class="pill"><i></i> Fiber internet for home &amp; work</span>
<h1>Internet that keeps up with <em>your life.</em></h1>
<p class="lead">Fast, honest fiber for homes, online work and selling — clear
packages, numbered receipts, and support from people nearby.</p>
<div class="cta"><a class="btn btn-main" href="#packages">See packages {icon('bolt',18)}</a>
<a class="btn btn-glass" href="#contact">Get connected</a></div></div>
{special_html}</div></div>

<div class="strip"><div class="wrap">
<div><b>3–100 Mbps</b><span>package range</span></div>
<div><b>Home + Work</b><span>dedicated plan types</span></div>
<div><b>Numbered receipts</b><span>every payment, verified</span></div>
<div><b>Local support</b><span>area resellers near you</span></div>
</div></div>

<section id="packages"><div class="wrap">
<div class="kicker">Packages</div><h2 class="title">Simple plans, honest prices.</h2>
<p class="sub2">Simple monthly plans{price_note}. Not sure which fits?
Send an enquiry — we survey your area first and recommend honestly.</p>
<div class="cards">{''.join(cards)}</div>{price_tag}</div></section>

<section id="why" class="alt"><div class="wrap">
<div class="kicker">Why Flash Fiber</div>
<h2 class="title">Everything handled, nothing hidden.</h2>
<p class="sub2">No confusing bundles. Clear speeds, clear receipts,
reminders before expiry, and people nearby when you need help.</p>
<div class="feats">{feats}</div></div></section>

<section id="how"><div class="wrap">
<div class="kicker">How it works</div><h2 class="title">Connected in three steps</h2>
<p class="sub2">From enquiry to online — tracked at every stage, so nothing
falls through the cracks.</p>
<div class="steps">
<div class="step"><h3>Send an enquiry</h3><p>Tell us your name, phone and area.
We check fiber availability near your home.</p></div>
<div class="step"><h3>Survey &amp; installation</h3><p>Our team visits, confirms the
best package for your house, and installs your router.</p></div>
<div class="step"><h3>Pay &amp; go online</h3><p>First payment verified, connection
activated, receipt in your hand — and reminders before every renewal.</p></div>
</div></div></section>

<section id="reseller" class="alt"><div class="wrap"><div class="split">
<div class="reseller"><div class="kicker" style="color:var(--amber)">Partner with us</div>
<h2>Become a Flash Fiber reseller</h2>
<p>Run internet service in your own area with your own customers, wallet and
commission — backed by our billing, activation and support system. You see
only your customers; we handle the platform.</p>
<a class="btn btn-main" href="#reseller-request">Become a Reseller</a></div>

<div class="contact" id="contact"><h2>Tell us where you are.</h2>
<p>Leave your details and our team will contact you for a survey.
No spam — one call about your connection.</p>{msg}
<form method="post" action="/lead">
<label>Your name<input name="name" required maxlength="80"
autocomplete="name" placeholder="e.g. Muhammad Ali"></label>
<label>Phone / WhatsApp<input name="phone" required maxlength="20"
autocomplete="tel" inputmode="tel" placeholder="03xx-xxxxxxx"></label>
<label>Area / mohalla<input name="area" required maxlength="80"
placeholder="e.g. Layyah City, near ..."></label>
<label>Interested package<select name="package_id">
<option value="">Not sure — recommend for me</option>{opts}</select></label>
<input class="hp" name="website" tabindex="-1" autocomplete="off"
aria-hidden="true">
<button class="btn btn-main" type="submit">Request a survey {icon('bolt',18)}</button>
</form></div>
</div></div></section>

<section id="reseller-request"><div class="wrap"><div class="split">
<div><div class="kicker">Reselling request</div>
<h2 class="title">Tell us about your area.</h2>
<p class="sub2">Send a reselling request with your details and estimated
customers. Our Owner reviews every request and contacts you with the
bandwidth deal and commission for your area. No account is created until
your request is approved.</p></div>
<div class="contact"><h2>Reselling request</h2>
<p>Your details go to the Owner's approval queue in the Resellers section.</p>
{msg}
<form method="post" action="/reseller-request">
<label>Your name<input name="name" required maxlength="80"
autocomplete="name"></label>
<label>Business / shop name (optional)<input name="business" maxlength="80"></label>
<label>Contact number<input name="contact" required maxlength="20"
autocomplete="tel" inputmode="tel" placeholder="03xx-xxxxxxx"></label>
<label>Email (optional)<input name="email" type="email" maxlength="80"
autocomplete="email"></label>
<label>Total estimated customers<input name="estimated_customers" required
type="number" min="0" max="100000" placeholder="e.g. 120"></label>
<label>Area<input name="area" required maxlength="80"
placeholder="Area / mohalla you will serve"></label>
<label>Description (optional)<textarea name="description" rows="3"
maxlength="500" placeholder="Shop location, current work, anything useful"></textarea></label>
<input class="hp" name="website" tabindex="-1" autocomplete="off"
aria-hidden="true">
<button class="btn btn-main" type="submit">Send Reselling Request</button>
</form></div>
</div></div></section>

<footer><div class="wrap">
<a class="brand" href="/"><span class="mark">{icon('bolt',24)}</span>
<span><b>Flash Fiber</b><span>FIBER INTERNET</span></span></a>
<nav class="foot-links" aria-label="Footer"><a href="#packages">Packages</a>
<a href="#why">Why us</a><a href="#how">How it works</a>
<a href="#reseller">Resellers</a><a href="/login">Customer / staff sign in</a></nav>
<div class="copy">© Flash Fiber ISP. Speeds are package maximums; actual speed
depends on your plan, router and home wiring.</div>
</div></footer></body></html>"""



def print_invoice_page(user, invoice_id):
    inv, sub, pays = DB.invoice_print_data(user, invoice_id)
    pay_rows = "".join(
        f"<tr><td>{esc(p['receipt_serial'])}</td><td>{money(p['amount'])}</td>"
        f"<td>{esc(p['provider'])}</td><td>{esc(p['tid_raw'] or '—')}</td>"
        f"<td>{esc(p['paid_at'][:16])}</td><td>{esc(p['status'])}</td></tr>"
        for p in pays) or '<tr><td colspan="6">No payments yet.</td></tr>'
    name = esc(sub["name"]) if sub else esc(inv["sub_name"])
    area = esc(sub["area"]) if sub else ""
    phone = esc(sub["phone"]) if sub else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<title>Invoice {esc(inv['serial'])} — Flash Fiber ISP</title>
<style>body{{font-family:Arial,sans-serif;color:#12233d;margin:40px}}
.head{{display:flex;justify-content:space-between;border-bottom:3px solid
#2563eb;padding-bottom:14px}}h1{{margin:0;color:#0b1f3a}}
table{{width:100%;border-collapse:collapse;margin:18px 0}}
th,td{{border:1px solid #d5e0ef;padding:9px;text-align:left;font-size:14px}}
.tot{{text-align:right;font-size:16px;line-height:1.8}}
@media print{{button{{display:none}}}}</style></head><body>
<div class="head"><div><h1>Flash Fiber ISP</h1>
<div>{esc(DB.get_setting('company_name'))}</div></div>
<div style="text-align:right"><b>Invoice {esc(inv['serial'])}</b><br>
Month: {esc(inv['period'])}<br>Date: {esc(inv['created_at'][:10])}<br>
Due: {esc(inv['due_date'])}</div></div>
<p><b>{name}</b> — {esc(inv['internet_id'])}<br>{area}<br>{phone}</p>
<table><tr><th>Package</th><th>Amount</th><th>Discount</th><th>Tax</th>
<th>Total</th></tr>
<tr><td>{esc(inv['package_snapshot'])}</td><td>{money(inv['amount'])}</td>
<td>{money(inv['discount'])}</td><td>{money(inv['tax'])}</td>
<td>{money(inv['total'])}</td></tr></table>
<h3>Payments</h3>
<table><tr><th>Receipt</th><th>Amount</th><th>Provider</th><th>TID/vTID</th>
<th>Paid at</th><th>Status</th></tr>{pay_rows}</table>
<div class="tot">Paid: <b>{money(inv['paid'])}</b><br>
Balance: <b>{money(inv['balance'])}</b><br>Status: <b>{esc(inv['status'])}</b>
</div>
<button onclick="window.print()">Print invoice</button>
</body></html>"""


# ------------------------------------------------------------------- server
def login_page(error=""):
    extra = ""
    err = f'<div class="flash err">{esc(error)}</div>' if error else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sign in — Flash Fiber ISP</title><style>{CSS}</style></head><body>
<div class="login-wrap"><div class="login">
<div class="logo"><div class="logo-mark">{icon('bolt',24)}</div>
<div><b>Flash Fiber</b><span>ISP</span></div></div>
<h1 style="font-size:24px">Sign in</h1>
<p class="sub">Your sidebar shows only the sections your role permits.</p>
{err}<form method="post" action="/login">
<label>Username<input name="username" required autofocus></label>
<label style="display:block;margin-top:12px">Password
<input type="password" name="password" required></label>
<button class="btn" style="width:100%;justify-content:center;margin-top:18px"
type="submit">Sign in</button></form>
<p style="text-align:center;margin:16px 0 0"><a href="/">← Back to homepage</a></p>
{extra}</div></div></body></html>"""


def setup_page(error=""):
    err = f'<div class="flash err">{esc(error)}</div>' if error else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<title>First-run setup — Flash Fiber ISP</title><style>{CSS}</style></head>
<body><div class="login-wrap"><div class="login">
<h1 style="font-size:24px">Create your Owner account</h1>
<p class="sub">This account controls everything — use a strong
password.</p>{err}
<form method="post" action="/setup">
<label>Your name<input name="display" required></label>
<label style="display:block;margin-top:12px">Username
<input name="username" required></label>
<label style="display:block;margin-top:12px">Password (min 8)
<input type="password" name="password" required></label>
<button class="btn orange" style="width:100%;justify-content:center;
margin-top:18px" type="submit">Create Owner &amp; start</button>
</form></div></div></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_html(self, body, code=200, headers=None):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        # Authenticated and sign-in pages must never be served from the
        # browser cache: after logout, Back revalidates and lands on
        # sign-in instead of a logged-in screen.
        self.send_header("Cache-Control", "no-store, no-cache, "
                                          "must-revalidate, private")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def redirect(self, to, headers=None):
        self.send_response(303)
        self.send_header("Location", to)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()

    def session(self):
        cookie = self.headers.get("Cookie", "")
        for part in cookie.split(";"):
            if part.strip().startswith("ff_session="):
                token = part.strip().split("=", 1)[1]
                sess = SESSIONS.get(token)
                idle = float(DB.get_setting("session_minutes", "45") or 45) * 60
                if sess and time.time() - sess.get("last_seen", 0) <= idle:
                    user = DB.get_user(sess["user_id"])
                    if user:
                        sess["last_seen"] = time.time()
                        return token, sess, user
                SESSIONS.pop(token, None)
        return None, None, None

    def read_form(self):
        length = int(self.headers.get("Content-Length", 0))
        return parse_qs(self.rfile.read(length).decode())

    def do_GET(self):
        with LOCK:
            self.handle_get()

    def do_POST(self):
        with LOCK:
            self.handle_post()

    def handle_get(self):
        parsed = urlparse(self.path)
        path, q = parsed.path.strip("/"), parse_qs(parsed.query)
        has_users = bool(DB.one("SELECT id FROM users LIMIT 1"))
        if not has_users:
            return self.send_html(setup_page())
        token, sess, user = self.session()
        if path == "logout":
            if token:
                SESSIONS.pop(token, None)
            return self.redirect("/login", {
                "Set-Cookie": "ff_session=; Path=/; Max-Age=0; HttpOnly; "
                              "SameSite=Lax"})
        if not user:
            if path in ("", "home"):
                return self.send_html(homepage(
                    sent=q.get("sent", [""])[0]))
            if path == "login":
                return self.send_html(login_page())
            return self.send_html(login_page("Sign in required."), 401)
        if path in ("", "login", "home"):
            home = "portal" if user["role"] == "customer" else "dashboard"
            return self.redirect("/" + home)
        if path.startswith("export/"):
            return self.export(user, path)
        if path == "api/billing-search":
            if not DB.can_section(user, "billing"):
                return self.send_html('{"error":"not permitted"}', 403)
            return self.send_html(json.dumps(
                DB.billing_search(user, q.get("q", [""])[0])), 200)
        if path.startswith("print/invoice/"):
            try:
                return self.send_html(print_invoice_page(
                    user, int(path.rsplit("/", 1)[1])))
            except (ff.Denied, ValueError):
                return self.send_html("<h1>403 — Not permitted</h1>", 403)
        if path.startswith("api/"):
            section = path[4:]
            try:
                DB.require_section(user, section)
            except ff.Denied:
                return self.send_html('{"error":"not permitted"}', 403)
            return self.send_html(json.dumps(
                {"section": section, "role": user["role"],
                 "dashboard": DB.dashboard(user)
                 if section == "dashboard" else None},
                default=str), 200)
        if path not in PAGES:
            return self.send_html("<h1>404 — Not found</h1>", 404)
        try:
            DB.require_section(user, path)
        except ff.Denied:
            # Direct-URL denial: confirms nothing about hidden sections.
            return self.send_html(
                "<!DOCTYPE html><html><head><style>" + CSS + "</style></head>"
                "<body><div class='login-wrap'><div class='login'>"
                "<h1 style='font-size:22px'>Not permitted</h1><p class='sub'>"
                "This section is not part of your role. The attempt has been "
                "audit-logged.</p><p><a class='btn' href='/dashboard'>"
                "Back to my workspace</a></p></div></div></body></html>", 403)
        try:
            title, sub, body = PAGES[path](user, sess["csrf"], q)
        except ff.Denied:
            return self.send_html("<h1>403 — Not permitted</h1>", 403)
        except Exception as exc:
            title, sub, body = "Error", "", \
                f'<div class="flash err">{esc(exc)}</div>'
        return self.send_html(layout(user, path, title, sub, body,
                                     flash_html(sess)))

    def export(self, user, path):
        try:
            if path == "export/invoices.csv":
                rows = DB.list_invoices(user)
                buf = io.StringIO()
                w = csv.writer(buf)
                w.writerow(["serial", "internet_id", "customer", "period",
                            "total", "paid", "balance", "status"])
                for r in rows:
                    w.writerow([r["serial"], r["internet_id"], r["sub_name"],
                                r["period"], r["total"], r["paid"],
                                r["balance"], r["status"]])
            elif path == "export/payments.csv":
                rows = DB.list_payments(user)
                buf = io.StringIO()
                w = csv.writer(buf)
                w.writerow(["receipt", "internet_id", "invoice", "amount",
                            "provider", "tid", "paid_at", "status"])
                for r in rows:
                    w.writerow([r["receipt_serial"], r["internet_id"],
                                r["inv_serial"], r["amount"], r["provider"],
                                r["tid_raw"], r["paid_at"], r["status"]])
            else:
                return self.send_html("<h1>404</h1>", 404)
        except ff.Denied:
            return self.send_html("<h1>403 — Not permitted</h1>", 403)
        data = buf.getvalue().encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/csv")
        self.send_header("Content-Disposition",
                         f'attachment; filename="{path.split("/")[1]}"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_post(self):
        path = urlparse(self.path).path.strip("/")
        form_data = self.read_form()
        g = lambda k: form_data.get(k, [""])[0]
        has_users = bool(DB.one("SELECT id FROM users LIMIT 1"))
        if path == "setup" and not has_users:
            try:
                cur = DB.conn.execute(
                    "INSERT INTO tenants(code,name,kind,territory,"
                    "commission_pct,created_at) VALUES('MAIN',?,'main','',0,?)",
                    (ff.APP_NAME, ff.iso(ff.now())))
                DB.conn.commit()
                DB.create_user(None, g("username"), g("password"),
                               g("display"), "owner",
                               tenant_id=cur.lastrowid)
            except Exception as exc:
                return self.send_html(setup_page(str(exc)))
            return self.redirect("/login")
        if path == "reseller-request":
            ip = self.client_address[0]
            now_ts = time.time()
            hits = [t for t in LEAD_HITS.get(ip, []) if now_ts - t < 3600]
            if g("website"):
                return self.redirect("/?sent=1#reseller-request")
            if len(hits) >= 5:
                return self.send_html(homepage(error=
                    "Too many requests from this connection. "
                    "Please try again later."), 429)
            hits.append(now_ts)
            LEAD_HITS[ip] = hits
            try:
                DB.create_reseller_request(
                    g("name"), g("contact"), g("estimated_customers"),
                    g("area"), business=g("business"), email=g("email"),
                    description=g("description"))
            except (ff.Invalid, ValueError) as exc:
                return self.send_html(homepage(error=str(exc)), 400)
            return self.redirect("/?sent=1#reseller-request")
        if path == "lead":
            ip = self.client_address[0]
            now_ts = time.time()
            hits = [t for t in LEAD_HITS.get(ip, []) if now_ts - t < 3600]
            if g("website"):  # honeypot: silently accept, save nothing
                return self.redirect("/?sent=1#contact")
            if len(hits) >= 5:
                return self.send_html(homepage(error=
                    "Too many enquiries from this connection. "
                    "Please try again later."), 429)
            hits.append(now_ts)
            LEAD_HITS[ip] = hits
            try:
                pid = g("package_id")
                DB.create_public_lead(g("name"), g("phone"), g("area"),
                                      int(pid) if pid.isdigit() else None)
            except (ff.Invalid, ValueError) as exc:
                return self.send_html(homepage(error=str(exc)), 400)
            return self.redirect("/?sent=1#contact")
        if path == "login":
            user = DB.authenticate(g("username"), g("password"))
            if not user:
                return self.send_html(login_page(
                    "Wrong username or password."), 401)
            token = secrets.token_urlsafe(32)
            SESSIONS[token] = {"user_id": user["id"],
                               "csrf": secrets.token_urlsafe(24),
                               "last_seen": time.time(),
                               "flash": ("ok", f"Welcome, {user['display']} "
                                               f"({ff.ROLE_LABELS[user['role']]})")}
            home = "portal" if user["role"] == "customer" else "dashboard"
            return self.redirect("/" + home, {
                "Set-Cookie": f"ff_session={token}; Path=/; HttpOnly; "
                              f"SameSite=Lax; Max-Age={SESSION_IDLE}"})
        token, sess, user = self.session()
        if not user:
            # Logged-out mutations are denied, never queued.
            return self.send_html(login_page("Sign in required."), 401)
        if not secrets.compare_digest(g("csrf"), sess["csrf"]):
            return self.send_html("<h1>403 — Bad CSRF token</h1>", 403)
        if path.startswith("action/"):
            name = path.split("/", 1)[1]
            back = self.headers.get("Referer", "/dashboard")
            back_path = urlparse(back).path or "/dashboard"
            try:
                msg = do_action(user, name, form_data)
                sess["flash"] = ("ok", msg)
                if name == "restore":
                    SESSIONS.clear()
                    return self.redirect("/login")
            except (ff.Denied, ff.Invalid, ValueError) as exc:
                sess["flash"] = ("err", str(exc))
            return self.redirect(back_path)
        return self.send_html("<h1>404</h1>", 404)


def background_jobs():
    """Email scheduler every minute; RADIUS drift reconciliation every
    15 minutes (simulated adapter). Idempotent by design."""
    ticks = 0
    while True:
        time.sleep(60)
        ticks += 1
        try:
            with LOCK:
                DB.run_email_scheduler()
                if ticks % 15 == 0:
                    DB.radius_reconcile()
        except Exception:
            pass


def main():
    threading.Thread(target=background_jobs, daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Flash Fiber ISP running at http://127.0.0.1:{PORT} "
          f"(db={DB_PATH})")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
