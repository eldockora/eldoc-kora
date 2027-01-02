#!/usr/bin/env python3
"""يبني index.html لموقع Mahmoud Sayed Kora من data/snapshot.json.

التحديث: عدّل الملفات في data/ (أو خلي scripts/refresh.py يجيبها من الـAPI)
وبعدين شغّل:  python3 build.py
"""
import datetime as dt
import email.utils
import hashlib
import json
import html
import pathlib
import sys
from xml.sax.saxutils import escape as xml_escape

ROOT = pathlib.Path(__file__).resolve().parent
DATA = ROOT / "data" / "snapshot.json"
OUT = ROOT / "index.html"
FEED = ROOT / "feed.xml"
MANIFEST = ROOT / "manifest.json"
PREDICT = ROOT / "predict.html"
PRIVACY = ROOT / "privacy.html"
SHORT_NAME = "MS Kora"
AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
             "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
MATCH_DIR = ROOT / "data" / "matches"
MATCH_OUT = ROOT / "match"
SITE_URL = "https://eldockora.github.io/eldoc-kora/"


def esc(value):
    return html.escape(str(value if value is not None else ""), quote=True)


def bdi(value):
    """عزل اتجاه النص: الأرقام والأسماء اللاتينية جوه صفحة عربية بتلزق من غير العزل ده."""
    return f"<bdi>{esc(value)}</bdi>"


def asset_version():
    """بصمة قصيرة لملفات الواجهة — بتتغيّر مع أي تعديل فتكسر كاش المتصفح والـservice worker."""
    h = hashlib.sha1()
    for f in (ROOT / "assets/style.css", ROOT / "assets/app.js", ROOT / "assets/config.js", ROOT / "assets/predict.js"):
        if f.exists():
            h.update(f.read_bytes())
    return h.hexdigest()[:8]


def match_row(m, link_ids=frozenset()):
    status = m.get("status", "ns")
    sh, sa = m.get("sh"), m.get("sa")
    badge = m.get("badge", "")
    has_score = status in ("live", "ft") and sh is not None and sa is not None
    home_sc = f'<span class="sc">{bdi(sh)}</span>' if has_score else ""
    away_sc = f'<span class="sc">{bdi(sa)}</span>' if has_score else ""
    if status == "live":
        badge_html = f'<div class="badge live"><i></i>{esc(badge or "مباشر")}</div>'
    elif status == "ft":
        badge_html = f'<div class="badge ft">{esc(badge or "انتهت")}</div>'
    else:
        badge_html = f'<div class="badge ns">{bdi(m.get("time", ""))}</div>'
    inner = (
        f'<div class="team home"><span class="nm">{esc(m.get("home"))}</span>{home_sc}</div>'
        f'<div class="mid">{badge_html}</div>'
        f'<div class="team away">{away_sc}<span class="nm">{esc(m.get("away"))}</span></div>'
    )
    mid = m.get("id")
    if mid and str(mid) in link_ids:
        return (
            f'<li class="match {esc(status)} has-page" data-home="{esc(m.get("home"))}" data-away="{esc(m.get("away"))}" data-status="{esc(status)}">'
            f'<a class="match-link" href="match/{esc(mid)}.html" aria-label="{esc(m.get("home"))} × {esc(m.get("away"))}">{inner}</a></li>'
        )
    return (
        f'<li class="match {esc(status)}" data-home="{esc(m.get("home"))}" data-away="{esc(m.get("away"))}" data-status="{esc(status)}">'
        f"{inner}</li>"
    )


def groups_html(groups, link_ids=frozenset()):
    out = []
    for g in groups:
        matches = g.get("matches", [])
        if not matches:
            continue
        rows = "".join(match_row(m, link_ids) for m in matches)
        out.append(
            '<div class="group">'
            f'<div class="group-h"><span class="comp">{esc(g.get("competition"))}</span>'
            f'<span class="count">{len(matches)}</span></div>'
            f'<ul class="matches">{rows}</ul>'
            "</div>"
        )
    return "".join(out)


