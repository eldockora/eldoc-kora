#!/usr/bin/env python3
"""تحديث بيانات Mahmoud Sayed Kora من API-Football (خطة مجانية) + RSS.

    python3 scripts/refresh.py --provider apifootball --news

المفتاح: متغير البيئة APIFOOTBALL_KEY، أو ملف خاص بره مجلد الموقع:
    /workspace/.secrets/apifootball.key
ممنوع يتكتب المفتاح في أي ملف من ملفات الموقع نفسه.

ملاحظة عن الخطة المجانية (اتأكدنا منها بالاختبار):
- المباريات بالتاريخ (fixtures?date=...) شغالة، وفيها النتايج والدقايق المباشرة.
- الترتيب (standings) **مش** متاح للموسم الحالي على الخطة المجانية
  (الرسالة: "Free plans do not have access to this season, try from 2023 to 2025").
  فبنستخدم API للمباريات والنتايج، والترتيب بيفضل من مصدر عام (ترانسفير ماركت / ESPN).
"""
import argparse
import datetime as dt
import email.utils
import html as htmlmod
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
SNAP = ROOT / "data" / "snapshot.json"
KEY_FILE = pathlib.Path("/workspace/.secrets/apifootball.key")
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
LEAGUES_BY_NAME = {
    "egyptian premier league": "الدوري المصري",
    "egypt cup": "كأس مصر",
    "saudi pro league": "الدوري السعودي",
}

