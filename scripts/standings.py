#!/usr/bin/env python3
"""تحديث جدول الترتيب (المصري والإنجليزي) من مصادر عامة + إعادة بناء الموقع.

    python3 scripts/standings.py

- الدوري المصري: ترانسفير ماركت (الجدول الكامل، 20 فريق).
- الدوري الإنجليزي: ESPN (واجهة JSON العامة).

الخطة المجانية لـAPI-Football مش بتسمح بالترتيب للموسم الحالي، فالسكربت ده
هو المسار اليدوي/الأسبوعي لتحديث الترتيب. شغّله كل ما تحب، وهو بيكتب
data/snapshot.json ويعيد بناء index.html لوحده.
"""
import argparse
import datetime as dt
import html as html_lib
import json
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
SNAP = ROOT / "data" / "snapshot.json"
TZ = dt.timezone(dt.timedelta(hours=2))

sys.path.insert(0, str(ROOT / "scripts"))
from refresh import TEAMS, ar  # noqa: E402

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122 Safari/537.36")

TRANSFERMARKT_EGY = "https://www.transfermarkt.co.uk/egyptian-premier-league/tabelle/wettbewerb/EGY1"
ESPN_EPL = "https://site.api.espn.com/apis/v2/sports/soccer/eng.1/standings"

EXTRA_ALIASES = {
    "Ittihad Alex": "الاتحاد السكندري",
    "Sharkia Enppi": "الشرقية إنبي",
    "El Mahalla": "غزل المحلة",
    "Talaea El Gaish": "طلائع الجيش",
    "A. Abo Qir": "أبو قير للأسمدة",
    "Abo Qir": "أبو قير للأسمدة",
    "Brighton & Hove Albion": "برايتون",
    "AFC Bournemouth": "بورنموث",
    "Tottenham Hotspur": "توتنهام",
    "Coventry City": "كوفنتري سيتي",
    "Newcastle United": "نيوكاسل",
    "Leeds United": "ليدز يونايتد",
    "Ipswich Town": "إبسويتش تاون",
    "Cleopatra": "سيراميكا كليوباترا",
    "Pyramids": "بيراميدز",
    "Ceramica": "سيراميكا كليوباترا",
}
TEAMS.update(EXTRA_ALIASES)


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en,ar"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def clean_club(name):
    value = html_lib.unescape(str(name or ""))
    value = re.sub(r"\s+(SC|FC|AFC|CF|Calcio|SAD)$", "", value.strip())
    return value.strip()


def strip_tags(value):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", value)).strip()


def parse_transfermarkt(html):
    """يرجع صفوف الترتيب من جدول ترانسفير ماركت."""
    table_start = html.find('class="items"')
    if table_start == -1:
        return []
    table = html[table_start:]
    body = table[table.find("<tbody"):]
    rows = []
    for chunk in body.split("<tr>")[1:]:
        cells = re.findall(r"<td[^>]*>(.*?)</td>", chunk, re.S)
        if len(cells) < 10:
            continue
        rank = strip_tags(cells[0]).split(" ")[0]
        club_cell = cells[2]
        title = re.search(r'title="([^"]+)"', club_cell)
        club = clean_club(title.group(1) if title else strip_tags(club_cell))
        numbers = [strip_tags(c) for c in cells[3:10]]
        goals = numbers[4] if len(numbers) > 4 else ""
        goals_match = re.match(r"(\d+)\s*:\s*(\d+)", goals)
        try:
            row = {
                "pos": int(rank),
                "team": ar(club),
                "p": int(numbers[0] or 0),
                "w": int(numbers[1] or 0),
                "d": int(numbers[2] or 0),
                "l": int(numbers[3] or 0),
                "gf": int(goals_match.group(1)) if goals_match else None,
                "ga": int(goals_match.group(2)) if goals_match else None,
                "gd": int(numbers[5].replace("+", "")) if numbers[5] else 0,
                "pts": int(numbers[6] or 0),
            }
        except (ValueError, IndexError):
            continue
        if row["p"] == 0 and row["pts"] == 0 and row["w"] == 0:
            continue
        rows.append(row)
    return rows


def parse_espn(json_text):
    data = json.loads(json_text)
    children = data.get("children") or []
    if children:
        entries = children[0]["standings"]["entries"]
    else:
        entries = (data.get("standings") or {}).get("entries") or []
    rows = []
    for e in entries:
        stats = {s.get("name"): s.get("value") for s in e.get("stats", [])}
        name = (e.get("team") or {}).get("displayName", "")
        rows.append({
            "pos": int(stats.get("rank") or 0),
            "team": ar(name),
            "p": int(stats.get("gamesPlayed") or 0),
            "w": int(stats.get("wins") or 0),
            "d": int(stats.get("ties") or 0),
            "l": int(stats.get("losses") or 0),
            "gf": int(stats.get("pointsFor") or 0),
            "ga": int(stats.get("pointsAgainst") or 0),
            "gd": int(stats.get("pointDifferential") or 0),
            "pts": int(stats.get("points") or 0),
        })
    rows.sort(key=lambda r: (r["pos"] or 999))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="اطبع الأرقام من غير ما تكتب الملفات")
    args = ap.parse_args()

    snap = json.loads(SNAP.read_text(encoding="utf-8"))
    stamp = dt.datetime.now(TZ)
    label = f"{stamp.day} {['يناير','فبراير','مارس','أبريل','مايو','يونيو','يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر'][stamp.month - 1]}"

    try:
        egy_rows = parse_transfermarkt(fetch(TRANSFERMARKT_EGY))
    except Exception as exc:  # noqa: BLE001
        print(f"! فشل جلب ترتيب الدوري المصري: {exc}", file=sys.stderr)
        egy_rows = []

    try:
        epl_rows = parse_espn(fetch(ESPN_EPL))
    except Exception as exc:  # noqa: BLE001
        print(f"! فشل جلب ترتيب الدوري الإنجليزي: {exc}", file=sys.stderr)
        epl_rows = []

    for table in snap.get("standings", []):
        if table.get("id") == "eg" and egy_rows:
            table["rows"] = egy_rows
            table["meta"] = f"بعد {egy_rows[0]['p']} جولة · ترانسفير ماركت (تحديث {label})"
            table["source_url"] = TRANSFERMARKT_EGY
        if table.get("id") == "epl" and epl_rows:
            table["rows"] = epl_rows
            table["meta"] = f"بعد {epl_rows[0]['p']} جولة · ESPN (تحديث {label})"
            table["source_url"] = "https://www.espn.com/soccer/standings/_/league/eng.1"

    print(f"مصري: {len(egy_rows)} فريق | إنجليزي: {len(epl_rows)} فريق")
    if egy_rows:
        print("  أول 3:", [(r["pos"], r["team"], r["pts"]) for r in egy_rows[:3]])
    if epl_rows:
        print("  أول 3:", [(r["pos"], r["team"], r["pts"]) for r in epl_rows[:3]])

    if args.dry_run:
        return

    SNAP.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"تم تحديث {SNAP}")
    import subprocess
    subprocess.run([sys.executable, str(ROOT / "build.py")], check=False)


if __name__ == "__main__":
    main()
