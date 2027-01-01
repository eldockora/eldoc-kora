#!/usr/bin/env python3
"""تحديث بيانات ELDOC KORA من مصدر خارجي.

الطريقة الآمنة (المفتاح مش بيوصل للمتصفح):
    export APIFOOTBALL_KEY="مفتاحك"
    python3 scripts/refresh.py --provider apifootball --news

من غير مفتاح (بيانات محدودة، بس شغالة):
    python3 scripts/refresh.py --provider thesportsdb

بعد التحديث بيشتغل build.py تلقائيًا ويعيد بناء index.html.
"""
import argparse
import datetime as dt
import json
import os
import pathlib
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
SNAP = ROOT / "data" / "snapshot.json"
TZ = dt.timezone(dt.timedelta(hours=2))  # القاهرة

AR_DAYS = ["الاتنين", "التلات", "الأربع", "الخميس", "الجمعة", "السبت", "الأحد"]
AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
             "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]

# (بلد البطولة, اسم البطولة عند المزوّد) → الاسم اللي بيظهر على الموقع
LEAGUES = {
    ("Egypt", "Premier League"): "الدوري المصري",
    ("Egypt", "Cup"): "كأس مصر",
    ("England", "Premier League"): "الدوري الإنجليزي",
    ("Spain", "La Liga"): "الدوري الإسباني",
    ("Italy", "Serie A"): "الدوري الإيطالي",
    ("France", "Ligue 1"): "الدوري الفرنسي",
    ("Saudi-Arabia", "Pro League"): "الدوري السعودي",
    ("Saudi-Arabia", "Saudi Pro League"): "الدوري السعودي",
    ("Portugal", "Primeira Liga"): "الدوري البرتغالي",
    ("United-Arab-Emirates", "UAE Pro League"): "الدوري الإماراتي",
    ("United-Arab-Emirates", "Pro League"): "الدوري الإماراتي",
}