TEAMS = {
    # مصر
    "Pyramids": "بيراميدز", "Pyramids FC": "بيراميدز", "Al Ahly": "الأهلي",
    "Al Ahly FC": "الأهلي", "Zamalek": "الزمالك", "Zamalek SC": "الزمالك",
    "Cleopatra FC": "سيراميكا كليوباترا", "Ceramica Cleopatra": "سيراميكا كليوباترا",
    "Modern Sport": "مودرن سبورت", "Modern Sport Club": "مودرن سبورت",
    "Ittihad Alexandria": "الاتحاد السكندري", "Zed FC": "زد", "ZED": "زد",
    "El Sharkia Enppi": "الشرقية إنبي", "Enppi": "الشرقية إنبي",
    "El Mokawloon": "المقاولون العرب", "Al-Mokawloon al-Arab": "المقاولون العرب",
    "El Masry": "المصري", "Bank El Ahly": "البنك الأهلي", "Smouha": "سموحة",
    "Ghazl El Mahalla": "غزل المحلة", "Wadi Degla": "وادي دجلة", "Qanah": "القناة",
    "Tala'ea El Gaish": "طلائع الجيش", "Abo Qir Fertilizers": "أبو قير للأسمدة",
    "Suez Petrojet": "م. السويس بتروجت", "Petrojet": "م. السويس بتروجت",
    "Petrol Asyut": "بترول أسيوط", "El Gouna": "الجونة",
    # إنجلترا
    "Arsenal": "أرسنال", "Manchester City": "مانشستر سيتي", "Brighton": "برايتون",
    "Liverpool": "ليفربول", "Leeds": "ليدز يونايتد", "Leeds United": "ليدز يونايتد",
    "Brentford": "برينتفورد", "Chelsea": "تشيلسي", "Aston Villa": "أستون فيلا",
    "Newcastle": "نيوكاسل", "Newcastle United": "نيوكاسل", "Bournemouth": "بورنموث",
    "Hull City": "هال سيتي", "Tottenham": "توتنهام", "Nottingham Forest": "نوتنجهام فورست",
    "Everton": "إيفرتون", "Manchester United": "مانشستر يونايتد", "Sunderland": "سندرلاند",
    "Coventry": "كوفنتري سيتي", "Fulham": "فولام", "Crystal Palace": "كريستال بالاس",
    "Ipswich": "إبسويتش تاون", "Ipswich Town": "إبسويتش تاون",
    # السعودية
    "Abha": "أبها", "Al-Fateh": "الفتح", "NEOM": "نيوم", "Al-Ahli Jeddah": "أهلي جدة",
    "Al-Nassr": "النصر", "Al-Hilal Saudi FC": "الهلال", "Al-Hilal": "الهلال",
    "Al-Ittihad FC": "الاتحاد", "Al-Ittihad": "الاتحاد", "Al-Taawoun": "التعاون",
    "Al-Khaleej": "الخليج", "Al-Riyadh": "الرياض", "Al-Faisaly": "الفيصلي",
    "Al-Shabab": "الشباب", "Al-Qadsiah": "القادسية", "Al-Diriyah": "الدرعية",
    "Al-Fayha": "الفيحاء", "Al-Hazem": "الحزم", "Al-Kholood": "الخلود",
    "Al-Ettifaq": "الاتفاق", "Al-Okhdood": "الأخدود", "Damac": "ضمك",
    "Al-Raed": "الرائد", "Al-Wehda": "الوحدة", "Al-Najma": "النجمة",
    "Al Taawon": "التعاون", "Al Taawoun": "التعاون", "Al Kholood": "الخلود",
    "Al Khulood": "الخلود", "Al Hazm": "الحزم", "Al Khaleej": "الخليج",
    "Al Ettifaq": "الاتفاق", "Al Fateh": "الفتح", "Al Riyadh": "الرياض",
    "Al Shabab": "الشباب", "Al Qadsiah": "القادسية", "Al Fayha": "الفيحاء",
    "Al Okhdood": "الأخدود", "Al Najma": "النجمة", "Al Diriyah": "الدرعية",
    "Al Faisaly": "الفيصلي", "Al Ittihad": "الاتحاد", "Al Hilal": "الهلال",
    "Al Nassr": "النصر", "Al Ahli Jeddah": "أهلي جدة", "Al Ahli": "أهلي جدة",
    # إسبانيا
    "Barcelona": "برشلونة", "Real Madrid": "ريال مدريد", "Espanyol": "إسبانيول",
    "Valencia": "فالنسيا", "Levante": "ليفانتي", "Osasuna": "أوساسونا",
    "Real Sociedad": "ريال سوسيداد", "Rayo Vallecano": "رايو فايكانو",
    "Atletico Madrid": "أتلتيكو مدريد", "Athletic Club": "أتلتيك بلباو",
    "Sevilla": "إشبيلية", "Real Betis": "ريال بيتيس", "Villarreal": "فياريال",
    "Girona": "جيرونا", "Celta Vigo": "سيلتا فيجو", "Getafe": "خيتافي",
    "Mallorca": "مايوركا", "Alaves": "ألافيس", "Elche": "إلتشي",
    # إيطاليا
    "Roma": "روما", "Milan": "ميلان", "Monza": "مونزا", "Torino": "تورينو",
    "Fiorentina": "فيورنتينا", "Lazio": "لاتسيو", "Cagliari": "كالياري",
    "Genoa": "جنوى", "Venezia": "فينيسيا", "Frosinone": "فروزينوني",
    "Inter": "إنتر", "Juventus": "يوفنتوس", "Napoli": "نابولي", "Atalanta": "أتالانتا",
    "Bologna": "بولونيا", "Udinese": "أودينيزي", "Lecce": "ليتشي",
    # فرنسا
    "Monaco": "موناكو", "Nice": "نيس", "Lorient": "لوريان", "Auxerre": "أوكسير",
    "Toulouse": "تولوز", "Angers": "أنجيه", "Troyes": "تروا", "Rennes": "ستاد رين",
    "Brest": "ستاد بريست", "Marseille": "أولمبيك مارسيليا", "Lyon": "ليون",
    "Lille": "ليل", "Paris Saint Germain": "باريس سان جيرمان", "Strasbourg": "ستراسبورج",
    # البرتغال
    "Santa Clara": "سانتا كلارا", "Sporting CP": "سبورتنج لشبونة", "Benfica": "بنفيكا",
    "Porto": "بورتو", "Braga": "براجا",
    # الإمارات
    "Al-Wasl": "الوصل", "Al-Ain": "العين", "Ajman": "عجمان", "Al-Dhafra": "الظفرة",
    "United FC": "يونايتد إف سي", "Shabab Al-Ahli": "شباب الأهلي",
}

