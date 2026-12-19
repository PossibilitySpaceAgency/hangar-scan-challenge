"""Engineering trade studies: screen, score and stress-test hardware choices.

Method (NASA/SP-2016-6105 Rev 2 § 6.8 Decision Analysis; INCOSE SE Handbook, Decision Management):
1. Screen every alternative on mandatory requirements (Kepner-Tregoe "musts"). An alternative that
   fails one is shown but not scored.
2. Score the survivors per criterion on 0-10. Measured quantities use ratio scaling (the best
   survivor gets 10, the others in proportion: v/best for higher-is-better, best/v for lower), which
   does not blow small gaps up to 0-vs-10 the way min-max scaling does. Rubric criteria (unit "0-10")
   are their own score.
3. Weighted sum per weight set; the winner is compared with the recorded pick.
4. Sensitivity: for each criterion, the weight range (in the set's own points, others fixed) over
   which the winner holds, and who wins past each end. The total is linear in one weight, so the
   break-even points are exact.
5. Uncertainty: with the winner's values at the bad end of their lo/hi range and a rival's at the
   good end, does the winner still win?

Inputs: config/trades.toml (curated, every number with a grade and source), the catalogue (prices)
and the assembly's BOM (group subtotals). Output: `hsc.trades/1`, written by tools/trade.py for the
UI. Truth-free: everything here is design evidence, nothing is read at test time.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from .assembly import load_assembly
from .bom import build_bom
from .products import Product, form_price, load_catalog

SCHEMA = "hsc.trades/1"
SOURCE = Path(__file__).resolve().parents[3] / "config" / "trades.toml"
HARD_GRADES = {"measured", "vendor", "list", "distributor", "published", "spec"}
"""Grades that count as evidence in the confidence figure; derived, estimate and judgment don't."""


class TradeError(ValueError):
    pass


def _price(
    ids: list[str], qty: float, catalog: dict[str, Product], lines: dict[str, Any]
) -> dict[str, Any]:
    """Sum the point/low/high prices of catalogue products, falling back to the assembly line price."""
    pt = lo = hi = 0.0
    tiers, srcs = set(), []
    for pid in ids:
        p = catalog.get(pid)
        if p is None:
            raise TradeError(f"unknown catalogue product {pid!r}")
        price, _ = form_price(p.entry.get("price"), pid)
        if price is None and pid in lines:
            price = lines[pid]
        if price is None:
            raise TradeError(f"{pid}: no price in the catalogue or the assembly")
        pt, lo, hi = pt + price.point * qty, lo + price.low * qty, hi + price.high * qty
        tiers.add(price.confidence)
        srcs.append(
            f"{p.label} ${price.point:,.0f} ({price.basis}{', x' + str(int(qty)) if qty != 1 else ''})"
        )
    soft = tiers & {"placeholder", "market", "unverified"}
    return {
        "v": pt,
        "lo": lo,
        "hi": hi,
        "grade": "estimate" if soft else "list",
        "src": "; ".join(srcs),
    }


def _cost(
    spec: dict[str, Any], catalog: dict[str, Product], lines: dict[str, Any], groups: dict[str, Any]
) -> dict[str, Any]:
    if "price_of" not in spec:
        return dict(spec)
    out = _price(list(spec["price_of"]), float(spec.get("qty", 1)), catalog, lines)
    extra = []
    if "plus_group" in spec:
        g = groups[spec["plus_group"]["group"]]
        k = float(spec["plus_group"].get("share", 1.0))
        s = g["subtotal_usd"]
        out["v"] += s["point"] * k
        out["lo"] += s["low"] * k
        out["hi"] += s["high"] * k
        extra.append(
            f"{'half of ' if k == 0.5 else ''}BOM group {g['title']} ${s['point'] * k:,.0f}"
        )
        out["grade"] = (
            "estimate"
            if any(line.get("price", {}).get("confidence") == "placeholder" for line in g["lines"])
            else out["grade"]
        )
    if "add" in spec:
        a = spec["add"]
        out["v"] += a["v"]
        out["lo"] += a.get("lo", a["v"])
        out["hi"] += a.get("hi", a["v"])
        extra.append(f"{a['src']} ${a['v']:,.0f}")
        out["grade"] = "estimate"
    out["src"] = "; ".join([out["src"], *extra])
    return out


