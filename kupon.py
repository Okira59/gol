"""iddaa bültenindeki yaklaşan maçlardan otomatik kupon üretir ve eski kuponları sonuçlandırır.

Kuponlar sadece iddaa bültenindeki maçlardan, iddaa oranlarıyla kurulur.
Olasılık modeli: her seçimin marjı arındırılmış oran olasılığı (p0), son 3 ayın maçlarında (Bet365 /
William Hill oranları) aynı p0 aralığındaki seçimlerin gerçekte ne sıklıkla tuttuğuna göre düzeltilir.
- Her 8 saatlik dilimde (TR) bir kez, günün kalan maçlarından her türden en fazla 2 kupon: İY/MS, İY 1.5/2.5 Üst,
  3.5/4.5/5.5 Üst, MS (1-X-2), İY Karşılıklı Gol Var, İY skoru (sadece iddaa oranı), yüksek oranlı (seçim başına 2.40-6.00)
  ve İY + 2. yarı skoru. Bir maç (aynı takımlar) bekleyen kuponların en fazla 2'sinde yer alır,
  iki kupon en fazla 1 ortak maç paylaşır. Ayrıca her türden 4'lü, 5'li ve 6'lı birer kupon
  ve sadece 4.5 / 5.5 Üst'ten 4'lü ve 5'li, İY/MS 1/X, 2/X, 1/2, 2/1'den (sadece iddaa oranı) 4'lü ve 5'li,
  sadece İY skorundan 3'lü ve 4'lü kuponlar (bu üçü %36 kuralından muaf). Tutma olasılığı %36'nın
  (İY + 2. yarı skoru hariç) ve oranı 1.70'in altındaki hiçbir seçim kupona alınmaz. Her türde tutma
  olasılığı en yüksek seçimler kullanılır. iddaa'da olmayan marketler (çoğunlukla İY/MS) aynı maçın Bet365 /
  William Hill oranıyla tamamlanır. Ayrıca 9 İY/MS seçeneğinin her biri ve İY KG Var için en olası maçlar listelenir.
Çıktı: docs/data/kuponlar.json, docs/data/bulten.json (oran arama)
"""
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from collections import Counter
from itertools import combinations
from math import prod, sqrt

from regions import allowed, fs_allowed

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
OUT = os.path.join(BASE, "docs", "data", "kuponlar.json")
TR = timezone(timedelta(hours=3))

SLOT_HOURS = 8         # her 8 saatlik dilimde (TR: 00, 08, 16) bir kez, günün kalan maçlarından kupon hazırlanır
MIN_LEAD = 15 * 60     # maç başlamasına en az 15 dk kalmış olmalı
HIGH_MIN_P = 0.20
MIN_LEG_P = 0.36       # tutma olasılığı bunun altındaki hiçbir maç kupona alınmaz (İY + 2. yarı skoru hariç)
MIN_LEG_ODD = 1.70     # oranı bunun altındaki hiçbir seçim kupona alınmaz
MAX_PER_MATCH = 2     # bir maç (aynı takımlar) bekleyen kuponların en fazla 2'sinde yer alır
MAX_SHARED = 1        # iki bekleyen kupon en fazla 1 ortak maç paylaşır (her kupon farklı bir kombinasyon)
BIG_SIZES = [4, 5, 6]  # her türde ayrıca 4'lü, 5'li ve 6'lı birer kupon
UST45_SIZES = [4, 5]   # 4.5 / 5.5 Üst: ayrı 4'lü ve 5'li kuponlar (bu seçimler %36'ya ulaşmadığı için o kuraldan muaf)
SURPRISE_SIZES = [4, 5]  # İY/MS 1/X, 2/X, 1/2, 2/1: sadece iddaa oranlı, ayrı 4'lü ve 5'li kuponlar (%36 kuralından muaf)
HT_SCORE_SIZES = [3, 4]  # sadece İY skoru: ayrı 3'lü ve 4'lü kuponlar (en olası İY skoru ~%35, %36 kuralından muaf)
OWN_SIZES = {"ust45": UST45_SIZES, "iyms_s": SURPRISE_SIZES, "iyskor": HT_SCORE_SIZES}
# Günde 12 kupon: her türden 2 adet, tutma olasılığı en yüksek seçimlerden.
# Kupon 2-5 maçlık; toplam oran en az MIN_ODD (yüksek oranda HIGH_TOTAL).
# (tür, seçilebilecek marketler, tek seçim oran aralığı, en düşük toplam oran)
MIN_ODD = 5.50
HIGH_TOTAL = 10.0
MIN_LEGS, MAX_LEGS, POOL = 2, 5, 14
DAILY2_MIN_ODD, DAILY2_MAX_ODD = 2.50, 7.00  # Günlük 2 kupon: max 3 maçlık, 2.50-7.00 oran, sadece iddaa
DAILY2_SIZES, DAILY2_COUNT = (2, 3), 2
DAILY34_MIN_ODD, DAILY34_MAX_ODD = 3.00, 4.00  # Günlük 3-4 oran: 1-2 kupon, 1-2-3 maç, MBS uyumlu, sadece iddaa
DAILY34_SIZES, DAILY34_COUNT = (1, 2, 3), 2
SAFE_MIN_ODD, SAFE_MAX_ODD = 2.50, 5.00      # Şeytanın Avukatı: 8 saatte bir 1-2 kupon, 2.50-5.00 oran
SAFE_SIZES, SAFE_COUNT = (2, 3), 2
SAFE_KEYS = {"1", "2", "dc1x", "dc12", "dcx2", "o1.5", "o2.5", "u2.5", "u3.5", "u4.5", "io0.5", "iu1.5", "kgv", "kgy"}
SCORE_SIZES = [4, 5, 6]
DAILY_SET = [
    ("iyms", ["hf" + a + b for a in "102" for b in "102"], (1.30, 4.00), MIN_ODD),
    ("iyust", ["io1.5", "io2.5"], (1.01, 15.0), MIN_ODD),
    ("ust", ["o3.5", "o4.5", "o5.5"], (1.01, 15.0), MIN_ODD),
    ("ust45", ["o4.5", "o5.5"], (1.01, 15.0), MIN_ODD),
    ("iyms_s", ["hf10", "hf20", "hf12", "hf21"], (1.70, 60.0), MIN_ODD),
    ("ms", ["1", "X", "2"], (1.20, 3.00), MIN_ODD),
    ("iykg", ["ikgv"], (1.01, 15.0), MIN_ODD),
    ("iyskor", None, (1.01, 50.0), MIN_ODD),
    ("yuksek", None, (2.40, 6.00), HIGH_TOTAL),
]
KINDS = {k for k, *_ in DAILY_SET} | {"skor", "skor3", "gunluk2", "gunluk34", "guvenli"}
SCORE_KINDS = ("iyskor", "skor", "skor3")
BY_P = {"iykg", "iyskor", "iyms_s"}  # bu türlerde kupon maçları tutma olasılığına göre (yukarıdan aşağı) sıralanır
IYKG = ("ikgv", "ikgy")
SURPRISE = ("hf10", "hf20", "hf12", "hf21")
KEEP_DAYS = 30
SHRINK = 40