TEAMS.update({
    # أسماء تانية ظهرت في ردود الـAPI
    "AC Milan": "ميلان", "AS Roma": "روما", "Inter Milan": "إنتر",
    "Paris Saint-Germain": "باريس سان جيرمان", "PSG": "باريس سان جيرمان",
    "Estac Troyes": "تروا", "Stade Brestois 29": "ستاد بريست",
    "Sporting Lisbon": "سبورتنج لشبونة", "Sporting CP": "سبورتنج لشبونة",
    "National Bank of Egypt": "البنك الأهلي", "Al Mokawloon": "المقاولون العرب",
    "Al Ahly SC": "الأهلي", "Zamalek SC": "الزمالك",
    "Al Khaleej Saihat": "الخليج", "Al Khaleej": "الخليج",
    "Al Nasr": "النصر", "Al Nassr FC": "النصر",
    "Al-Faisaly FC": "الفيصلي", "Al Faisaly": "الفيصلي",
    "Al-Qadisiyah FC": "القادسية", "Al Qadsiah": "القادسية",
    "Al-Wasl FC": "الوصل", "Al Wasl": "الوصل",
    "Dubai United": "يونايتد إف سي", "United FC": "يونايتد إف سي",
    "Al Ain": "العين", "Ajman": "عجمان", "Al Dhafra": "الظفرة",
    "Shabab Al Ahli": "شباب الأهلي",
    "Al Taawon": "التعاون", "Al Kholood": "الخلود", "Al Hazm": "الحزم",
    "Al Ettifaq": "الاتفاق", "Al Fateh": "الفتح", "Al Riyadh": "الرياض",
    "Al Shabab": "الشباب", "Al Fayha": "الفيحاء", "Al Okhdood": "الأخدود",
    "Al Najma": "النجمة", "Al Diriyah": "الدرعية", "Al Raed": "الرائد",
    "Al Wehda": "الوحدة", "Damac": "ضمك", "Al Ittihad": "الاتحاد",
    "Al Hilal": "الهلال", "Al Ahli": "أهلي جدة", "Al Ahli Jeddah": "أهلي جدة",
})


SPORT_RE = re.compile(
    r"(?<![\u0621-\u064A])(?:مباراة|مباريات|الدوري|دوري|فريق|لاعب|لاعبين|منتخب|كأس|ملعب|"
    r"مدرب|انتقال|انتقالات|ديربي|هدف|أهداف|برشلونة|ريال مدريد|ليفربول|الأهلي|الزمالك|"
    r"ميسي|رونالدو|مونديال|تصفيات|الكونفدرالية|أبطال إفريقيا)(?![\u0621-\u064A])"
)

# عناوين التحديث اللحظي — بتقدم بسرعة وبتبقى غلط بعد الماتش
STALE_RE = re.compile(r"(?:بعد مرور\s*\d+|الدقيقة\s*\d+|نتيجة مباراة|مباشر الآن|لايف)")

# أسماء الأندية المصرية — بنستخدمها عشان مانكررش نفس الخبر من نفس المصدر
CLUBS_RE = re.compile(
    r"(?:الأهلي|الزمالك|بيراميدز|الإسماعيلي|الاتحاد السكندري|المصري|سموحة|إنبي|بتروجت|"
    r"فيوتشر|مودرن|سيراميكا|الجونة|حرس الحدود|طلائع|الداخلية|البنك الأهلي|فاركو|"
    r"بلدية المحلة|السكة الحديد|المقاولون|أسوان|الزرقا|غزل|المنيا|شبين|نجوم|بروكسي)"
)

# كورة مصرية بالتحديد — بنقدّمها في قايمة الأخبار لو المصدر مصري عام
EGY_RE = re.compile(
    r"(?:الأهلي|الزمالك|بيراميدز|الإسماعيلي|الاتحاد السكندري|المصري|سموحة|إنبي|بتروجت|"
    r"فيوتشر|مودرن|سيراميكا|الجونة|حرس الحدود|طلائع|الداخلية|البنك الأهلي|فاركو|"
    r"بلدية المحلة|السكة الحديد|المقاولون|أسوان|الزرقا|غزل|المنيا|شبين|نجوم|بروكسي|"
    r"كأس مصر|الدوري المصري|منتخب مصر|الفراعنة|محمد صلاح|رمضان صبحي|حسام حسن|"
    r"القلعة البيضاء|القلعة الحمراء|أهلاوي|زملكاوي)"
)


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


def _team_key(name):
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


TEAMS_NORM = {_team_key(k): v for k, v in TEAMS.items()}


def ar(team):
    return TEAMS.get(team) or TEAMS_NORM.get(_team_key(team)) or team


def group_matches(rows):
    order, buckets = [], {}
    for comp, m in rows:
        if comp not in buckets:
            buckets[comp] = []
            order.append(comp)
        buckets[comp].append(m)
    return [{"competition": c, "matches": buckets[c]} for c in order]


def competition_for(it):
    league = it.get("league") or {}
    name = (league.get("name") or "").strip()
    country = (league.get("country") or "").strip()
    return LEAGUES_NORM.get((_norm_key(country), _norm_key(name))) or LEAGUES_BY_NAME.get(_norm_key(name))