def _norm_key(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


LEAGUES_NORM = {(_norm_key(c), _norm_key(l)): name for (c, l), name in LEAGUES.items()}
# أسماء بطولات مميزة تكفي لوحدها لو البلد مش واضح في الرد
LEAGUES_BY_NAME = {
    "egyptian premier league": "الدوري المصري",
    "egypt cup": "كأس مصر",
    "saudi pro league": "الدوري السعودي",
}

TEAMS = {
    "Pyramids": "بيراميدز", "Pyramids FC": "بيراميدز", "Al Ahly": "الأهلي",
    "Zamalek": "الزمالك", "Cleopatra FC": "سيراميكا كليوباترا",
    "Ceramica Cleopatra": "سيراميكا كليوباترا", "Modern Sport": "مودرن سبورت",
    "Ittihad Alexandria": "الاتحاد السكندري", "Zed FC": "زد", "ZED": "زد",
    "El Sharkia Enppi": "الشرقية إنبي", "Enppi": "الشرقية إنبي",
    "El Mokawloon": "المقاولون العرب", "Al-Mokawloon al-Arab": "المقاولون العرب",
    "El Masry": "المصري", "Bank El Ahly": "البنك الأهلي", "Smouha": "سموحة",
    "Ghazl El Mahalla": "غزل المحلة", "Wadi Degla": "وادي دجلة", "Qanah": "القناة",
    "Tala'ea El Gaish": "طلائع الجيش", "Abo Qir Fertilizers": "أبو قير للأسمدة",
    "Suez Petrojet": "م. السويس بتروجت", "Petrol Asyut": "بترول أسيوط",
    "El Gouna": "الجونة", "Arsenal": "أرسنال", "Manchester City": "مانشستر سيتي",
    "Brighton": "برايتون", "Liverpool": "ليفربول", "Leeds": "ليدز يونايتد",
    "Brentford": "برينتفورد", "Chelsea": "تشيلسي", "Aston Villa": "أستون فيلا",
    "Newcastle": "نيوكاسل", "Bournemouth": "بورنموث", "Hull City": "هال سيتي",
    "Tottenham": "توتنهام", "Nottingham Forest": "نوتنجهام فورست", "Everton": "إيفرتون",
    "Manchester United": "مانشستر يونايتد", "Sunderland": "سندرلاند",
    "Coventry": "كوفنتري سيتي", "Fulham": "فولام", "Crystal Palace": "كريستال بالاس",
    "Ipswich": "إبسويتش تاون",
}

SPORT_WORDS = ("كور", "مبار", "دوري", "لاعب", "منتخب", "هدف", "ملعب", "فريق",
               "مدرب", "انتقال", "بطول", "ديربي", "شوط", "تصفيات", "أولمبي",
               "ريال", "برشلون", "ليفربول", "الأهلي", "الزمالك", "ميسي", "رونالدو")


def get(url, headers=None, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": "ELDOC-KORA/1.0", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def day_label(offset):
    d = dt.datetime.now(TZ) + dt.timedelta(days=offset)
    return f"{AR_DAYS[d.weekday()]} {d.day} {AR_MONTHS[d.month - 1]}"


def now_label():
    d = dt.datetime.now(TZ)
    h = d.hour % 12 or 12
    return f"{AR_DAYS[d.weekday()]} {d.day} {AR_MONTHS[d.month - 1]} {d.year} · {h}:{d.minute:02d} {'ص' if d.hour < 12 else 'م'}"


def ar(team):
    return TEAMS.get(team, team)


def group_matches(rows):
    """rows: [(competition, match_dict)] → groups جاهزة للعرض"""
    order, buckets = [], {}
    for comp, m in rows:
        if comp not in buckets:
            buckets[comp] = []
            order.append(comp)
        buckets[comp].append(m)
    return [{"competition": c, "matches": buckets[c]} for c in order]


# ---------------- API-Football ----------------
def fetch_apifootball(key, season):
    base = "https://v3.football.api-sports.io"
    hdr = {"x-apisports-key": key}
    today = dt.datetime.now(TZ).date()

    def fixtures(date):
        data = json.loads(get(f"{base}/fixtures?date={date}&timezone=Africa/Cairo", hdr))
        return data.get("response", [])

    def to_match(it):
        st = ((it.get("fixture") or {}).get("status") or {}).get("short", "NS")
        if st in ("FT", "AET", "PEN"):
            status, badge = "ft", "انتهت"
        elif st in ("1H", "2H", "HT", "ET", "P", "BT", "LIVE"):
            status, badge = "live", f'{(it.get("fixture") or {}).get("status", {}).get("elapsed", "")}′'
        else:
            status, badge = "ns", ""
        g = it.get("goals") or {}
        return {
            "home": ar(((it.get("teams") or {}).get("home") or {}).get("name", "")),
            "away": ar(((it.get("teams") or {}).get("away") or {}).get("name", "")),
            "time": (((it.get("fixture") or {}).get("date") or "")[11:16]),
            "status": status,
            "sh": g.get("home"),
            "sa": g.get("away"),
            "badge": badge,
        }

    def collect(items):
        out = []
        for it in items:
            league = it.get("league") or {}
            lg = (league.get("name") or "").strip()
            country = (league.get("country") or "").strip()
            comp = LEAGUES_NORM.get((_norm_key(country), _norm_key(lg))) or LEAGUES_BY_NAME.get(_norm_key(lg))
            if not comp:
                continue
            out.append((comp, to_match(it)))
        return out

    today_rows = collect(fixtures(today.isoformat()))
    tomorrow_rows = collect(fixtures((today + dt.timedelta(days=1)).isoformat()))

    def standings(league_id):
        data = json.loads(get(f"{base}/standings?league={league_id}&season={season}", hdr))
        try:
            table = data["response"][0]["league"]["standings"][0]
        except (KeyError, IndexError):
            return []
        rows = []
        for r in table:
            rows.append({
                "pos": r.get("rank"), "team": ar(r.get("team", {}).get("name", "")),
                "p": (r.get("all") or {}).get("played"),
                "w": (r.get("all") or {}).get("win"),
                "d": (r.get("all") or {}).get("draw"),
                "l": (r.get("all") or {}).get("lose"),
                "gf": (r.get("all") or {}).get("goals", {}).get("for"),
                "ga": (r.get("all") or {}).get("goals", {}).get("against"),
                "gd": r.get("goalsDiff"), "pts": r.get("points"),
            })
        return rows

    return today_rows, tomorrow_rows, standings(233), standings(39)


# ---------------- TheSportsDB (مجاني، بيانات محدودة) ----------------
def fetch_thesportsdb(league_id=4829):
    def call(path):
        return json.loads(get(f"https://www.thesportsdb.com/api/v1/json/123/{path}"))

    def to_match(e):
        ft = e.get("strStatus") == "FT" or e.get("intHomeScore") not in (None, "")
        return {
            "home": ar(e.get("strHomeTeam", "")), "away": ar(e.get("strAwayTeam", "")),
            "time": (e.get("strTime") or "")[:5], "status": "ft" if ft else "ns",
            "sh": e.get("intHomeScore"), "sa": e.get("intAwayScore"),
            "badge": "انتهت" if ft else "",
        }

    past = call(f"eventspastleague.php?id={league_id}").get("events") or []
    nxt = call(f"eventsnextleague.php?id={league_id}").get("events") or []
    table = call(f"lookuptable.php?l={league_id}&s=2026-2027").get("table") or []
    rows = [{
        "pos": int(t.get("intRank") or 0), "team": ar(t.get("strTeam", "")),
        "p": int(t.get("intPlayed") or 0), "w": int(t.get("intWin") or 0),
        "d": int(t.get("intDraw") or 0), "l": int(t.get("intLoss") or 0),
        "gf": None, "ga": None, "gd": int(t.get("intGoalDifference") or 0),
        "pts": int(t.get("intPoints") or 0),
    } for t in table]
    return [("الدوري المصري", to_match(e)) for e in past], [("الدوري المصري", to_match(e)) for e in nxt], rows


# ---------------- أخبار من RSS ----------------
def fetch_news(feeds):
    items = []
    for url, source in feeds:
        try:
            root = ET.fromstring(get(url))
        except Exception as exc:  # noqa: BLE001
            print(f"  ! RSS فشل: {url} ({exc})", file=sys.stderr)
            continue
        for it in root.iter("item"):
            title = (it.findtext("title") or "").strip()
            if not title:
                continue
            if source == "الجزيرة" and not any(w in title for w in SPORT_WORDS):
                continue
            link = (it.findtext("link") or "").strip()
            pub = (it.findtext("pubDate") or "").strip()
            items.append({"title": title, "source": source, "url": link or url,
                          "time": pub[17:22] if len(pub) > 22 else ""})
            if len(items) >= 12:
                break
    return items[:12]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", choices=["apifootball", "thesportsdb"], default="apifootball")
    ap.add_argument("--news", action="store_true", help="حدّث الأخبار من RSS")
    ap.add_argument("--out", default=str(SNAP))
    ap.add_argument("--season", type=int, default=dt.datetime.now(TZ).year)
    args = ap.parse_args()

    snap = json.loads(SNAP.read_text(encoding="utf-8"))
    snap.setdefault("meta", {})["updated_at"] = dt.datetime.now(TZ).isoformat(timespec="seconds")
    snap["meta"]["updated_label"] = now_label()

    if args.provider == "apifootball":
        key = os.environ.get("APIFOOTBALL_KEY", "").strip()
        if not key:
            sys.exit("محتاج APIFOOTBALL_KEY في البيئة (سجّل مجانًا على api-football.com، 100 طلب/يوم).")
        today_rows, tomorrow_rows, eg_rows, epl_rows = fetch_apifootball(key, args.season)
        snap["today"] = {"label": day_label(0), "groups": group_matches(today_rows)}
        snap["tomorrow"] = {"label": day_label(1), "groups": group_matches(tomorrow_rows)}
        if eg_rows:
            snap["standings"][0]["rows"] = eg_rows
            snap["standings"][0]["meta"] = f"من API-Football · موسم {args.season}"
        if epl_rows:
            snap["standings"][1]["rows"] = epl_rows
            snap["standings"][1]["meta"] = f"من API-Football · موسم {args.season}"
    else:
        past, nxt, rows = fetch_thesportsdb()
        snap["today"] = {"label": day_label(0), "groups": group_matches(nxt)}
        snap["results"] = [{"label": "آخر النتايج", "groups": group_matches(past)}]
        if rows:
            snap["standings"][0]["rows"] = rows
            snap["standings"][0]["meta"] = "من TheSportsDB (الخطة المجانية: أول 5 فرق بس)"

    if args.news:
        feeds = [
            ("https://www.aljazeera.net/aljazeerarss/a7c186be-1baa-4bd4-9d80-a84db769f779/73d0e1b4-532f-45ef-b135-bfdff8b8cab9", "الجزيرة"),
        ]
        items = fetch_news(feeds)
        if items:
            snap["news"] = {"label": "آخر الأخبار", "items": items}

    pathlib.Path(args.out).write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"تم التحديث: {args.out}")

    if pathlib.Path(args.out).resolve() == SNAP.resolve():
        os.system(f'cd "{ROOT}" && python3 build.py')


if __name__ == "__main__":
    main()