def standings_html(s):
    zones = s.get("zones") or []

    def zone_cls(pos):
        for z in zones:
            if z.get("from", 0) <= pos <= z.get("to", 0):
                return f' z-{z.get("cls")}'
        return ""

    rows = []
    for r in s.get("rows", []):
        gd = r.get("gd")
        gd_txt = f"+{gd}" if isinstance(gd, int) and gd > 0 else str(gd)
        rows.append(
            f'<tr class="{zone_cls(r.get("pos", 0)).strip()}">'
            f'<td class="pos">{esc(r.get("pos"))}</td>'
            f'<td class="club">{esc(r.get("team"))}</td>'
            f'<td>{esc(r.get("p"))}</td>'
            f'<td class="c-w">{esc(r.get("w"))}</td>'
            f'<td class="c-d">{esc(r.get("d"))}</td>'
            f'<td class="c-l">{esc(r.get("l"))}</td>'
            f'<td class="c-gf">{esc(r.get("gf"))}</td>'
            f'<td class="c-ga">{esc(r.get("ga"))}</td>'
            f'<td class="gd">{esc(gd_txt)}</td>'
            f'<td class="pts">{esc(r.get("pts"))}</td>'
            "</tr>"
        )
    legend = ""
    if zones:
        chips = "".join(
            f'<span class="key"><i class="k-{esc(z.get("cls"))}"></i>{esc(z.get("label"))}</span>'
            for z in zones
        )
        legend = f'<div class="legend">{chips}</div>'
    return (
        f'<article class="card table-card" id="st-{esc(s.get("id"))}">'
        f'<div class="card-h"><h3>{esc(s.get("title"))}</h3><span>{esc(s.get("meta"))}</span></div>'
        '<div class="table-wrap"><table class="tbl">'
        "<thead><tr><th>#</th><th class=\"club\">الفريق</th><th>لعب</th><th class=\"c-w\">ف</th>"
        "<th class=\"c-d\">ت</th><th class=\"c-l\">خ</th><th class=\"c-gf\">له</th>"
        "<th class=\"c-ga\">عليه</th><th>+/-</th><th>نقاط</th></tr></thead>"
        f'<tbody>{"".join(rows)}</tbody></table></div>'
        f"{legend}</article>"
    )


def news_html(news):
    items = []
    for n in news.get("items", []):
        time = f'<span class="tm">{esc(n.get("time"))}</span>' if n.get("time") else ""
        items.append(
            '<li class="news-item">'
            f'<a href="{esc(n.get("url"))}" target="_blank" rel="noopener">{esc(n.get("title"))}</a>'
            f'<div class="news-meta"><span class="src">{esc(n.get("source"))}</span>{time}</div>'
            "</li>"
        )
    return f'<ul class="news">{"".join(items)}</ul>'


def _rfc822(value, fallback, clamp_future=True):
    """تاريخ RFC 822 (اللي RSS بيطلبه) من ISO، ولو فاضي نستخدم وقت آخر تحديث."""
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=2)))
    for raw in (value, fallback):
        if not raw:
            continue
        try:
            d = dt.datetime.fromisoformat(str(raw))
        except ValueError:
            continue
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone(dt.timedelta(hours=2)))
        if clamp_future and d > now:  # بعض المصادر بتبعت تاريخ في المستقبل
            d = now
        return email.utils.format_datetime(d)
    return email.utils.format_datetime(dt.datetime.now(dt.timezone.utc))