LINES = ["0.5", "1.5", "2.5", "3.5", "4.5", "5.5"]
HF = [a + b for a in "102" for b in "102"]


def label(k):
    if k in ("1", "X", "2"):
        return "MS " + k
    if k in ("dc1x", "dc12", "dcx2"):
        return {"dc1x": "ÇŞ 1X", "dc12": "ÇŞ 12", "dcx2": "ÇŞ X2"}[k]
    if k in ("i1", "iX", "i2"):
        return "İY " + k[1:]
    if k == "kgv":
        return "KG Var"
    if k == "kgy":
        return "KG Yok"
    if k in IYKG:
        return "İY KG " + ("Var" if k == "ikgv" else "Yok")
    if k.startswith("ics"):
        return "İY skoru " + k[3:]
    if k.startswith("hf"):
        a, b = (("X" if c == "0" else c) for c in k[2:])
        return f"İY/MS {a}/{b}"
    if k.startswith("io") or k.startswith("iu"):
        return f"İY {k[2:]} {'Üst' if k[1] == 'o' else 'Alt'}"
    return f"{k[1:]} {'Üst' if k[0] == 'o' else 'Alt'}"


def groups():
    yield ("1", "X", "2")
    yield ("i1", "iX", "i2")
    yield ("kgv", "kgy")
    yield IYKG
    for L in LINES:
        yield ("o" + L, "u" + L)
        yield ("io" + L, "iu" + L)
    yield tuple("hf" + x for x in HF)


def fair(odds, idx=0):
    """Marjı arındırılmış olasılıklar. odds: {k: [son, açılış]} veya {k: oran}."""
    out = {}
    for g in groups():
        try:
            vals = [odds[k][idx] if isinstance(odds[k], list) else odds[k] for k in g]
        except KeyError:
            continue
        if any(not v or v <= 1 for v in vals):
            continue
        inv = [1 / v for v in vals]
        s = sum(inv)
        for k, x in zip(g, inv):
            out[k] = x / s
    if "1" in out and "X" in out and "2" in out:
        out["dc1x"] = out["1"] + out["X"]
        out["dc12"] = out["1"] + out["2"]
        out["dcx2"] = out["X"] + out["2"]
    return out


def outcome(k, fh, fa, hh, ha):
    def res(a, b):
        return "1" if a > b else "2" if b > a else "0"
    if fh is None or fa is None:
        return None
    if k in ("1", "X", "2"):
        return res(fh, fa) == {"1": "1", "X": "0", "2": "2"}[k]
    if k == "dc1x":
        return fh >= fa
    if k == "dc12":
        return fh != fa
    if k == "dcx2":
        return fa >= fh
    if k == "kgv":
        return fh > 0 and fa > 0
    if k == "kgy":
        return not (fh > 0 and fa > 0)
    if k[0] in "ou":
        L = float(k[1:])
        return (fh + fa > L) if k[0] == "o" else (fh + fa < L)
    if hh is None or ha is None:
        return None
    if k in ("i1", "iX", "i2"):
        return res(hh, ha) == {"i1": "1", "iX": "0", "i2": "2"}[k]
    if k in IYKG:
        return (hh > 0 and ha > 0) == (k == "ikgv")
    if k.startswith("ics"):
        return f"{hh}-{ha}" == k[3:]
    if k.startswith("io") or k.startswith("iu"):
        L = float(k[2:])
        return (hh + ha > L) if k[1] == "o" else (hh + ha < L)
    if k.startswith("hf"):
        return res(hh, ha) + res(fh, fa) == k[2:]
    return None


def pbin(p):
    return min(19, int(p * 20))


def build_calib(matches, odds_db, until=None):
    """table[k][bin] = [n, isabet, p0 toplamı]"""
    table = {}
    for eid, m in matches.items():
        if until is not None and m["ts"] >= until:
            continue
        if m.get("path") and not fs_allowed(m["path"]):
            continue
        o = odds_db.get(eid)
        if not o:
            continue
        for k, p0 in fair(o).items():
            r = outcome(k, m["fh"], m["fa"], m.get("hh"), m.get("ha"))
            if r is None:
                continue
            c = table.setdefault(k, {}).setdefault(pbin(p0), [0, 0, 0.0])
            c[0] += 1
            c[1] += r
            c[2] += p0
    return table


def estimate(table, k, p0):
    n, h, sp = table.get(k, {}).get(pbin(p0), [0, 0, 0.0])
    p = p0 + (h - sp) / (n + SHRINK)
    return max(0.01, min(0.99, p)), n


def candidates(events, table, t0, t1, lo, hi, min_n, keys=None):
    out = []
    for e in events:
        if not (t0 <= e["ts"] < t1):
            continue
        for k, p0 in (e.get("pf") or fair(e["odds"])).items():
            if k not in e["odds"] or ((k not in keys) if keys is not None else (k in IYKG)):
                continue
            odd = e["odds"][k][0] if isinstance(e["odds"][k], list) else e["odds"][k]
            if not (lo <= odd <= hi):
                continue
            p, n = estimate(table, k, p0)
            if n < min_n:
                continue
            out.append({"id": e["id"], "ts": e["ts"], "lg": e["lg"], "h": e["h"], "a": e["a"],
                        "k": k, "pick": label(k), "odd": odd, "p": round(p, 4), "p0": round(p0, 4),
                        "bk": "Bet365/WH" if k in e.get("ext", ()) else "iddaa", "mix": e.get("mix", {}).get(k, "iddaa"),
                        **({"mbs": int(e["mbs"])} if e.get("mbs") else {})})
    return out


def best_per_match(cands, score):
    best = {}
    for c in cands:
        if c["id"] not in best or score(c) > score(best[c["id"]]):
            best[c["id"]] = c
    return sorted(best.values(), key=score, reverse=True)


class Limits:
    """Tüm bekleyen kuponlar için maç sınırları: maç başına en fazla MAX_PER_MATCH kupon,
    iki kupon arasında en fazla MAX_SHARED ortak maç."""
    def __init__(self):
        self.cnt, self.sets = Counter(), []

    def add(self, ids):
        ids = set(ids)
        self.cnt.update(ids)
        self.sets.append(ids)

    def free(self, mid):
        return self.cnt[mid] < MAX_PER_MATCH

    def ok(self, ids):
        return all(len(ids & s) <= MAX_SHARED for s in self.sets)


def free(cnt, mid):
    return cnt is None or cnt.free(mid)


def fits(cnt, ids):
    return cnt is None or cnt.ok(set(ids))


def take(cnt, legs):
    if cnt is not None:
        cnt.add(l["id"] for l in legs)


