"""Haftalık Spor Toto programını ve 15 maçın iddaa / Bet365 / William Hill 1X2 oranlarını toplar.

Çıktı: docs/data/sportoto.json (paneldeki "Spor Toto Oran Analizi" sekmesi için).
"""
import json
import os
import time
from datetime import datetime, timedelta, timezone

import requests

from kupon import _sim

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "docs", "data", "sportoto.json")
TOTO_API = "https://sportotov2.iddaa.com/SporToto"
TOTO_JSON = "https://okira59.github.io/toto/data/toto.json"
SB = "https://sportsbookv2.iddaa.com/sportsbook"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
TR = timezone(timedelta(hours=3))

S = requests.Session()


def jget(url, params=None, tries=3):
    for i in range(tries):
        try:
            r = S.get(url, params=params, headers=UA, timeout=20)
            if r.status_code == 200:
                return r.json()
        except (requests.RequestException, ValueError):
            pass
        time.sleep(1.5 * (i + 1))
    return None


def split_name(n):
    for sep in (" - ", "-"):
        if sep in n:
            h, a = n.split(sep, 1)
            return h.strip(), a.strip()
    return n.strip(), ""


def ts_of(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=TR).timestamp())


def fetch_iddaa_odds(rows):
    """iddaa bülteninden (type 0 ve 1) Spor Toto maçlarının güncel 1-X-2 oranlarını eşleştirir."""
    lst = []
    for t in (0, 1):
        d = jget(f"{SB}/events", {"st": 1, "type": t, "version": 0})
        lst += (d or {}).get("data", {}).get("events", [])
    cand = [{"i": x.get("i"), "h": x.get("hn", ""), "a": x.get("an", ""),
             "ts": x.get("d", 0), "m": x.get("m", [])} for x in lst]
    for r in rows:
        best, bs = None, 0
        for x in cand:
            if abs(x["ts"] - r["ts"]) > 1800:
                continue
            sc = _sim(r["ev"], x["h"]) + _sim(r["dep"], x["a"])
            if sc > bs:
                best, bs = x, sc
        if not (best and bs >= 1.0):
            continue
        ms = best["m"]
        if not any(m.get("t") == 1 and m.get("st") == 1 for m in ms):
            ms = ((jget(f"{SB}/event/{best['i']}") or {}).get("data") or {}).get("m") or []
        for m in ms:
            if m.get("t") == 1 and m.get("st") == 1:
                o = {x["n"]: round(float(x["odd"]), 2) for x in m.get("o", []) if x.get("odd")}
                if all(k in o for k in ("1", "0", "2")):
                    r["oran"]["iddaa"] = [o["1"], o["0"], o["2"]]
                    break


def merge_toto_json(rows, cyc):
    """okira59.github.io/toto/data/toto.json aynı haftadaysa Bet365 / William Hill oranlarını ekler."""
    t = jget(TOTO_JSON, tries=2)
    if not t or t.get("hafta") != cyc:
        return
    by_no = {m.get("no"): m for m in t.get("maclar") or []}
    for r in rows:
        m = by_no.get(r["no"])
        if not m:
            continue
        if not r.get("lig") and m.get("lig"):
            r["lig"] = m["lig"]
        if not r.get("halk") and m.get("halk"):
            r["halk"] = m["halk"]
        for bk, v in (m.get("oran") or {}).items():
            vals = v.get("o") if isinstance(v, dict) else v
            if vals and len(vals) == 3 and all(vals):
                if bk == "iddaa" and "iddaa" in r["oran"]:
                    continue
                r["oran"][bk] = [round(float(x), 2) for x in vals]
        if m.get("sonuc"):
            r["sonuc"] = m["sonuc"]
        if m.get("kazanan"):
            r["kazanan"] = m["kazanan"]


def main():
    prog = (jget(TOTO_API) or {}).get("data")
    if not prog:
        print("! Spor Toto programı alınamadı; mevcut veri korunuyor")
        return
    cyc = prog["gameCycleNo"]
    rows = []
    for e in sorted(prog.get("events") or [], key=lambda x: x.get("eventNo", 0)):
        ev, dep = split_name(e.get("eventName") or "")
        hp = e.get("betsPercent") or {}
        halk = [hp.get("1"), hp.get("0"), hp.get("2")] if hp else None
        rows.append({
            "no": e["eventNo"],
            "ev": ev,
            "dep": dep,
            "lig": e.get("competitionShortName") or e.get("competitionName") or "",
            "ts": ts_of(e["eventDate"]) if e.get("eventDate") else 0,
            "halk": halk,
            "oran": {},
        })
    fetch_iddaa_odds(rows)
    merge_toto_json(rows, cyc)
    out = {
        "updated": int(time.time()),
        "hafta": cyc,
        "ad": prog.get("programName") or "",
        "baslangic": prog.get("payinBeginDate") or "",
        "bitis": prog.get("payinEndDate") or "",
        "maclar": rows,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)
    n_id = sum(1 for r in rows if "iddaa" in r["oran"])
    n_fs = sum(1 for r in rows if "bet365" in r["oran"] or "williamhill" in r["oran"])
    print(f"sportoto: {cyc}. hafta ({len(rows)} maç, iddaa: {n_id}, Bet365/WH: {n_fs}) -> {OUT}")


if __name__ == "__main__":
    main()
