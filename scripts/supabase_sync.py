#!/usr/bin/env python3
"""يزامن ماتشات اليوم/بكرة + النتايج مع Supabase، وبعدها يحسب نقاط التوقعات.

بيتشغّل من GitHub Action بعد scripts/refresh.py (مش من المتصفح)، وبيمشي بمفتاح service_role
اللي في GitHub Secrets. القواعد نفسها (7 / 3 / 0) متطبقة جوه الدالة score_predictions في
supabase/schema.sql — السكربت بينادي الدالة بس، فمفيش منطق نقاط مكرر في مكانين.

المتغيرات: SUPABASE_URL, SUPABASE_SERVICE_KEY
"""
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "data" / "snapshot.json"
ARCHIVE = ROOT / "data" / "results-archive.json"

URL = (os.environ.get("SUPABASE_URL") or "").rstrip("/")
KEY = os.environ.get("SUPABASE_SERVICE_KEY") or ""

STATUS = {"ns": "NS", "live": "LIVE", "ft": "FT"}


def rpc(name, payload=None):
    body = json.dumps(payload if payload is not None else {}).encode()
    req = urllib.request.Request(
        f"{URL}/rest/v1/rpc/{name}",
        data=body,
        headers={
            "apikey": KEY,
            "Authorization": f"Bearer {KEY}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as r:
        raw = r.read().decode() or "null"
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


def rows_from(days, out):
    """يجمع صفوف fixtures من بلوكات أيام الـsnapshot (بتتخطى أي ماتش من غير id أو وقت)."""
    for day in days:
        for g in (day or {}).get("groups", []) or []:
            for m in g.get("matches", []) or []:
                fid = m.get("id")
                kick = m.get("kickoff")
                if not fid or not kick:
                    continue
                st = STATUS.get(m.get("status") or "ns", "NS")
                sh, sa = m.get("sh"), m.get("sa")
                out[str(fid)] = {
                    "fixture_id": int(fid),
                    "kickoff": kick,
                    "league": g.get("competition") or "",
                    "home_name": m.get("home") or "",
                    "away_name": m.get("away") or "",
                    "status": st,
                    "home_goals": None if sh in (None, "") else int(sh),
                    "away_goals": None if sa in (None, "") else int(sa),
                }
    return out


def main():
    if not URL or not KEY:
        sys.exit("SUPABASE_URL / SUPABASE_SERVICE_KEY مش متظبطين")
    if not SNAPSHOT.exists():
        sys.exit("data/snapshot.json مش موجود — شغّل refresh.py الأول")

    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    rows = {}
    rows_from([snap.get("today"), snap.get("tomorrow")], rows)
    rows_from(snap.get("results", []), rows)
    if ARCHIVE.exists():
        try:
            rows_from(json.loads(ARCHIVE.read_text(encoding="utf-8")), rows)
        except (json.JSONDecodeError, OSError) as exc:
            print(f"  ! archive: {exc}", file=sys.stderr)

    payload = list(rows.values())
    if not payload:
        print("مفيش صفوف تتزامن")
        return

    try:
        n = rpc("sync_fixtures", {"payload": payload})
        print(f"fixtures: {n} صف اتزامن (منهم {sum(1 for r in payload if r['status'] == 'FT')} خلصوا)")
    except urllib.error.HTTPError as exc:
        sys.exit(f"sync_fixtures فشل: HTTP {exc.code} {exc.read().decode()[:300]}")

    try:
        scored = rpc("score_predictions")
        print(f"scoring: {json.dumps(scored, ensure_ascii=False)}")
    except urllib.error.HTTPError as exc:
        sys.exit(f"score_predictions فشل: HTTP {exc.code} {exc.read().decode()[:300]}")


if __name__ == "__main__":
    main()