def best_coupons(picks, kind, now, min_odd, count=2, used=(), sizes=None, tag="", cnt=None):
    """Toplam oranı >= min_odd olan, tutma olasılığı en yüksek 2-5 maçlık (veya sizes) kuponlar (maçlar çakışmaz).
    cnt (Limits): MAX_PER_MATCH'e ulaşan maç kullanılmaz, başka bir kuponla MAX_SHARED'den fazla ortak maç olmaz."""
    out, used = [], set(used)
    for _ in range(count):
        pool = [x for x in picks if x["id"] not in used and free(cnt, x["id"])][:POOL]
        best = None
        for n in (sizes or range(MIN_LEGS, MAX_LEGS + 1)):
            if n > len(pool):
                continue
            for legs in combinations(pool, n):
                odd = prod(l["odd"] for l in legs)
                if odd < min_odd:
                    continue
                p = prod(l["p"] for l in legs)
                if (best is None or p > best[0]) and fits(cnt, (l["id"] for l in legs)):
                    best = (p, odd, legs)
        if not best:
            break
        p, odd, legs = best
        used |= {l["id"] for l in legs}
        take(cnt, legs)
        order = (lambda l: -l["p"]) if kind in BY_P else (lambda l: l["ts"])
        out.append({"cid": f"{kind}-{now}-{tag}{len(out)}", "kind": kind, "created": now,
                    "legs": sorted(legs, key=order), "odd": round(odd, 2),
                    "p": float(f"{p:.3g}"), "status": "bekliyor"})
    return out


def _norm(name):
    t = unicodedata.normalize("NFKD", name.lower()).encode("ascii", "ignore").decode()
    t = re.sub(r"\(.*?\)|[^a-z0-9 ]", " ", t)
    return " ".join(w for w in t.split() if w not in ("fc", "cf", "cd", "sc", "ac", "fk", "club", "de", "u21", "u23", "u19"))


def _sim(a, b):
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return 0
    if a in b or b in a:
        return 1
    return SequenceMatcher(None, a, b).ratio()