def build_manifest(snap):
    """manifest.json — بيتولد من snapshot.json عشان اسم الموقع يفضل مصدر واحد للحقيقة."""
    meta = snap.get("meta", {})
    doc = {
        "name": meta.get("site") or "Mahmoud Sayed Kora",
        "short_name": SHORT_NAME,
        "description": meta.get("tagline") or "",
        "lang": "ar",
        "dir": "rtl",
        "start_url": "./",
        "scope": "./",
        "id": "./",
        "display": "standalone",
        "display_override": ["standalone", "minimal-ui"],
        "orientation": "portrait",
        "background_color": "#070b12",
        "theme_color": "#070b12",
        "categories": ["sports", "news"],
        "icons": [
            {"src": "assets/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "assets/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "assets/icons/icon-512-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
        "screenshots": [
            {"src": "assets/screenshots/mobile.png", "sizes": "390x844", "type": "image/png", "form_factor": "narrow"},
        ],
        "shortcuts": [
            {"name": "مباريات النهاردة", "short_name": "النهاردة", "url": "./#today"},
            {"name": "الترتيب", "short_name": "الترتيب", "url": "./#standings"},
            {"name": "الأخبار", "short_name": "الأخبار", "url": "./#news"},
        ],
    }
    MANIFEST.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return len(doc["icons"])


def build_feed(snap):
    """feed.xml — نفس أخبار الصفحة، RSS 2.0 صالح، بيتولد مع كل build."""
    meta = snap.get("meta", {})
    news = snap.get("news", {})
    stamp = meta.get("updated_at", "")
    ordered = sorted(news.get("items", []), key=lambda n: n.get("date") or stamp, reverse=True)
    items = []
    for n in ordered:
        link = (n.get("url") or "").strip()
        if not link:
            continue
        title = (n.get("title") or "").strip()
        summary = (n.get("summary") or "").strip() or title
        items.append(
            "    <item>\n"
            f"      <title>{xml_escape(title)}</title>\n"
            f"      <link>{xml_escape(link)}</link>\n"
            f'      <guid isPermaLink="true">{xml_escape(link)}</guid>\n'
            f"      <pubDate>{_rfc822(n.get('date'), stamp)}</pubDate>\n"
            f"      <category>{xml_escape(n.get('source') or '')}</category>\n"
            f"      <description>{xml_escape(summary)}</description>\n"
            "    </item>"
        )
    doc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        f"    <title>{xml_escape(meta.get('site') or 'Mahmoud Sayed Kora')}</title>\n"
        f"    <link>{SITE_URL}</link>\n"
        f'    <atom:link href="{SITE_URL}feed.xml" rel="self" type="application/rss+xml"/>\n'
        f"    <description>{xml_escape(meta.get('tagline') or '')}</description>\n"
        "    <language>ar</language>\n"
        f"    <lastBuildDate>{_rfc822(stamp, '')}</lastBuildDate>\n"
        f"    <generator>build.py</generator>\n"
        + ("\n".join(items) + "\n" if items else "")
        + "  </channel>\n"
        "</rss>\n"
    )
    FEED.write_text(doc, encoding="utf-8")
    return len(items)


def load_details():
    """كل تفاصيل الماتشات المتخزنة في data/matches/."""
    out = {}
    if not MATCH_DIR.exists():
        return out
    for f in sorted(MATCH_DIR.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if d.get("id"):
            out[str(d["id"])] = d
    return out


def _num(v):
    if v is None:
        return None
    try:
        return float(str(v).replace("%", "").strip())
    except ValueError:
        return None


def _fmt(v):
    return "-" if v is None or str(v).strip() == "" else str(v)


STAT_ORDER = [
    "Goals", "Corner Kicks", "Offsides", "Yellow Cards", "Red Cards", "Shots on Goal",
    "Ball Possession", "Total Shots", "Shots off Goal", "Shots insidebox", "Shots outsidebox",
    "Blocked Shots", "Total passes", "Passes accurate", "Passes %", "Fouls",
    "Goalkeeper Saves", "Free Kicks", "Goal Kicks", "Throw-ins",
]


def _stats_rows(detail):
    """بيرتّب الإحصائيات بالترتيب المطلوب، وبيضيف «الأهداف» من النتيجة نفسها."""
    rows = list(detail.get("stats") or [])
    goals = detail.get("goals") or {}
    ordered = []
    if goals.get("home") is not None or goals.get("away") is not None:
        ordered.append({"key": "Goals", "label": "الأهداف",
                        "home": goals.get("home"), "away": goals.get("away")})
    rank = {k: i for i, k in enumerate(STAT_ORDER)}
    rows.sort(key=lambda r: rank.get(r.get("key") or "", 99))
    ordered.extend(rows)
    return ordered


def _stats_card(detail, home, away):
    rows = _stats_rows(detail)
    home_logo = (detail.get("home") or {}).get("logo_local") or ""
    away_logo = (detail.get("away") or {}).get("logo_local") or ""
    head = (
        '<div class="st-head">'
        + (f'<img class="st-logo" src="../{esc(home_logo)}" alt="{esc(home)}" loading="lazy">'
           if home_logo else '<span class="st-logo ph"></span>')
        + '<span class="st-title">إحصائيات المباراة</span>'
        + (f'<img class="st-logo" src="../{esc(away_logo)}" alt="{esc(away)}" loading="lazy">'
           if away_logo else '<span class="st-logo ph"></span>')
        + "</div>"
    )
    body = "".join(
        "<tr>"
        f'<td class="sv">{bdi(_fmt(r.get("home")))}</td>'
        f'<td class="sl">{esc(r.get("label"))}</td>'
        f'<td class="sv">{bdi(_fmt(r.get("away")))}</td>'
        "</tr>"
        for r in rows
    )
    return f'<div class="card stats-card">{head}<table class="stats-tbl"><tbody>{body}</tbody></table></div>'


def _events_html(detail):
    evs = detail.get("events") or []
    if not evs:
        return '<p class="muted-note">مفيش أحداث مسجّلة للماتش ده لحد الآن.</p>'
    rows = []
    for e in evs:
        side = "home" if e.get("side") == "home" else "away"
        minute = e.get("minute")
        mm = "-" if minute is None else f"{minute}′"
        if e.get("extra"):
            mm = f"{minute}+{e['extra']}′"
        if e.get("kind") == "goal":
            detail_txt = e.get("detail") or ""
            tag = ""
            if "Own Goal" in detail_txt:
                tag = '<span class="tag">في مرماه</span>'
            elif "Penalty" in detail_txt:
                tag = '<span class="tag">ضربة جزاء</span>'
            assist = (
                f'<span class="assist"><span class="k">صناعة</span>{bdi(e.get("assist"))}</span>'
                if e.get("assist") else ""
            )
            rows.append(
                f'<li class="ev goal {side}"><span class="min">{bdi(mm)}</span>'
                f'<span class="ico goal-dot"></span>'
                f'<div class="ev-t"><b class="pname">{bdi(e.get("player"))}</b>{tag}{assist}</div></li>'
            )
        else:
            is_red = "Red" in (e.get("detail") or "")
            rows.append(
                f'<li class="ev card {side}"><span class="min">{bdi(mm)}</span>'
                f'<span class="ico card-sq {"red" if is_red else "yellow"}"></span>'
                f'<div class="ev-t"><b class="pname">{bdi(e.get("player"))}</b></div></li>'
            )
    return f'<ul class="events">{"".join(rows)}</ul>'


def _lineup_html(side, team_name):
    head = f'<div class="lu-h"><b>{bdi(team_name)}</b>'
    if not side:
        return (f'<div class="lu-col">{head}</div>'
                '<p class="muted-note">التشكيل مش متاح.</p></div>')
    head += f'<span class="form">{bdi(side.get("formation") or "")}</span></div>'
    starters = "".join(
        f'<li><span class="num">{bdi(p.get("num") or "")}</span>'
        f'<span class="pname">{bdi(p.get("name"))}</span>'
        f'<span class="pos">{esc(p.get("pos"))}</span></li>'
        for p in side.get("start") or []
    )
    subs = "".join(
        f'<li><span class="num">{bdi(p.get("num") or "")}</span>'
        f'<span class="pname">{bdi(p.get("name"))}</span></li>'
        for p in side.get("subs") or []
    )
    coach = side.get("coach") or ""
    return (
        f'<div class="lu-col">{head}'
        + (f'<div class="lu-coach"><span class="k">المدرب</span>{bdi(coach)}</div>' if coach else "")
        + f'<ul class="lu-list">{starters}</ul>'
        + (f'<div class="lu-sub-h">البدلاء</div><ul class="lu-list subs">{subs}</ul>' if subs else "")
        + "</div>"
    )


def build_match_pages(snap, av=""):
    """صفحة لكل ماتش ظاهر على الموقع. بترجع ids اللي ليها صفحات."""
    details = load_details()
    meta = snap.get("meta", {})
    MATCH_OUT.mkdir(exist_ok=True)

    rows = {}
    for day_key in ("today", "tomorrow"):
        for g in (snap.get(day_key) or {}).get("groups", []):
            for m in g.get("matches", []):
                if m.get("id"):
                    rows[str(m["id"])] = (m, g.get("competition") or "")
    for day in snap.get("results") or []:
        for g in day.get("groups", []):
            for m in g.get("matches", []):
                if m.get("id"):
                    rows.setdefault(str(m["id"]), (m, g.get("competition") or ""))

    written = set()
    for mid, (row, comp) in rows.items():
        detail = details.get(mid)
        written.add(mid)
        (MATCH_OUT / f"{mid}.html").write_text(match_page(mid, row, comp, detail, meta, av), encoding="utf-8")
    return written


def match_page(mid, row, comp, detail, meta, av=""):
    site = meta.get("site") or "Mahmoud Sayed Kora"
    home = (detail or {}).get("home", {}).get("name") or row.get("home")
    away = (detail or {}).get("away", {}).get("name") or row.get("away")
    league = (detail or {}).get("league") or comp or ""
    status = (detail or {}).get("status") or row.get("status")
    gh = (detail or {}).get("goals", {}).get("home")
    ga = (detail or {}).get("goals", {}).get("away")
    if gh is None and row.get("sh") is not None:
        gh, ga = row.get("sh"), row.get("sa")
    time_txt = (detail or {}).get("time") or row.get("time") or ""
    kick_label = bdi(time_txt)
    iso = (detail or {}).get("date") or ""
    if iso[:10]:
        try:
            _d = dt.date.fromisoformat(iso[:10])
            kick_label = f"{_d.day} {AR_MONTHS[_d.month - 1]} · {bdi(time_txt)}"
        except ValueError:
            pass

    if status == "ft":
        state = "انتهت"
    elif status == "live":
        el = (detail or {}).get("elapsed")
        state = f"مباشر {el}′" if el else "مباشر"
    else:
        state = time_txt

    if gh is not None and ga is not None:
        score_html = f'<b>{bdi(gh)}</b><i>-</i><b>{bdi(ga)}</b>'
    else:
        score_html = '<span class="vs">×</span>'
    score_txt = f"{gh} - {ga}" if gh is not None and ga is not None else "×"

    meta_bits = [b for b in [
        bdi((detail or {}).get("venue")),
        bdi((detail or {}).get("city")),
        (f'<span class="mbit"><span class="k">الحكم</span>{bdi((detail or {}).get("referee"))}</span>'
         if (detail or {}).get("referee") else ""),
    ] if b]

    if detail and (detail.get("stats") or detail.get("goals")):
        stats_html = _stats_card(detail, home, away)
    else:
        stats_html = ('<div class="card"><p class="muted-note">'
                      + ("إحصائيات الماتش مش متاحة من المصدر لسه." if detail
                         else "الإحصائيات والتشكيلات بتظهر بعد بداية الماتش.")
                      + "</p></div>")

    if detail and (detail.get("lineups", {}).get("home") or detail.get("lineups", {}).get("away")):
        lu = detail["lineups"]
        lineup_html = _lineup_html(lu.get("home"), home) + _lineup_html(lu.get("away"), away)
    else:
        lineup_html = '<p class="muted-note">التشكيلات بتظهر قبل الماتش بنحو ساعة.</p>'

    return f"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(home)} × {esc(away)} — {esc(site)}</title>
<meta name="description" content="إحصائيات وتشكيلات مباراة {esc(home)} و{esc(away)} في {esc(league)}.">
<meta name="theme-color" content="#070b12">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%230b1220'/%3E%3Ctext x='32' y='43' font-size='30' text-anchor='middle' fill='%2300e07a' font-family='Arial' font-weight='bold'%3EMS%3C/text%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../assets/style.css?v={av}">
</head>
<body class="match-page">
<header class="top">
  <div class="wrap top-in">
    <a class="brand" href="../index.html" dir="ltr" aria-label="الرئيسية"><span class="brand-dot"></span>
      <span class="brand-txt"><b>MAHMOUD SAYED</b><i>KORA</i></span></a>
    <div class="top-links"><a class="back-link" href="../index.html">كل الماتشات ›</a>
      <a class="back-link" href="../predict.html">التوقعات ›</a></div>
  </div>
</header>

<main class="wrap">
  <div class="match-hero">
    <div class="mh-league">{bdi(league)}</div>
    <div class="mh-score">
      <div class="mh-team"><span class="nm">{bdi(home)}</span></div>
      <div class="mh-num">{score_html}</div>
      <div class="mh-team"><span class="nm">{bdi(away)}</span></div>
    </div>
    <div class="mh-state {esc(status)}">{bdi(state)}</div>
    {f'<div class="mh-meta">{" · ".join(meta_bits)}</div>' if meta_bits else ""}
  </div>

  <section class="sec">
    <div class="sec-h"><h2>الأهداف والأحداث</h2><span>{kick_label}</span></div>
    <div class="card">{_events_html(detail or {})}</div>
  </section>

  <section class="sec">
    <div class="sec-h"><h2>إحصائيات الماتش</h2><span>{bdi(home)} × {bdi(away)}</span></div>
    {stats_html}
  </section>

  <section class="sec">
    <div class="sec-h"><h2>التشكيلات</h2><span>الأساسيين والبدلاء</span></div>
    <div class="card lineups">{lineup_html}</div>
  </section>

  <p class="muted-note center">الأرقام من API-Football · آخر تحديث {esc(meta.get("updated_label"))} · التوقيت: القاهرة</p>
</main>

<footer class="foot"><div class="wrap">
  <div class="foot-brand" dir="ltr"><b>MAHMOUD SAYED</b><i>KORA</i></div>
  <p class="foot-time"><a href="../index.html">الرئيسية</a> · <a href="../feed.xml">RSS</a> · <a href="../privacy.html">الخصوصية</a></p>
</div></footer>
</body>
</html>
"""


def build_predict_page(snap, av=""):
    """صفحة التوقعات — static بالكامل؛ الحساب والتوقعات بتمشي على Supabase من المتصفح."""
    meta = snap.get("meta", {})
    site = meta.get("site") or "Mahmoud Sayed Kora"
    sources = " · ".join(
        f'<a href="{esc(s.get("url"))}" target="_blank" rel="noopener">{esc(s.get("name"))}</a>'
        for s in meta.get("sources", [])
    )
    return f"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>التوقعات — {esc(site)}</title>
<meta name="description" content="توقع نتيجة أي ماتش قبل بدايته، واجمع نقطك وشوف ترتيبك بين اللاعبين.">
<meta name="theme-color" content="#070b12">
<meta name="apple-mobile-web-app-title" content="MS Kora">
<link rel="manifest" href="manifest.json">
<link rel="apple-touch-icon" href="assets/icons/apple-touch-icon.png">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%230b1220'/%3E%3Ctext x='32' y='43' font-size='30' text-anchor='middle' fill='%2300e07a' font-family='Arial' font-weight='bold'%3EMS%3C/text%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="assets/style.css?v={av}">
</head>
<body class="predict-page">
<header class="top">
  <div class="wrap top-in">
    <a class="brand" href="index.html" dir="ltr" aria-label="الرئيسية"><span class="brand-dot"></span>
      <span class="brand-txt"><b>MAHMOUD SAYED</b><i>KORA</i></span></a>
    <a class="back-link" href="index.html">كل الماتشات ›</a>
  </div>
</header>

<main class="wrap">
  <section class="hero">
    <h1>توقعات الماتشات</h1>
    <p class="muted-note">اختار نتيجة أي ماتش قبل ما يبدأ. النتيجة الصح (فوز/تعادل) = <b>3</b> نقط، والنتيجة بالظبط = <b>7</b> نقط.
    التوقع بيقفل لحظة انطلاق الماتش ومش بيتعدل بعدها.</p>
  </section>

  <section class="sec" id="auth">
    <div class="sec-h"><h2>حسابك</h2><span>إيميل وباسورد</span></div>
    <div class="card auth-card">
      <div class="tabs" role="tablist">
        <button class="tab active" data-tab="login" type="button">دخول</button>
        <button class="tab" data-tab="signup" type="button">حساب جديد</button>
      </div>
      <form id="login-form" class="auth-form">
        <label>الإيميل<input type="email" name="email" autocomplete="email" required dir="ltr"></label>
        <label>الباسورد<input type="password" name="password" autocomplete="current-password" required dir="ltr"></label>
        <button class="btn primary" type="submit">دخول</button>
      </form>
      <form id="signup-form" class="auth-form hide">
        <label>الاسم في الترتيب<input type="text" name="display_name" maxlength="40" required placeholder="مثال: محمود"></label>
        <label>الإيميل<input type="email" name="email" autocomplete="email" required dir="ltr"></label>
        <label>الباسورد (6 حروف على الأقل)<input type="password" name="password" autocomplete="new-password" minlength="6" required dir="ltr"></label>
        <button class="btn primary" type="submit">اعمل حساب</button>
      </form>
      <p class="auth-msg" id="auth-msg" role="status" aria-live="polite"></p>
    </div>
  </section>

  <div id="app" class="hide">
    <section class="sec">
      <div class="sec-h"><h2>أهلاً <span class="who" id="who"></span></h2><button class="btn ghost" id="logout" type="button">خروج</button></div>
      <div class="card" id="my-stats"></div>
    </section>

    <section class="sec">
      <div class="sec-h"><h2>ماتشات جاية</h2><span id="upcoming-count"></span></div>
      <div id="upcoming"></div>
    </section>

    <section class="sec">
      <div class="sec-h"><h2>توقعاتي</h2><span id="mine-count"></span></div>
      <div id="mine"></div>
    </section>

    <section class="sec">
      <div class="sec-h"><h2>الترتيب</h2><span>أعلى 20</span></div>
      <div id="board"></div>
    </section>
  </div>
</main>

<footer class="foot">
  <div class="wrap">
    <div class="foot-brand" dir="ltr"><b>MAHMOUD SAYED</b><i>KORA</i></div>
    <p class="foot-src">المصادر: {sources}</p>
    <p class="foot-time"><a href="index.html">الرئيسية</a> · <a href="privacy.html">الخصوصية</a></p>
  </div>
</footer>

<script src="assets/config.js?v={av}"></script>
<script type="module" src="assets/predict.js?v={av}"></script>
</body>
</html>
"""


def build_privacy_page(snap, av=""):
    """صفحة الخصوصية — قصيرة وبالعربي، وبتتولد مع كل build عشان التاريخ يفضل محدث."""
    meta = snap.get("meta", {})
    site = meta.get("site") or "Mahmoud Sayed Kora"
    today = dt.datetime.now()
    stamp = f"{today.day} {AR_MONTHS[today.month - 1]} {today.year}"
    return f"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>الخصوصية — {esc(site)}</title>
<meta name="description" content="إيه اللي الموقع بيخزنه، ومين بيشوف إيه، وإزاي تمسح حسابك.">
<meta name="theme-color" content="#070b12">
<meta name="robots" content="index,follow">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%230b1220'/%3E%3Ctext x='32' y='43' font-size='30' text-anchor='middle' fill='%2300e07a' font-family='Arial' font-weight='bold'%3EMS%3C/text%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="assets/style.css?v={av}">
</head>
<body class="predict-page">
<header class="top">
  <div class="wrap top-in">
    <a class="brand" href="index.html" dir="ltr" aria-label="الرئيسية"><span class="brand-dot"></span>
      <span class="brand-txt"><b>MAHMOUD SAYED</b><i>KORA</i></span></a>
    <a class="back-link" href="index.html">الرئيسية ›</a>
  </div>
</header>

<main class="wrap">
  <section class="hero">
    <h1>الخصوصية</h1>
    <p class="muted-note">الموقع ده موقع كورة: ماتشات ونتايج وترتيب وتوقعات. مفيش إعلانات ولا تتبع ولا بيع بيانات.</p>
  </section>

  <section class="sec">
    <div class="sec-h"><h2>إيه اللي بيتخزن</h2></div>
    <div class="card">
      <ul class="privacy-list">
        <li>لو عملت حساب: <b>الإيميل</b> و<b>اسم العرض</b> اللي بتكتبه، و<b>توقعاتك ونقطك</b>.</li>
        <li>الباسورد بيتخزن <b>مشفّر</b> عند Supabase (المزوّد اللي شغال عليه الحساب) — إحنا مش بنقدر نقراه ولا نشوفه.</li>
        <li>مفيش كوكيز إعلانات ولا أدوات تتبع من طرف تالت جوه الموقع.</li>
      </ul>
    </div>
  </section>

  <section class="sec">
    <div class="sec-h"><h2>مين بيشوف إيه</h2></div>
    <div class="card">
      <ul class="privacy-list">
        <li><b>توقعاتك:</b> إنت بس. أي حساب تاني ما يقدرش يقراها — ده مقفول على مستوى قاعدة البيانات نفسها.</li>
        <li><b>الترتيب العام:</b> اسم العرض والنقط بس. من غير إيميل، ومن غير توقعات، ومن غير أي بيانات تانية.</li>
        <li>تصفح الموقع من غير حساب مش محتاج تسجيل، ومفيش حاجة بتتعرف بيك.</li>
      </ul>
    </div>
  </section>

  <section class="sec">
    <div class="sec-h"><h2>حذف الحساب</h2></div>
    <div class="card">
      <ul class="privacy-list">
        <li>لو عايز تمسح حسابك، اطلب ده من صاحب الموقع — الحساب بيتمسح بكل توقعاته ونقطه، ومش بيرجع تاني.</li>
      </ul>
    </div>
  </section>

  <p class="muted-note">آخر تحديث للصفحة: {bdi(stamp)}</p>
</main>

<footer class="foot">
  <div class="wrap">
    <div class="foot-brand" dir="ltr"><b>MAHMOUD SAYED</b><i>KORA</i></div>
    <p class="foot-time"><a href="index.html">الرئيسية</a> · <a href="predict.html">التوقعات</a></p>
  </div>
</footer>
</body>
</html>
"""


def build():
    av = asset_version()
    snap = json.loads(DATA.read_text(encoding="utf-8"))
    meta = snap.get("meta", {})
    today = snap.get("today", {})
    tomorrow = snap.get("tomorrow", {})

    n_today = sum(len(g.get("matches", [])) for g in today.get("groups", []))
    n_live = sum(
        1 for g in today.get("groups", []) for m in g.get("matches", []) if m.get("status") == "live"
    )
    n_ft = sum(
        1 for g in today.get("groups", []) for m in g.get("matches", []) if m.get("status") == "ft"
    )

    link_ids = build_match_pages(snap, av)

    results = []
    for day in snap.get("results", []):
        results.append(
            f'<div class="day"><div class="day-h">{esc(day.get("label"))}</div>'
            f'{groups_html(day.get("groups", []), link_ids)}</div>'
        )

    standings = "".join(standings_html(s) for s in snap.get("standings", []))

    sources = " · ".join(
        f'<a href="{esc(s.get("url"))}" target="_blank" rel="noopener">{esc(s.get("name"))}</a>'
        for s in meta.get("sources", [])
    )

    nav = [
        ("today", "مباريات النهاردة"),
        ("tomorrow", "مباريات بكرة"),
        ("results", "آخر النتايج"),
        ("standings", "الترتيب"),
        ("news", "الأخبار"),
    ]
    nav_html = "".join(
        f'<a class="chip{" active" if n == 0 else ""}" href="#{i}">{esc(t)}</a>'
        for n, (i, t) in enumerate(nav)
    ) + '<a class="chip" href="predict.html">التوقعات</a>' 

    doc = f"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(meta.get("site"))} — {esc(meta.get("tagline"))}</title>
<meta name="description" content="{esc(meta.get("site"))}: مباريات النهاردة وبكرة، آخر النتايج، ترتيب الدوري المصري والإنجليزي، وآخر أخبار الكورة.">
<meta name="theme-color" content="#070b12">
<meta name="application-name" content="MS Kora">
<meta name="apple-mobile-web-app-title" content="MS Kora">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<link rel="manifest" href="manifest.json">
<link rel="apple-touch-icon" href="assets/icons/apple-touch-icon.png">
<link rel="alternate" type="application/rss+xml" title="Mahmoud Sayed Kora — آخر الأخبار" href="feed.xml">
<meta property="og:title" content="{esc(meta.get("site"))}">
<meta property="og:description" content="{esc(meta.get("tagline"))}">
<meta property="og:type" content="website">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%230b1220'/%3E%3Ctext x='32' y='43' font-size='30' text-anchor='middle' fill='%2300e07a' font-family='Arial' font-weight='bold'%3EMS%3C/text%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="assets/style.css?v={av}">
</head>
<body>
<header class="top" id="top">
  <div class="wrap top-in">
    <div class="brand" dir="ltr"><span class="brand-dot"></span><span class="brand-txt"><b>MAHMOUD SAYED</b><i>KORA</i></span></div>
    <div class="stamp"><span class="pulse"></span>آخر تحديث <b>{bdi(meta.get("updated_label"))}</b></div>
  </div>
  <nav class="nav"><div class="wrap nav-in">{nav_html}</div></nav>
</header>

<main class="wrap">
  <section class="hero">
    <h1>{esc(meta.get("tagline"))}</h1>
    <div class="stats">
      <div class="stat"><b>{n_today}</b><span>مباراة النهاردة</span></div>
      <div class="stat is-live"><b>{n_live}</b><span>مباشر دلوقتي</span></div>
      <div class="stat"><b>{n_ft}</b><span>خلصت</span></div>
    </div>
  </section>

  <section class="sec" id="today">
    <div class="sec-h"><h2>مباريات النهاردة</h2><span>{esc(today.get("label"))}</span></div>
    {groups_html(today.get("groups", []), link_ids)}
  </section>

  <section class="sec" id="tomorrow">
    <div class="sec-h"><h2>مباريات بكرة</h2><span>{esc(tomorrow.get("label"))}</span></div>
    {groups_html(tomorrow.get("groups", []), link_ids) or (f'<div class="card"><p class="muted-note">{esc(tomorrow.get("note") or "مفيش مباريات متاحة.")}</p></div>')}
  </section>

  <section class="sec" id="results">
    <div class="sec-h"><h2>آخر النتايج</h2><span>آخر {len(snap.get("results", []))} أيام</span></div>
    {"".join(results)}
  </section>

  <section class="sec" id="standings">
    <div class="sec-h"><h2>الترتيب</h2><span>مصري وإنجليزي</span></div>
    {standings}
  </section>

  <section class="sec" id="news">
    <div class="sec-h"><h2>آخر الأخبار</h2><span>{esc(snap.get("news", {}).get("label", ""))}</span></div>
    <div class="card">{news_html(snap.get("news", {}))}</div>
  </section>
</main>

<footer class="foot">
  <div class="wrap">
    <div class="foot-brand" dir="ltr"><b>MAHMOUD SAYED</b><i>KORA</i></div>
    <p class="foot-note">{esc(meta.get("note"))}</p>
    <p class="foot-src">المصادر: {sources}</p>
    <p class="foot-time">آخر تحديث: {bdi(meta.get("updated_label"))} · التوقيت: القاهرة · <a href="privacy.html">الخصوصية</a></p>
  </div>
</footer>

<script src="assets/config.js?v={av}"></script>
<script src="assets/app.js?v={av}"></script>
</body>
</html>
"""
    OUT.write_text(doc, encoding="utf-8")
    PREDICT.write_text(build_predict_page(snap, av), encoding="utf-8")
    PRIVACY.write_text(build_privacy_page(snap, av), encoding="utf-8")
    n_feed = build_feed(snap)
    build_manifest(snap)
    print(f"built {OUT} ({len(doc)} bytes) · matches today={n_today} live={n_live} · feed items={n_feed} · match pages={len(link_ids)}")


if __name__ == "__main__":
    try:
        build()
    except FileNotFoundError:
        sys.exit("data/snapshot.json مش موجود")