def _score(v: float | None, best: float | None, crit: dict[str, Any]) -> float:
    if v is None:
        return 0.0
    if crit["unit"] == "0-10":
        return float(v)
    if not best:
        return 10.0
    return 10.0 * (v / best if crit["better"] == "higher" else best / v)


def _scores(
    values: dict[str, dict[str, Any]], crits: dict[str, dict[str, Any]], alts: list[str]
) -> dict[str, dict[str, float]]:
    """Per alternative, per criterion score 0-10 (ratio scaling against the best survivor)."""
    out: dict[str, dict[str, float]] = {a: {} for a in alts}
    for cid, c in crits.items():
        vs = [values[a][cid].get("v") for a in alts if values[a][cid].get("v") is not None]
        best = (max(vs) if c["better"] == "higher" else min(vs)) if vs else None
        for a in alts:
            out[a][cid] = round(_score(values[a][cid].get("v"), best, c), 4)
    return out


def _totals(scores: dict[str, dict[str, float]], w: dict[str, float]) -> dict[str, float]:
    tw = sum(w.values()) or 1.0
    return {a: sum(w[c] * s[c] for c in w) / tw for a, s in scores.items()}


def _sensitivity(
    scores: dict[str, dict[str, float]], w: dict[str, float], winner: str
) -> list[dict[str, Any]]:
    """For each criterion, the weight range (others fixed) over which `winner` keeps first place."""
    out = []
    for c, wc in w.items():
        rest = {a: sum(w[k] * s[k] for k in w if k != c) for a, s in scores.items()}
        lo, hi, lo_to, hi_to = 0.0, float("inf"), None, None
        for a in scores:
            if a == winner:
                continue
            # winner holds while t * d + r >= 0, with t the criterion's weight
            d = scores[winner][c] - scores[a][c]
            r = rest[winner] - rest[a]
            if d > 0:
                t = -r / d
                if t > lo:
                    lo, lo_to = t, a
            elif d < 0:
                t = r / -d
                if t < hi:
                    hi, hi_to = t, a
            elif r < 0:
                lo, hi = (
                    float("inf"),
                    -1.0,
                )  # never wins on this axis (cannot happen for the winner)
        out.append(
            {
                "criterion": c,
                "weight": wc,
                "holds_from": round(max(lo, 0.0), 2),
                "below_wins": lo_to if lo > 0 else None,
                "holds_to": None if hi == float("inf") else round(hi, 2),
                "above_wins": hi_to,
            }
        )
    return out


def _uncertainty(
    values: dict[str, dict[str, Any]],
    crits: dict[str, dict[str, Any]],
    alts: list[str],
    w: dict[str, float],
    winner: str,
) -> dict[str, Any]:
    """Winner at the bad end of every lo/hi range, one rival at a time at the good end."""

    def end(val: dict[str, Any], c: dict[str, Any], *, good: bool) -> dict[str, Any]:
        if val.get("v") is None:
            return val
        hi_good = c["better"] == "higher"
        pick = "hi" if hi_good == good else "lo"
        return {**val, "v": val.get(pick, val["v"])}

    for a in alts:
        if a == winner:
            continue
        vv = {x: dict(values[x]) for x in alts}
        for cid, c in crits.items():
            vv[winner][cid] = end(values[winner][cid], c, good=False)
            vv[a][cid] = end(values[a][cid], c, good=True)
        t = _totals(_scores(vv, crits, alts), w)
        if t[a] > t[winner]:
            return {"robust": False, "flips_to": a, "margin": round(t[a] - t[winner], 3)}
    return {"robust": True, "flips_to": None, "margin": None}