def match(events, others):
    """(iddaa maçı, Flashscore maçı) çiftleri: aynı saat (±15 dk) + benzer takım adları."""
    by_ts = {}
    for x in others:
        by_ts.setdefault(x["ts"] // 900, []).append(x)
    out = []
    for e in events:
        best, bs = None, 0
        for slot in (e["ts"] // 900 - 1, e["ts"] // 900, e["ts"] // 900 + 1):
            for x in by_ts.get(slot, []):
                sh, sa = _sim(e["h"], x["h"]), _sim(e["a"], x["a"])
                sc = sh + sa
                if (sh >= 0.85 or sa >= 0.85 or sc >= 1.3) and sc > bs:
                    best, bs = x, sc
        if best:
            out.append((e, best))
    return out


def mixed_fair(sources):
    """Karma analiz: aynı maçın iddaa, Bet365 ve William Hill oranlarından ayrı ayrı marjı arındırılmış
    olasılıkların ortalaması. sources: [(ad, oranlar)]. Dönüş: ({k: p}, {k: "iddaa+Bet365+William Hill"})."""
    acc = {}
    for name, odds in sources:
        for k, p in fair(odds).items():
            acc.setdefault(k, []).append((name, p))
    return ({k: sum(p for _, p in v) / len(v) for k, v in acc.items()},
            {k: "+".join(n for n, _ in v) for k, v in acc.items()})


def with_ext(events, ext_events):
    """iddaa maçlarına aynı maçın Bet365 / William Hill oranlarını ekler.
    Kupon oranı her zaman iddaa'nındır; sadece iddaa'da olmayan marketler Bet365 / WH oranıyla eklenir.
    Maç Bet365 / William Hill'de de varsa olasılık (pf) üç bahisçinin karma ortalamasıdır, kaynaklar `mix`te."""
    by_iid = {x["iid"]: x for x in ext_events if x.get("iid")}
    out = []
    for e in events:
        x = by_iid.get(e["id"])
        if x:
            ext = {k: v for k, v in x["odds"].items() if k not in e["odds"]}
            ref = {k: v for k, v in x["odds"].items() if k.startswith("ics")}
            books = list((x.get("books") or {"Bet365/WH": x["odds"]}).items())
            pf, mix = mixed_fair([("iddaa", e["odds"])] + books)
            e = dict(e, odds={**e["odds"], **ext}, ext=sorted(ext), ref=ref, pf=pf, mix=mix)
        out.append(e)
    return out


def day_end(now):
    return datetime.fromtimestamp(now, TR).replace(hour=23, minute=59, second=59).timestamp()


def ht_score_legs(events, now, t1):
    """Sadece iddaa '1. Yarı Skoru' bahsi açık maçlar: iddaa seçenekleri arasından Poisson modeline göre
    en olası İY skoru. Bet365 / William Hill İY skor oranı sadece kıyas için (ref) eklenir."""
    import skor as S
    legs = []
    for e in events:
        if not (now + MIN_LEAD <= e["ts"] < t1):
            continue
        opts = {k: (v[0] if isinstance(v, list) else v) for k, v in e["odds"].items() if k.startswith("ics")}
        opts = {k: v for k, v in opts.items() if k not in e.get("ext", ())}
        if not opts:
            continue
        r = S.predict(e["odds"], fp=e.get("pf"))
        if not r:
            continue
        ht, best = r[0]["ht"], None
        for k, odd in opts.items():
            a, b = (int(x) for x in k[3:].split("-"))
            if odd and max(a, b) < ht.shape[0] and (best is None or ht[a, b] > best[0]):
                best = (float(ht[a, b]), k, odd)
        if best:
            q, k, odd = best
            ref = e.get("ref", {}).get(k)
            ref = ref[0] if isinstance(ref, list) else ref
            leg = {"id": e["id"], "ts": e["ts"], "lg": e["lg"], "h": e["h"], "a": e["a"], "k": k,
                   "pick": label(k), "odd": odd, "p": round(q, 4), "p0": round(1 / odd, 4), "bk": "iddaa",
                   "mix": e.get("mix", {}).get("1", "iddaa")}
            if ref:
                leg["ref"] = ref
            legs.append(leg)
    return legs


def daily_set(events, table, now, t1=None, used=None, cnt=None):
    """Bir dilimin kuponları: DAILY_SET'teki her türden en fazla 2 kupon. Bir maç aynı türün
    bekleyen kuponlarında bir kez kullanılır, tüm bekleyen kuponlarda en fazla MAX_PER_MATCH kez;
    tutma olasılığı MIN_LEG_P altındaki maçlar alınmaz."""
    t1 = t1 or day_end(now)
    used = used or {}
    out = []
    for kind, keys, (lo, hi), min_odd in DAILY_SET:
        if kind == "iyskor":
            c = ht_score_legs(events, now, t1)
        else:
            c = candidates(events, table, now + MIN_LEAD, t1, lo, hi, min_n=40, keys=keys)
            if kind == "iyms_s":
                c = [x for x in c if x["bk"] == "iddaa"]
        floor = 0 if kind in OWN_SIZES else max(MIN_LEG_P, HIGH_MIN_P if kind == "yuksek" else 0)
        c = best_per_match([x for x in c if x["p"] >= floor and x["odd"] >= MIN_LEG_ODD], lambda x: x["p"])
        u = used.get(kind, ())
        if kind in OWN_SIZES:
            for n in OWN_SIZES[kind]:
                out += best_coupons(c, kind, now, min_odd, count=2, used=u, sizes=[n], tag=f"b{n}-", cnt=cnt)
            continue
        out += best_coupons(c, kind, now, min_odd, used=u, cnt=cnt)
        for n in BIG_SIZES:
            out += best_coupons(c, kind, now, min_odd, count=1, used=u, sizes=[n], tag=f"b{n}-", cnt=cnt)
    return out


def daily2_coupons(events, table, now, t1=None, count=DAILY2_COUNT, used=()):
    """Her gün en fazla 2 adet, max 3 maçlık (2 veya 3 maç), toplam oranı 2.50-7.00 arasında,
    yalnızca iddaa oranlarından oluşan en yüksek tutma olasılıklı kuponlar (kendi aralarında maç çakışmaz).
    MBS kuralı: 2 maçlık kuponda sadece MBS 1-2 maçları, 3 maçlık kuponda MBS 1-2-3 maçları seçilir;
    MBS 1-2 maçları aday havuzunda öncelikli tutulur."""
    t1 = t1 or day_end(now)
    cands = [x for x in candidates(events, table, now + MIN_LEAD, t1, 1.15, 5.00, min_n=40)
             if x["bk"] == "iddaa" and x["p"] >= MIN_LEG_P]
    by_m = {}
    for x in cands:
        by_m.setdefault(x["id"], []).append(x)
    pool = []
    for xs in by_m.values():
        mo = 0
        for x in sorted(xs, key=lambda c: (-c["p"], -c["odd"])):
            if x["odd"] > mo:
                pool.append(x)
                mo = x["odd"]
    pool.sort(key=lambda c: -c["p"])

    def bucket(xs, a=18, b=18, c=14):
        return ([x for x in xs if x["odd"] < 1.50][:a]
                + [x for x in xs if 1.50 <= x["odd"] < 2.00][:b]
                + [x for x in xs if x["odd"] >= 2.00][:c])

    out, used = [], set(used)
    for _ in range(count):
        avail = [x for x in pool if x["id"] not in used]
        avail2 = [x for x in avail if (x.get("mbs") or 3) <= 2]
        cur2 = bucket(avail2, 22, 22, 18)
        seen3 = set()
        cur3 = []
        for x in bucket(avail2, 10, 10, 8) + bucket(avail, 14, 14, 10):
            key = (x["id"], x["k"])
            if key not in seen3:
                seen3.add(key)
                cur3.append(x)
        best = None
        for n, cur in ((2, cur2), (3, cur3)):
            if n > len(cur):
                continue
            for legs in combinations(cur, n):
                if len({l["id"] for l in legs}) < n:
                    continue
                if any((l.get("mbs") or 3) > n for l in legs):
                    continue
                odd = prod(l["odd"] for l in legs)
                if not (DAILY2_MIN_ODD <= odd <= DAILY2_MAX_ODD):
                    continue
                p = prod(l["p"] for l in legs)
                if best is None or p > best[0]:
                    best = (p, odd, legs)
        if not best:
            break
        p, odd, legs = best
        used |= {l["id"] for l in legs}
        out.append({"cid": f"gunluk2-{now}-{len(out)}", "kind": "gunluk2", "created": now,
                    "legs": sorted(legs, key=lambda l: l["ts"]), "odd": round(odd, 2),
                    "p": float(f"{p:.3g}"), "status": "bekliyor"})
    return out


def daily34_coupons(events, table, now, t1=None, count=DAILY34_COUNT, used=()):
    """Her gün 1-2 adet, 1-2-3 maçlık, toplam oranı 3.00-4.00 arasında, yalnızca iddaa oranlarından
    oluşan en yüksek tutma olasılıklı kuponlar.
    MBS kuralı: 1 maçlıkta sadece MBS 1, 2 maçlıkta MBS 1-2, 3 maçlıkta MBS 1-2-3."""
    horizons = [t1] if t1 else [day_end(now), now + 36 * 3600]
    cands = []
    for lim in horizons:
        cands = [x for x in candidates(events, table, now + MIN_LEAD, lim, 1.15, 4.00, min_n=40)
                 if x["bk"] == "iddaa" and (x["p"] >= MIN_LEG_P or (3.00 <= x["odd"] <= 4.00 and x["p"] >= 0.24))]
        if len({x["id"] for x in cands}) >= 4:
            break
    by_m = {}
    for x in cands:
        by_m.setdefault(x["id"], []).append(x)
    pool = []
    for xs in by_m.values():
        mo = 0
        for x in sorted(xs, key=lambda c: (-c["p"], -c["odd"])):
            if x["odd"] > mo:
                pool.append(x)
                mo = x["odd"]
    pool.sort(key=lambda c: -c["p"])

    def bucket(xs, a=18, b=18, c=18, d=14):
        return ([x for x in xs if x["odd"] < 1.50][:a]
                + [x for x in xs if 1.50 <= x["odd"] < 1.85][:b]
                + [x for x in xs if 1.85 <= x["odd"] < 2.50][:c]
                + [x for x in xs if x["odd"] >= 2.50][:d])

    out, used = [], set(used)
    for _ in range(count):
        avail = [x for x in pool if x["id"] not in used]
        avail1 = [x for x in avail if (x.get("mbs") or 3) == 1 and DAILY34_MIN_ODD <= x["odd"] <= DAILY34_MAX_ODD]
        avail2 = [x for x in avail if (x.get("mbs") or 3) <= 2]
        cur1 = avail1[:20]
        cur2 = bucket(avail2, 16, 20, 20, 16)
        seen3, cur3 = set(), []
        for x in bucket(avail2, 10, 10, 10, 8) + bucket(avail, 12, 12, 10, 8):
            key = (x["id"], x["k"])
            if key not in seen3:
                seen3.add(key)
                cur3.append(x)
        best = None
        for n, cur in ((1, cur1), (2, cur2), (3, cur3)):
            if n > len(cur):
                continue
            for legs in combinations(cur, n):
                if len({l["id"] for l in legs}) < n:
                    continue
                if any((l.get("mbs") or 3) > n for l in legs):
                    continue
                odd = prod(l["odd"] for l in legs)
                if not (DAILY34_MIN_ODD <= odd <= DAILY34_MAX_ODD):
                    continue
                p = prod(l["p"] for l in legs)
                if best is None or p > best[0]:
                    best = (p, odd, legs)
        if not best:
            break
        p, odd, legs = best
        used |= {l["id"] for l in legs}
        out.append({"cid": f"gunluk34-{now}-{len(out)}", "kind": "gunluk34", "created": now,
                    "legs": sorted(legs, key=lambda l: l["ts"]), "odd": round(odd, 2),
                    "p": float(f"{p:.3g}"), "status": "bekliyor"})
    return out


def _da_risk_code(k):
    if k in ("1", "2"):
        return "fav"
    if k.startswith("dc"):
        return "dc"
    if k.startswith("u"):
        return "under"
    if k.startswith("o"):
        return "over"
    if k == "io0.5":
        return "ht_over"
    if k == "iu1.5":
        return "ht_under"
    if k == "kgv":
        return "btts_y"
    return "btts_n"


def safe_candidates(events, table, now, t1=None):
    """Şeytanın avukatı filtresi: sadece iddaa'nın düşük varyanslı marketleri (Çifte Şans dahil),
    yüksek geçmiş örneklem, oran hareketi kontrolü, bahisçi uyumu ve kalibre tutma olasılığı."""
    horizons = [t1] if t1 else [now + 24 * 3600, now + 54 * 3600]
    out = []
    for lim in horizons:
        out = []
        for e in events:
            if not (now + MIN_LEAD <= e["ts"] < lim):
                continue
            fp = e.get("pf") or fair(e["odds"])
            fp_id = fair(e["odds"])
            ext_set = set(e.get("ext", ()))
            for k in SAFE_KEYS:
                if k not in e["odds"] or k in ext_set or k not in fp:
                    continue
                raw = e["odds"][k]
                odd = raw[0] if isinstance(raw, list) else raw
                op = raw[1] if isinstance(raw, list) and len(raw) > 1 else odd
                if not (1.15 <= odd <= 2.30):
                    continue
                p0 = fp[k]
                p, n = estimate(table, k, p0)
                if n < 60:
                    continue
                drift = (odd - op) / op if op else 0.0
                if drift > 0.05:
                    continue  # oran yükselmiş: piyasa bu seçime karşı hareket ediyor -> ele
                se = sqrt(p * (1.0 - p) / (n + SHRINK))
                p_safe = p - 0.65 * se
                mix = e.get("mix", {}).get(k, "iddaa")
                ok_flags, rk_flags = [], [_da_risk_code(k)]
                if "+" in mix:
                    p_id = fp_id.get(k, p0)
                    gap = abs(p_id - p0)
                    if gap > 0.05:
                        p_safe -= gap * 0.8
                        rk_flags.append("book_gap")
                    else:
                        ok_flags.append("multi_book")
                else:
                    p_safe -= 0.01
                    rk_flags.append("single_book")
                if drift <= -0.02:
                    ok_flags.append("steam_ok")
                elif drift > 0.02:
                    p_safe -= 0.02
                    rk_flags.append("drift_up")
                else:
                    ok_flags.append("stable_odd")
                if n >= 200:
                    ok_flags.append("deep_sample")
                p_safe = max(0.01, min(0.95, p_safe))
                if p < 0.52:
                    continue
                leg = {
                    "id": e["id"], "ts": e["ts"], "lg": e["lg"], "h": e["h"], "a": e["a"],
                    "k": k, "pick": label(k), "odd": odd, "p": round(p, 4), "p0": round(p0, 4),
                    "bk": "iddaa", "mix": mix,
                    "da": {"ps": round(p_safe, 4), "n": n, "op": op, "dr": round(drift * 100, 1),
                           "ok": ok_flags, "rk": rk_flags},
                }
                if e.get("mbs"):
                    leg["mbs"] = int(e["mbs"])
                out.append(leg)
        if len({x["id"] for x in out}) >= 12:
            break
    return out


def safe_coupons(events, table, now, slot, count=SAFE_COUNT, used=()):
    """Her 8 saatlik dilimde 1-2 adet, 2 veya 3 maçlık, 2.50-5.00 oran aralığında,
    muhafazakâr alt olasılığı (p_safe) en yüksek = yatma ihtimali en düşük iddaa kuponları."""
    cands = safe_candidates(events, table, now)
    by_m = {}
    for x in cands:
        by_m.setdefault(x["id"], []).append(x)
    pool = []
    for xs in by_m.values():
        mo = 0
        for x in sorted(xs, key=lambda c: (-c["da"]["ps"], -c["odd"])):
            if x["odd"] > mo:
                pool.append(x)
                mo = x["odd"]
    pool.sort(key=lambda c: -c["da"]["ps"])

    def bucket(xs, a=18, b=18, c=18, d=14):
        return ([x for x in xs if x["odd"] < 1.40][:a]
                + [x for x in xs if 1.40 <= x["odd"] < 1.56][:b]
                + [x for x in xs if 1.56 <= x["odd"] < 1.85][:c]
                + [x for x in xs if x["odd"] >= 1.85][:d])

    out, used = [], set(used)
    for _ in range(count):
        avail = [x for x in pool if x["id"] not in used]
        avail2 = [x for x in avail if (x.get("mbs") or 3) <= 2]
        cur2 = bucket(avail2, 16, 18, 22, 16)
        seen3, cur3 = set(), []
        for x in bucket(avail2, 10, 10, 10, 8) + bucket(avail, 12, 12, 10, 8):
            key = (x["id"], x["k"])
            if key not in seen3:
                seen3.add(key)
                cur3.append(x)
        best = None
        for n, cur in ((2, cur2), (3, cur3)):
            if n > len(cur):
                continue
            for legs in combinations(cur, n):
                if len({l["id"] for l in legs}) < n:
                    continue
                if any((l.get("mbs") or 3) > n for l in legs):
                    continue
                odd = prod(l["odd"] for l in legs)
                if not (SAFE_MIN_ODD <= odd <= SAFE_MAX_ODD):
                    continue
                ps = prod(l["da"]["ps"] for l in legs)
                p = prod(l["p"] for l in legs)
                if best is None or ps > best[0]:
                    best = (ps, p, odd, legs)
        if not best:
            break
        ps, p, odd, legs = best
        used |= {l["id"] for l in legs}
        out.append({"cid": f"guvenli-{now}-{len(out)}", "kind": "guvenli", "slot": slot, "created": now,
                    "legs": sorted(legs, key=lambda l: l["ts"]), "odd": round(odd, 2),
                    "p": float(f"{p:.3g}"), "p_safe": round(ps, 4), "status": "bekliyor"})
    return out


def safe_top(events, table, now, per=15):
    """Şeytanın avukatı süzgecinden geçen en yüksek muhafazakâr olasılıklı yaklaşan iddaa maçları."""
    cands = safe_candidates(events, table, now)
    best = best_per_match(cands, lambda x: x["da"]["ps"])
    return best[:per]


def score_legs(events, now, t1):
    """Sadece iddaa'da '1. Yarı/Maç Sonucu Skorları' bahsi açık maçlar: her maç için
    iddaa seçenekleri arasından en olası İY skoru + 2. yarı skoru (MS = İY + 2. yarı)."""
    import skor as S
    legs = []
    for e in events:
        if not (now + MIN_LEAD <= e["ts"] < t1) or not e.get("hs"):
            continue
        r = S.predict(e["odds"], fp=e.get("pf"))
        if not r:
            continue
        ht, sh = r[0]["ht"], r[0]["sh"]
        best = None
        for key, odd in e["hs"].items():
            a, b, c, d = (int(x) for x in key)
            x, y = c - a, d - b
            if x < 0 or y < 0 or max(a, b) >= ht.shape[0] or max(x, y) >= sh.shape[0]:
                continue
            q = float(ht[a, b] * sh[x, y])
            if best is None or q > best[0]:
                best = (q, a, b, x, y, c, d, odd)
        if not best:
            continue
        q, a, b, x, y, c, d, odd = best
        legs.append({"id": e["id"], "ts": e["ts"], "lg": e["lg"], "h": e["h"], "a": e["a"], "k": "sk",
                     "ht": f"{a}-{b}", "sh": f"{x}-{y}", "ft": f"{c}-{d}", "p_ht": round(float(ht[a, b]), 4),
                     "p_sh": round(float(sh[x, y]), 4), "p": round(q, 5), "odd": odd})
    legs.sort(key=lambda l: -l["p"])
    return legs


def pick_legs(legs, n, mine, cnt):
    """En olası n maç: MAX_PER_MATCH'e ulaşanlar alınmaz, bu türde henüz kullanılmayanlar önce;
    başka bir kuponla MAX_SHARED'den fazla ortak maç olmaz."""
    ok = [l for l in legs if free(cnt, l["id"])]
    part = []
    for l in sorted(ok, key=lambda l: l["id"] in mine):  # sıralama kararlı: olasılık sırası korunur
        if len(part) < n and fits(cnt, [x["id"] for x in part] + [l["id"]]):
            part.append(l)
    if len(part) == n:
        mine.update(l["id"] for l in part)
        take(cnt, part)
        return part
    return None


def score_coupons(events, now, t1=None, used=(), cnt=None):
    """İY + 2. yarı skor kuponları: 4, 5 ve 6 maçlık, en olası maçlardan (mümkünse maçlar çakışmaz).
    Oran = iddaa '1. Yarı/Maç Sonucu Skorları' oranlarının çarpımı."""
    legs = [l for l in score_legs(events, now, t1 or day_end(now)) if l["id"] not in used]
    out, mine = [], set()
    for n in SCORE_SIZES:
        part = pick_legs(legs, n, mine, cnt)
        if not part:
            break
        p = prod(l["p"] for l in part)
        out.append({"cid": f"skor-{now}-{len(out)}", "kind": "skor", "created": now,
                    "legs": sorted(part, key=lambda l: l["ts"]), "odd": round(prod(l["odd"] for l in part), 2),
                    "p": float(f"{p:.3g}"), "status": "bekliyor"})
    return out


def skor3_coupons(events, now, t1=None, used=(), cnt=None):
    """İY / 2. yarı / MS skoru kuponları (model): her maç için en olası MS skoru ve onu oluşturan en olası
    İY + 2. yarı ayrımı. 4, 5 ve 6 maçlık; MS skoru olasılığı en yüksek maçlardan (maçlar çakışmaz).
    iddaa'da MS / 2. yarı skoru bahsi olmadığı için oran yerine Bet365 / William Hill MS skor oranı sadece bilgi."""
    import skor as S
    t1 = t1 or day_end(now)
    legs = []
    for e in events:
        if not (now + MIN_LEAD <= e["ts"] < t1) or e["id"] in used:
            continue
        r = S.predict(e["odds"], fp=e.get("pf"))
        if not r:
            continue
        b = S.best_score(r[0])
        leg = {"id": e["id"], "ts": e["ts"], "lg": e["lg"], "h": e["h"], "a": e["a"], "k": "sk3",
               "ht": b["ht"], "sh": b["sh"], "ft": b["ft"], "p_ht": b["p_ht"], "p_sh": b["p_sh"], "p_ft": b["p_ft"]}
        o = e["odds"].get("cs" + b["ft"])
        o = o[0] if isinstance(o, list) else o
        if o:
            leg["ref"] = o
        legs.append(leg)
    legs.sort(key=lambda l: -l["p_ft"])
    out, mine = [], set()
    for n in SCORE_SIZES:
        part = pick_legs(legs, n, mine, cnt)
        if not part:
            break
        c = {"cid": f"skor3-{now}-{len(out)}", "kind": "skor3", "created": now,
             "legs": sorted(part, key=lambda l: l["ts"]), "status": "bekliyor"}
        for k in ("ht", "sh", "ft"):
            c["p_" + k] = float(f"{prod(l['p_' + k] for l in part):.3g}")
        c["p"] = c["p_ft"]
        if all("ref" in l for l in part):
            c["ref"] = round(prod(l["ref"] for l in part), 2)
        out.append(c)
    return out


def settle_skor3(cp, results):
    """Her maçın İY, 2. yarı ve MS skoru ayrı ayrı; kuponun üç parçası (İY skorları, 2. yarı skorları,
    MS skorları) ayrı sonuçlanır. Parçalardan biri tutarsa kupon 'kazandı' sayılır."""
    for l in cp["legs"]:
        m = results.get(l["id"])
        if "r_ft" in l or not m or "fh" not in m or m.get("hh") is None:
            continue
        fh, fa, hh, ha = m["fh"], m["fa"], m["hh"], m["ha"]
        l["r_ht"] = f"{hh}-{ha}" == l["ht"]
        l["r_sh"] = f"{fh - hh}-{fa - ha}" == l["sh"]
        l["r_ft"] = f"{fh}-{fa}" == l["ft"]
        l["score"] = f"{hh}-{ha} / {fh}-{fa}"
    old = time.time() - max(l["ts"] for l in cp["legs"]) > 4 * 86400
    parts = {}
    for k in ("ht", "sh", "ft"):
        rs = [l.get("r_" + k) for l in cp["legs"]]
        parts[k] = "kaybetti" if False in rs else "kazandı" if all(rs) else "sonuçsuz" if old else "bekliyor"
    cp["parts"] = parts
    v = set(parts.values())
    cp["status"] = ("kazandı" if "kazandı" in v else "bekliyor" if "bekliyor" in v
                    else "kaybetti" if v == {"kaybetti"} else "sonuçsuz")


def score_rec(kind, l):
    """Skor kuponundaki sonuçlanmış bir maçın tahminleri: [bölüm, tahmin, olasılık, tuttu]."""
    if kind == "iyskor":
        if "r" not in l:
            return None
        parts = [["İY skoru", l["k"][3:], l["p"], l["r"]]]
    elif kind == "skor":
        if "r_ht" not in l:
            return None
        parts = [["İY skoru", l["ht"], l["p_ht"], l["r_ht"]], ["2. yarı skoru", l["sh"], l["p_sh"], l["r_sh"]]]
        if "r_ft" in l:
            parts.append(["İY / MS skoru", f"{l['ht']} / {l['ft']}", l["p"], l["r_ht"] and l["r_ft"]])
    else:
        if "r_ft" not in l:
            return None
        parts = [["İY skoru", l["ht"], l["p_ht"], l["r_ht"]], ["2. yarı skoru", l["sh"], l["p_sh"], l["r_sh"]],
                 ["MS skoru", l["ft"], l["p_ft"], l["r_ft"]]]
    rec = {"kind": kind, "id": l["id"], "ts": l["ts"], "lg": l["lg"], "h": l["h"], "a": l["a"],
           "score": l.get("score"), "parts": parts}
    if l.get("odd"):
        rec["odd"] = l["odd"]
    return rec


def score_track(state, coupons, now):
    """Skor kuponlarındaki maçların sonuçları (kupon yatsa da saklanır): tutan maçları analiz için."""
    hist = {f"{h['kind']}|{h['id']}": h for h in state.get("skor_hist", [])}
    for c in coupons:
        if c["kind"] not in SCORE_KINDS:
            continue
        for l in c["legs"]:
            key = f"{c['kind']}|{l['id']}"
            if key not in hist:
                rec = score_rec(c["kind"], l)
                if rec:
                    hist[key] = rec
    state["skor_hist"] = sorted((h for h in hist.values() if h["ts"] >= now - KEEP_DAYS * 86400),
                                key=lambda h: -h["ts"])


def surprise_track(state, coupons, results, now):
    """Kuponlardaki İY/MS sürpriz (1/X, 2/X, 1/2, 2/1) seçimlerinin sonuçları (kupon yatsa da saklanır)."""
    hist = {f"{h['id']}|{h['k']}": h for h in state.get("surpriz_hist", [])}
    for c in coupons:
        for l in c["legs"]:
            if l.get("k") in SURPRISE:
                hist.setdefault(f"{l['id']}|{l['k']}", {k: l[k] for k in ("id", "ts", "lg", "h", "a", "k", "pick", "odd", "p", "bk") if k in l})
    for h in hist.values():
        m = results.get(h["id"])
        if "r" not in h and m and "fh" in m and m.get("hh") is not None:
            h["r"] = bool(outcome(h["k"], m["fh"], m["fa"], m["hh"], m["ha"]))
            h["score"] = f"{m['hh']}-{m['ha']} / {m['fh']}-{m['fa']}"
    state["surpriz_hist"] = sorted((h for h in hist.values() if h["ts"] >= now - KEEP_DAYS * 86400),
                                   key=lambda h: -h["ts"])


def iykg_track(state, top, results, now):
    """İY KG Var listesinde verilen maçların geçmişi (ilk listelendiği oran / olasılık) ve sonuçları."""
    hist = {h["id"]: h for h in state.get("iykg_hist", [])}
    for l in top:
        if l["id"] not in hist:
            hist[l["id"]] = {k: l[k] for k in ("id", "ts", "lg", "h", "a", "odd", "p", "bk")}
    for h in hist.values():
        m = results.get(h["id"])
        if "r" not in h and m and "fh" in m and m.get("hh") is not None:
            h["r"] = m["hh"] > 0 and m["ha"] > 0
            h["score"] = f"{m['hh']}-{m['ha']} / {m['fh']}-{m['fa']}"
    state["iykg_hist"] = sorted((h for h in hist.values() if h["ts"] >= now - KEEP_DAYS * 86400),
                                key=lambda h: -h["ts"])


def odds_history(iddaa, now):
    """Tutan Oranlar sekmesi için: son KEEP_DAYS gündeki sonuçlanmış iddaa maçları, son iddaa oranları ve
    her seçimin tutup tutmadığı. [ts, lig, ev, dep, "İY", "MS", [[anahtar, oran, tuttu], ...]]"""
    rows, keys = [], set()
    for e in sorted(iddaa.values(), key=lambda x: -x["ts"]):
        if "fh" not in e or e.get("hh") is None or e["ts"] < now - KEEP_DAYS * 86400:
            continue
        o = []
        for k, v in e.get("odds", {}).items():
            odd = v[0] if isinstance(v, list) else v
            r = outcome(k, e["fh"], e["fa"], e["hh"], e["ha"])
            if odd and r is not None:
                o.append([k, odd, int(r)])
                keys.add(k)
        if o:
            rows.append([e["ts"], e["lg"], e["h"], e["a"], f"{e['hh']}-{e['ha']}", f"{e['fh']}-{e['fa']}", o])
    return {"updated": now, "labels": {k: label(k) for k in sorted(keys)}, "matches": rows}


def bulletin(events, table, now):
    """Oran arama için bülten: önümüzdeki 36 saatteki iddaa maçları ve tüm oranları."""
    out = []
    for e in sorted(events, key=lambda x: x["ts"]):
        if not (now < e["ts"] < now + 36 * 3600):
            continue
        fp = e.get("pf") or fair(e["odds"])
        o = []
        for g in groups():
            for k in g:
                if k not in e["odds"]:
                    continue
                v = e["odds"][k]
                odd = v[0] if isinstance(v, list) else v
                if not odd:
                    continue
                p = estimate(table, k, fp[k])[0] if k in fp else None
                o.append([label(k), odd, round(p, 3) if p else None, 1 if k in e.get("ext", ()) else 0,
                          e.get("mix", {}).get(k, "iddaa")])
        out.append({"id": e["id"], "ts": e["ts"], "lg": e["lg"], "h": e["h"], "a": e["a"], "o": o})
    return {"updated": now, "matches": out}


def hf_only(events):
    return [dict(e, odds={k: v for k, v in e["odds"].items() if k.startswith("hf")}) for e in events]


def iyms_top(events, table, now, per=3):
    """Her İY/MS seçeneği için önümüzdeki 36 saatte tutma olasılığı en yüksek maçlar."""
    c = candidates(hf_only(events), table, now + MIN_LEAD, now + 36 * 3600, 1.01, 1000, min_n=20)
    out = {}
    for k in ("hf" + x for x in HF):
        out[label(k)] = sorted((x for x in c if x["k"] == k), key=lambda x: -x["p"])[:per]
    return out


def iykg_top(events, table, now, per=10):
    """İY KG Var: önümüzdeki 36 saatte tutma olasılığı en yüksek maçlar (yukarıdan aşağı)."""
    c = candidates(events, table, now + MIN_LEAD, now + 36 * 3600, 1.01, 1000, min_n=20, keys=["ikgv"])
    return sorted(c, key=lambda x: -x["p"])[:per]


def settle(coupons, results):
    for cp in coupons:
        if cp["kind"] == "skor3":
            if cp["status"] == "bekliyor":
                settle_skor3(cp, results)
            continue
        sk = cp["kind"] == "skor"
        old_sk = sk and any("ft" in l for l in cp["legs"])
        if cp["status"] != "bekliyor" and not (old_sk and "ms" not in cp):
            continue
        done = True
        for l in cp["legs"]:
            if "r" in l:
                continue
            m = results.get(l["id"])
            if not m or "fh" not in m:
                done = False
                continue
            if sk:
                if m.get("hh") is None:
                    done = False
                    continue
                fh, fa, hh, ha = m["fh"], m["fa"], m["hh"], m["ha"]
                l["r_ht"] = f"{hh}-{ha}" == l["ht"]
                l["r_sh"] = f"{fh - hh}-{fa - ha}" == l["sh"]
                if "ft" in l:
                    l["r_ft"] = f"{fh}-{fa}" == l["ft"]
                l["r"] = l["r_ht"] and l["r_sh"]
                l["score"] = f"{hh}-{ha} / {fh}-{fa}"
                continue
            r = outcome(l["k"], m["fh"], m["fa"], m.get("hh"), m.get("ha"))
            if r is None:
                done = False
                continue
            l["r"] = bool(r)
            l["score"] = f"{m.get('hh')}-{m.get('ha')} / {m['fh']}-{m['fa']}"
        if any(l.get("r") is False for l in cp["legs"]):
            cp["status"] = "kaybetti"
        elif done and all(l.get("r") for l in cp["legs"]):
            cp["status"] = "kazandı"
        elif cp["legs"] and time.time() - max(l["ts"] for l in cp["legs"]) > 4 * 86400:
            cp["status"] = "sonuçsuz"
        if old_sk:
            if any(l.get("r_ft") is False for l in cp["legs"]):
                cp["ms"] = "kaybetti"
            elif all(l.get("r_ft") for l in cp["legs"]):
                cp["ms"] = "kazandı"
            elif time.time() - max(l["ts"] for l in cp["legs"]) > 4 * 86400:
                cp["ms"] = "sonuçsuz"


def load(name):
    p = os.path.join(DATA, name)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {}


def main():
    force = "--force" in sys.argv
    now = int(time.time())
    state = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            state = json.load(f)
    coupons = state.get("coupons", [])
    iddaa = load("iddaa.json")
    results = {**load("fs_matches.json"), **iddaa}
    settle(coupons, results)
    score_track(state, coupons, now)
    surprise_track(state, coupons, results, now)
    # sonuçlananlardan sadece tutan kuponlar saklanır
    coupons = [c for c in coupons if c["status"] in ("bekliyor", "kazandı")]

    table = build_calib(load("fs_matches.json"), load("fs_odds.json"))
    # sadece iddaa maçları; iddaa'da olmayan marketler (çoğunlukla İY/MS) aynı maçın Bet365 / William Hill oranından
    # sadece Avrupa / Amerika / Avustralya liglerinin iddaa maçları (Asya ve Afrika yok)
    events = with_ext([e for e in iddaa.values() if "fh" not in e and e.get("odds") and allowed(e["lg"])],
                      [e for e in load("fs_upcoming.json").values() if e.get("odds")])
    # eski türlerin bekleyen kuponları kaldırılır
    coupons = [c for c in coupons if c["kind"] in KINDS or c["status"] != "bekliyor"]
    # Asya / Afrika maçı içeren bekleyen kuponlar iptal
    coupons = [c for c in coupons if c["status"] != "bekliyor" or all(allowed(l["lg"]) for l in c["legs"])]
    made = []
    t = datetime.fromtimestamp(now, TR)
    slot = f"{t.date().isoformat()}-{t.hour // SLOT_HOURS}"
    if force or state.get("last_slot") != slot:
        used, cnt = {}, Limits()
        for c in coupons:
            if c["status"] == "bekliyor" and c["kind"] not in ("gunluk2", "gunluk34", "guvenli"):
                used.setdefault(c["kind"], set()).update(l["id"] for l in c["legs"])
                cnt.add(l["id"] for l in c["legs"])
        made = daily_set(events, table, now, used=used, cnt=cnt)
        made += score_coupons(events, now, used=used.get("skor", set()), cnt=cnt)
        made += skor3_coupons(events, now, used=used.get("skor3", set()), cnt=cnt)
        state["last_slot"] = slot
    today_str = t.date().isoformat()
    g2_info = state.get("gunluk2_day") or {}
    done_today = 0 if (force or g2_info.get("day") != today_str) else g2_info.get("n", 0)
    if done_today < DAILY2_COUNT:
        used_g2 = {l["id"] for c in coupons if c["kind"] == "gunluk2" and c["status"] == "bekliyor" for l in c["legs"]}
        made_g2 = daily2_coupons(events, table, now, count=DAILY2_COUNT - done_today, used=used_g2)
        made += made_g2
        state["gunluk2_day"] = {"day": today_str, "n": done_today + len(made_g2)}
    g34_info = state.get("gunluk34_day") or {}
    done34 = 0 if (force or g34_info.get("day") != today_str) else g34_info.get("n", 0)
    if done34 < DAILY34_COUNT:
        used_g34 = {l["id"] for c in coupons if c["kind"] == "gunluk34" and c["status"] == "bekliyor" for l in c["legs"]}
        made_g34 = daily34_coupons(events, table, now, count=DAILY34_COUNT - done34, used=used_g34)
        made += made_g34
        state["gunluk34_day"] = {"day": today_str, "n": done34 + len(made_g34)}
    if force or state.get("guvenli_slot") != slot:
        used_sf = {l["id"] for c in coupons if c["kind"] == "guvenli" and c["status"] == "bekliyor" for l in c["legs"]}
        made_sf = safe_coupons(events, table, now, slot, count=SAFE_COUNT, used=used_sf)
        made += made_sf
        if made_sf:
            state["guvenli_slot"] = slot
    state["guvenli_top"] = safe_top(events, table, now)
    state["iyms_top"] = iyms_top(events, table, now)
    state["iykg_top"] = iykg_top(events, table, now)
    iykg_track(state, state["iykg_top"], results, now)
    coupons += made

    cutoff = now - KEEP_DAYS * 86400
    coupons = [c for c in coupons if c["created"] >= cutoff]
    state.update({"updated": now, "coupons": coupons})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        head = {k: v for k, v in state.items() if k != "coupons"}
        f.write(json.dumps(head, ensure_ascii=False, separators=(",", ":"))[:-1] + ',"coupons":[\n')
        f.write(",\n".join(json.dumps(c, ensure_ascii=False, separators=(",", ":")) for c in coupons))
        f.write("\n]}\n")
    with open(os.path.join(os.path.dirname(OUT), "bulten.json"), "w", encoding="utf-8") as f:
        json.dump(bulletin(events, table, now), f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(os.path.dirname(OUT), "oranlar.json"), "w", encoding="utf-8") as f:
        json.dump(odds_history(iddaa, now), f, ensure_ascii=False, separators=(",", ":"))
    print(f"kupon: {len(made)} yeni kupon, toplam {len(coupons)}")


if __name__ == "__main__":
    main()