def to_match(it):
    fixture = it.get("fixture") or {}
    status_obj = fixture.get("status") or {}
    st = status_obj.get("short", "NS")
    if st in ("FT", "AET", "PEN"):
        status, badge = "ft", "انتهت"
    elif st in ("1H", "2H", "HT", "ET", "P", "BT", "LIVE"):
        elapsed = status_obj.get("elapsed")
        status, badge = "live", (f"{elapsed}′" if elapsed else "مباشر")
    else:
        status, badge = "ns", ""
    goals = it.get("goals") or {}
    return {
        "home": ar(((it.get("teams") or {}).get("home") or {}).get("name", "")),
        "away": ar(((it.get("teams") or {}).get("away") or {}).get("name", "")),
        "time": (fixture.get("date") or "")[11:16],
        "status": status,
        "sh": goals.get("home"),
        "sa": goals.get("away"),
        "badge": badge,
    }


# ---------------- API-Football ----------------
def fetch_apifootball(key):
    base = "https://v3.football.api-sports.io"
    hdr = {"x-apisports-key": key}
    today = dt.datetime.now(TZ).date()

    def fixtures(date):
        try:
            data = json.loads(get(f"{base}/fixtures?date={date}&timezone=Africa/Cairo", hdr))
        except urllib.error.HTTPError as exc:
            print(f"  ! fixtures {date}: HTTP {exc.code}", file=sys.stderr)
            return []
        if data.get("errors"):
            print(f"  ! fixtures {date}: {data['errors']}", file=sys.stderr)
        return data.get("response") or []

    def collect(items):
        out = []
        for it in items:
            comp = competition_for(it)
            if comp:
                out.append((comp, to_match(it)))
        return out

    today_rows = collect(fixtures(today.isoformat()))
    tomorrow_rows = collect(fixtures((today + dt.timedelta(days=1)).isoformat()))
    results_days = []
    for offset in (-1,):
        rows = collect(fixtures((today + dt.timedelta(days=offset)).isoformat()))
        if rows:
            results_days.append({"label": day_label(offset), "groups": group_matches(rows)})
    return today_rows, tomorrow_rows, results_days


def fetch_apifootball_standings(key, season):
    """الخطة المجانية مش بتسمح بالموسم الحالي؛ بترجع [] في الحالة دي."""
    base = "https://v3.football.api-sports.io"
    out = {}
    for league_id in (233, 39):
        try:
            data = json.loads(get(f"{base}/standings?league={league_id}&season={season}", {"x-apisports-key": key}))
        except urllib.error.HTTPError as exc:
            print(f"  ! standings {league_id}: HTTP {exc.code}", file=sys.stderr)
            continue
        if data.get("errors"):
            print(f"  ! standings {league_id}: {data['errors']}", file=sys.stderr)
            continue
        try:
            table = data["response"][0]["league"]["standings"][0]
        except (KeyError, IndexError):
            continue
        out[league_id] = [{
            "pos": r.get("rank"), "team": ar((r.get("team") or {}).get("name", "")),
            "p": (r.get("all") or {}).get("played"), "w": (r.get("all") or {}).get("win"),
            "d": (r.get("all") or {}).get("draw"), "l": (r.get("all") or {}).get("lose"),
            "gf": (r.get("all") or {}).get("goals", {}).get("for"),
            "ga": (r.get("all") or {}).get("goals", {}).get("against"),
            "gd": r.get("goalsDiff"), "pts": r.get("points"),
        } for r in table]
    return out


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
def rss_date(item):
    """تاريخ الخبر من الـRSS بصيغة ISO، وفاضي لو مش موجود."""
    raw = (item.findtext("pubDate") or "").strip()
    if not raw:
        return ""
    try:
        d = email.utils.parsedate_to_datetime(raw)
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(TZ).isoformat(timespec="seconds")
    except Exception:  # noqa: BLE001
        return ""


def rss_summary(item, title, limit=220):
    """وصف مختصر من غير HTML، وبنقطعه عند آخر كلمة كاملة."""
    raw = item.findtext("description") or ""
    txt = htmlmod.unescape(re.sub(r"<[^>]+>", " ", raw))
    txt = re.sub(r"\s+", " ", txt).strip()
    if not txt or txt.startswith(title[:20]):
        txt = txt or ""
    if len(txt) > limit:
        cut = txt[:limit].rsplit(" ", 1)[0]
        txt = cut + "…"
    return txt