def _alt(
    tr: dict[str, Any],
    a: dict[str, Any],
    crits: dict[str, dict[str, Any]],
    ctx: tuple[dict[str, Product], dict[str, Any], dict[str, Any]],
) -> dict[str, Any]:
    """One alternative: resolved values (prices from the catalogue/BOM) and its must screen."""
    catalog, prices, groups = ctx
    where = f"{tr['id']}/{a['id']}"
    vals = {}
    for cid in crits:
        if cid not in a:
            raise TradeError(f"{where}: no value for {cid}")
        vals[cid] = _cost(a[cid], catalog, prices, groups) if cid == "cost" else dict(a[cid])
        if not vals[cid].get("grade") or not (vals[cid].get("src") or vals[cid].get("why")):
            raise TradeError(f"{where}/{cid}: every value needs a grade and a src or why")
    screen = {}
    for m in tr.get("must", []):
        text = a.get("musts", {}).get(m["id"])
        if text is None:
            raise TradeError(f"{where}: must {m['id']!r} not answered")
        screen[m["id"]] = {"text": text, "pass": not text.lower().startswith("fail")}
    unknown = [p for p in a.get("products", []) if p not in catalog]
    if unknown:
        raise TradeError(f"{where}: unknown products {unknown}")
    return {k: a[k] for k in ("id", "label") if k in a} | {
        "products": [
            {"id": p, "label": catalog[p].label, "status": catalog[p].entry.get("status", "")}
            for p in a.get("products", [])
        ],
        "feasible": all(s["pass"] for s in screen.values()),
        "musts": screen,
        "values": vals,
    }


def _result(
    tr: dict[str, Any],
    values: dict[str, dict[str, Any]],
    crits: dict[str, dict[str, Any]],
    feasible: list[str],
    ws: dict[str, Any],
) -> dict[str, Any]:
    """Totals, rank, sensitivity and uncertainty under one weight set."""
    sc = _scores(values, crits, feasible)
    w = {c: float(ws.get(c, 0)) for c in crits}
    tot = _totals(sc, w)
    rank = sorted(feasible, key=lambda x: -tot[x])
    win = rank[0]
    tw = sum(w.values()) or 1.0
    hard = sum(w[c] * sc[win][c] for c in w if values[win][c].get("grade") in HARD_GRADES)
    return {
        "totals": {k: round(v, 3) for k, v in tot.items()},
        "rank": rank,
        "winner": win,
        "agrees": win == tr["pick"],
        "sensitivity": _sensitivity(sc, w, win),
        "uncertainty": _uncertainty(values, crits, feasible, w, win),
        "evidence_share": round(hard / tw / (tot[win] or 1.0), 3),
    }


def _trade(
    tr: dict[str, Any], criteria: dict[str, Any], weights: dict[str, Any], ctx: tuple
) -> dict[str, Any]:
    crits = {}
    for cid in tr["criteria"]:
        if cid not in criteria:
            raise TradeError(f"{tr['id']}: unknown criterion {cid!r}")
        crits[cid] = {"id": cid, **criteria[cid], **tr.get("override", {}).get(cid, {})}
    alts = [_alt(tr, a, crits, ctx) for a in tr["alt"]]
    values = {a["id"]: a["values"] for a in alts}
    feasible = [a["id"] for a in alts if a["feasible"]]
    if tr["pick"] not in values:
        raise TradeError(f"{tr['id']}: pick {tr['pick']!r} is not an alternative")
    if not feasible:
        raise TradeError(f"{tr['id']}: every alternative fails a must")
    sc = _scores(values, crits, feasible)
    for a in alts:
        a["scores"] = sc.get(a["id"])
    keep = ("id", "title", "question", "decision", "case", "pick", "note")
    return {k: tr[k] for k in keep if k in tr} | {
        "criteria": list(crits.values()),
        "musts": tr.get("must", []),
        "alts": alts,
        "results": {sid: _result(tr, values, crits, feasible, ws) for sid, ws in weights.items()},
    }


def evaluate(
    src: dict[str, Any],
    catalog: dict[str, Product],
    bom: dict[str, Any],
    asm_prices: dict[str, Any],
) -> dict[str, Any]:
    ctx = (catalog, asm_prices, {g["id"]: g for g in bom["groups"]})
    return {
        "schema": SCHEMA,
        "method": "NASA/SP-2016-6105 Rev 2 § 6.8 Decision Analysis and INCOSE SE Handbook Decision Management: Kepner-Tregoe musts, weighted-sum matrix with ratio scaling, one-at-a-time weight sensitivity, lo/hi uncertainty check.",
        "assembly": bom.get("assembly"),
        "weights": src["weights"],
        "trades": [_trade(tr, src["criteria"], src["weights"], ctx) for tr in src["trade"]],
    }


def build(path: Path = SOURCE) -> dict[str, Any]:
    src = tomllib.loads(path.read_text())
    catalog = load_catalog()
    asm = load_assembly(src["assembly"], catalog)
    prices = {ln.ref: ln.price for ln in asm.lines if ln.price is not None and ln.ref}
    return evaluate(src, catalog, build_bom(asm), prices)
