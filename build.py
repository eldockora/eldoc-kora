#!/usr/bin/env python3
"""يبني index.html لموقع Mahmoud Sayed Kora من data/snapshot.json.

التحديث: عدّل الملفات في data/ (أو خلي scripts/refresh.py يجيبها من الـAPI)
وبعدين شغّل:  python3 build.py
"""
import datetime as dt
import email.utils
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
SHORT_NAME = "MS Kora"
SITE_URL = "https://eldockora.github.io/eldoc-kora/"


def esc(value):
    return html.escape(str(value if value is not None else ""), quote=True)


def match_row(m):
    status = m.get("status", "ns")
    sh, sa = m.get("sh"), m.get("sa")
    badge = m.get("badge", "")
    has_score = status in ("live", "ft") and sh is not None and sa is not None
    home_sc = f'<span class="sc">{esc(sh)}</span>' if has_score else ""
    away_sc = f'<span class="sc">{esc(sa)}</span>' if has_score else ""
    if status == "live":
        badge_html = f'<div class="badge live"><i></i>{esc(badge or "مباشر")}</div>'
    elif status == "ft":
        badge_html = f'<div class="badge ft">{esc(badge or "انتهت")}</div>'
    else:
        badge_html = f'<div class="badge ns">{esc(m.get("time", ""))}</div>'
    return (
        f'<li class="match {esc(status)}" data-home="{esc(m.get("home"))}" data-away="{esc(m.get("away"))}" data-status="{esc(status)}">'
        f'<div class="team home"><span class="nm">{esc(m.get("home"))}</span>{home_sc}</div>'
        f'<div class="mid">{badge_html}</div>'
        f'<div class="team away">{away_sc}<span class="nm">{esc(m.get("away"))}</span></div>'
        f"</li>"
    )


def groups_html(groups):
    out = []
    for g in groups:
        matches = g.get("matches", [])
        if not matches:
            continue
        rows = "".join(match_row(m) for m in matches)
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


def build():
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

    results = []
    for day in snap.get("results", []):
        results.append(
            f'<div class="day"><div class="day-h">{esc(day.get("label"))}</div>'
            f'{groups_html(day.get("groups", []))}</div>'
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
    )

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
<link rel="stylesheet" href="assets/style.css">
</head>
<body>
<header class="top" id="top">
  <div class="wrap top-in">
    <div class="brand" dir="ltr"><span class="brand-dot"></span><span class="brand-txt"><b>MAHMOUD SAYED</b><i>KORA</i></span></div>
    <div class="stamp"><span class="pulse"></span>آخر تحديث <b>{esc(meta.get("updated_label"))}</b></div>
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
    {groups_html(today.get("groups", []))}
  </section>

  <section class="sec" id="tomorrow">
    <div class="sec-h"><h2>مباريات بكرة</h2><span>{esc(tomorrow.get("label"))}</span></div>
    {groups_html(tomorrow.get("groups", []))}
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
    <p class="foot-time">آخر تحديث: {esc(meta.get("updated_label"))} · التوقيت: القاهرة</p>
  </div>
</footer>

<script src="assets/config.js"></script>
<script src="assets/app.js"></script>
</body>
</html>
"""
    OUT.write_text(doc, encoding="utf-8")
    n_feed = build_feed(snap)
    build_manifest(snap)
    print(f"built {OUT} ({len(doc)} bytes) · matches today={n_today} live={n_live} · feed items={n_feed}")


if __name__ == "__main__":
    try:
        build()
    except FileNotFoundError:
        sys.exit("data/snapshot.json مش موجود")