def fetch_news(feeds, limit=10):
    """feeds = [(url, اسم المصدر, فلتر إجباري أو None)].

    بترجع أخبار كورة، وبتقدّم الأخبار المصرية، وبتشيل التكرار.
    """
    picked = []
    seen_words = []
    seen_clubs = []
    per_source = {}
    max_per_source = max(3, limit // 2)
    for url, source, must in feeds:
        try:
            root = ET.fromstring(get(url, headers={
                "User-Agent": "Mozilla/5.0 (compatible; ELDOC-KORA/1.0; +https://eldockora.github.io/eldoc-kora/)"}))
        except Exception as exc:  # noqa: BLE001
            print(f"  ! RSS فشل: {url} ({exc})", file=sys.stderr)
            continue
        for pos, it in enumerate(root.iter("item")):
            title = (it.findtext("title") or "").strip()
            if not title:
                continue
            if not SPORT_RE.search(title):
                continue
            if must is not None and not must.search(title):
                continue
            # بنستبعد عناوين التحديث اللحظي (بتبقى غلط بعد ما المباراة تخلص)
            if STALE_RE.search(title):
                continue
            clubs = frozenset(CLUBS_RE.findall(title))
            if clubs and any(src == source and (clubs <= c or c <= clubs) for src, c in seen_clubs):
                continue
            words = {w for w in re.split(r"[^\w\u0621-\u064A]+", title) if len(w) > 2}
            if any(len(words & w2) / max(1, len(words | w2)) > 0.45 for w2 in seen_words):
                continue
            if clubs:
                seen_clubs.append((source, clubs))
            seen_words.append(words)
            if per_source.get(source, 0) >= max_per_source:
                continue
            per_source[source] = per_source.get(source, 0) + 1
            link = (it.findtext("link") or "").strip()
            picked.append(((0 if EGY_RE.search(title) else 1, pos),
                           {"title": title, "source": source, "url": link or url,
                            "time": "", "date": rss_date(it), "summary": rss_summary(it, title)}))
    picked.sort(key=lambda t: t[0])
    return [item for _, item in picked[:limit]]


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
        if not key and KEY_FILE.exists():
            key = KEY_FILE.read_text(encoding="utf-8").strip()
        if not key:
            sys.exit("محتاج APIFOOTBALL_KEY في البيئة أو الملف /workspace/.secrets/apifootball.key")

        today_rows, tomorrow_rows, results_days = fetch_apifootball(key)
        if today_rows:
            snap["today"] = {"label": day_label(0), "groups": group_matches(today_rows)}
        if tomorrow_rows:
            snap["tomorrow"] = {"label": day_label(1), "groups": group_matches(tomorrow_rows)}
        if results_days:
            archive_path = ROOT / "data" / "results-archive.json"
            archive = []
            if archive_path.exists():
                try:
                    archive = json.loads(archive_path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    archive = []
            labels = {d["label"] for d in results_days}
            snap["results"] = results_days + [d for d in archive if d.get("label") not in labels]
        tables = fetch_apifootball_standings(key, args.season)
        if tables.get(233):
            snap["standings"][0]["rows"] = tables[233]
            snap["standings"][0]["meta"] = f"من API-Football · موسم {args.season}"
        if tables.get(39):
            snap["standings"][1]["rows"] = tables[39]
            snap["standings"][1]["meta"] = f"من API-Football · موسم {args.season}"
    else:
        past, nxt, rows = fetch_thesportsdb()
        snap["today"] = {"label": day_label(0), "groups": group_matches(nxt)}
        snap["results"] = [{"label": "آخر النتايج", "groups": group_matches(past)}]
        if rows:
            snap["standings"][0]["rows"] = rows
            snap["standings"][0]["meta"] = "من TheSportsDB (الخطة المجانية: أول 5 فرق بس)"

    if args.news:
        # كل المصادر دي اتعصرت واتأكدنا إنها شغالة من غير حساب (يناير 2027).
        # المصري العام (فيتو) بناخد منه الكورة المصرية بس؛ الباقي أقسام رياضة.
        feeds = [
            ("https://www.vetogate.com/rss", "فيتو", EGY_RE),
            ("https://www.skynewsarabia.com/rss/sport.xml", "سكاي نيوز عربية", None),
            ("https://www.alquds.co.uk/category/%D8%B1%D9%8A%D8%A7%D8%B6%D8%A9/feed/", "القدس العربي", None),
            ("https://www.aljazeera.net/aljazeerarss/a7c186be-1baa-4bd4-9d80-a84db769f779/73d0e1b4-532f-45ef-b135-bfdff8b8cab9", "الجزيرة", None),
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
