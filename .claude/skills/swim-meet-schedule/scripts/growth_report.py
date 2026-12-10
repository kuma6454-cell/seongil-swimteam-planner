#!/usr/bin/env python3
"""Growth report for one swimmer over every meet in the KSF results system:
for each event, how times and ranks moved meet by meet.

Usage:
  python3 growth_report.py NAME TEAM OUT_DIR [--schedule schedule.json]

Uses the same data source as swimmer_report.py (result.sports.or.kr/SW).
Writes OUT_DIR/<NAME>_성장리포트.{json,html,pdf} and one PNG per page.
"""
import argparse
import re
import json
import sys
from datetime import date
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from swimmer_report import (BASE, esc, event_key, fetch_history, find_player, fmt,  # noqa: E402
                            md, secs, to_pdf_png)

NAVY = "#17406f"


def disp(t):
    t = re.sub(r"^00:", "", t)
    return re.sub(r"^0(\d:)", r"\1", t)


def short_meet(m):
    for k in ["광양만배", "회장배", "꿈나무 전국", "교보생명컵", "광주", "김천", "MBC", "소년체전", "전국체"]:
        if k in m:
            return {"꿈나무 전국": "꿈나무"}.get(k, k)
    return m[:8]


def build(rows):
    rows = [r for r in rows if secs(r["time"])]
    for r in rows:
        r["sec"] = secs(r["time"])
    rows.sort(key=lambda r: (r["date"], r["round"] != "예선"))
    meets_order = []
    for r in rows:
        if r["meet"] not in meets_order:
            meets_order.append(r["meet"])
    events = {}
    for r in rows:
        events.setdefault(r["event"], []).append(r)
    multi_year = len({r["date"][:4] for r in rows}) > 1
    out = []
    for ev in sorted(events, key=event_key):
        rs = events[ev]
        steps = []
        for m in meets_order:
            mr = [r for r in rs if r["meet"] == m]
            if not mr:
                continue
            pre = next((r for r in mr if r["round"] == "예선"), None)
            fin = next((r for r in mr if r["round"] == "결승"), None)
            best = min(mr, key=lambda r: r["sec"])
            d0 = min(r["date"] for r in mr)
            steps.append({"meet": m, "short": short_meet(m) + (f" '{d0[2:4]}" if multi_year else ""), "date": d0,
                          "division": mr[0]["division"],
                          "best": best, "pre": pre, "fin": fin,
                          "pre_to_fin": (fin["sec"] - pre["sec"]) if pre and fin else None})
        pb = None
        for s in steps:
            s["delta_prev"] = s["best"]["sec"] - steps[steps.index(s) - 1]["best"]["sec"] if steps.index(s) else None
            s["delta_first"] = s["best"]["sec"] - steps[0]["best"]["sec"]
            s["is_pb"] = pb is None or s["best"]["sec"] < pb - 1e-9
            pb = s["best"]["sec"] if pb is None else min(pb, s["best"]["sec"])
        first, last = steps[0], steps[-1]
        best = min(steps, key=lambda s: s["best"]["sec"])
        days = (date.fromisoformat(best["date"]) - date.fromisoformat(first["date"])).days
        gain = first["best"]["sec"] - best["best"]["sec"]
        out.append({
            "event": ev, "steps": steps, "races": len(rs), "first": first, "last": last, "pb": best,
            "gain": gain, "gain_pct": gain / first["best"]["sec"] * 100,
            "per_month": gain / (days / 30.4) if days > 0 else None,
            "pb_count": sum(1 for s in steps[1:] if s["is_pb"]),
            "last_vs_pb": last["best"]["sec"] - best["best"]["sec"],
        })
    return rows, meets_order, out


def sign(x, unit="초"):
    if x is None:
        return "–"
    if abs(x) < 0.005:
        return "±0.00"
    return f"{'−' if x < 0 else '+'}{abs(x):.2f}{unit}"


def chart(e):
    st = e["steps"]
    if len(st) < 2:
        return ""
    W, H, L, R, T, B = 330, 150, 46, 16, 22, 34
    xs = list(range(len(st)))
    ys = [s["best"]["sec"] for s in st]
    lo, hi = min(ys), max(ys)
    pad = max((hi - lo) * 0.18, 0.25)
    lo, hi = lo - pad, hi + pad
    X = lambda i: L + i / (len(st) - 1) * (W - L - R)
    Y = lambda y: T + (y - lo) / (hi - lo) * (H - T - B)
    g = ""
    for v in (min(ys), max(ys)):
        g += (f'<line x1="{L}" x2="{W - R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#e3e8ee"/>'
              f'<text x="{L - 6}" y="{Y(v) + 3:.1f}" text-anchor="end" class="ax">{fmt(v)}</text>')
    path = " ".join(f"{'M' if i == 0 else 'L'}{X(i):.1f},{Y(y):.1f}" for i, y in zip(xs, ys))
    marks = ""
    for i, s in enumerate(st):
        x, y = X(i), Y(s["best"]["sec"])
        pbm = s["best"]["sec"] == e["pb"]["best"]["sec"]
        marks += (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{5 if pbm else 4}" fill="{NAVY if pbm else "#fff"}" '
                  f'stroke="{NAVY}" stroke-width="2"/>')
        marks += f'<text x="{x:.1f}" y="{H - 18}" text-anchor="middle" class="ax">{esc(s["short"])}</text>'
        marks += f'<text x="{x:.1f}" y="{H - 7}" text-anchor="middle" class="ax2">{md(s["date"])}</text>'
        if s["delta_prev"] is not None:
            above = y - 9 if y > T + 14 else y + 16
            marks += f'<text x="{x:.1f}" y="{above:.1f}" text-anchor="middle" class="dl">{sign(s["delta_prev"], "")}</text>'
    return (f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{esc(e["event"])} 대회별 최고기록">'
            f'{g}<path d="{path}" fill="none" stroke="{NAVY}" stroke-width="2" stroke-linejoin="round"/>{marks}</svg>')


def observations(evs):
    obs = []
    multi = [e for e in evs if len(e["steps"]) > 1]
    if multi:
        top = max(multi, key=lambda e: e["gain"])
        obs.append(f'가장 크게 성장한 종목은 <b>{esc(top["event"])}</b>: 첫 대회 {disp(top["first"]["best"]["time"])} → '
                   f'최고 {disp(top["pb"]["best"]["time"])} ({sign(-top["gain"])}, {top["gain_pct"]:.1f}%).')
        for e in multi:
            if e["last_vs_pb"] > 0.005:
                obs.append(f'<b>{esc(e["event"])}</b>는 {e["pb"]["short"]}({md(e["pb"]["date"])})의 {disp(e["pb"]["best"]["time"])} 이후 '
                           f'최근 대회 최고가 {disp(e["last"]["best"]["time"])}로 {sign(e["last_vs_pb"])} — 정체 구간.')
        pf = sorted([(e["event"], s) for e in multi for s in e["steps"] if s["pre_to_fin"] is not None], key=lambda x: x[1]["date"])
        if pf:
            better = [x for x in pf if x[1]["pre_to_fin"] < -0.005]
            obs.append(f'예선→결승 기록 변화: 결승 {len(pf)}번 중 {len(better)}번 예선보다 빨라짐'
                       + (f' (최근 {pf[-1][1]["short"]} {esc(pf[-1][0])} {sign(pf[-1][1]["pre_to_fin"])})' if pf else "") + '.')
    f50 = next((e for e in evs if e["event"] == "자유형50m"), None)
    b50 = next((e for e in evs if e["event"] == "접영50m"), None)
    if f50 and b50:
        d = b50["pb"]["best"]["sec"] - f50["pb"]["best"]["sec"]
        obs.append(f'접영 50m 최고({disp(b50["pb"]["best"]["time"])})가 자유형 50m 최고({disp(f50["pb"]["best"]["time"])})와 '
                   f'{abs(d):.2f}초 차이로 거의 같음 — 접영이 상대적 강점.')
    f100 = next((e for e in evs if e["event"] == "자유형100m"), None)
    if f50 and f100:
        drop = f100["pb"]["best"]["sec"] - 2 * f50["pb"]["best"]["sec"]
        obs.append(f'자유형 100m 최고({disp(f100["pb"]["best"]["time"])})는 50m 최고의 2배보다 {drop:.2f}초 느림 — 후반 50m 유지력이 성장 포인트.')
    divs = []
    for e in evs:
        for st in e["steps"]:
            if st["division"] not in divs:
                divs.append(st["division"])
    if len(divs) > 1:
        obs.append(f'출전 종별이 {" → ".join(esc(d) for d in divs)}로 바뀜 — 종별이 다른 대회 사이의 순위는 직접 비교하기 어렵고, 기록(초)으로 비교.')
    singles = [e for e in evs if len(e["steps"]) == 1]
    if singles:
        obs.append("1개 대회만 출전한 종목(" + ", ".join(esc(e["event"]) for e in singles)
                   + ")은 비교 대상이 없어 기준 기록으로만 표시.")
    return obs


def render(name, info, team, rows, meets_order, evs, upcoming, meet_label):
    multi = [e for e in evs if len(e["steps"]) > 1]
    singles = [e for e in evs if len(e["steps"]) == 1]
    span = f'{md(rows[0]["date"])} – {md(rows[-1]["date"])}'
    tiles = [(len(meets_order), "출전 대회"), (len(rows), "경기"), (len(evs), "출전 종목"),
             (sum(e["pb_count"] for e in evs), "기록 경신 횟수")]
    tiles_html = "".join(f'<div class="tile"><div class="k">{v}</div><div class="l">{l}</div></div>' for v, l in tiles)

    summ = "".join(
        f'<tr><td class="nw strong">{esc(e["event"])}</td><td class="c">{len(e["steps"])}</td>'
        f'<td class="c t">{disp(e["first"]["best"]["time"])}<span class="sub">{e["first"]["short"]} {md(e["first"]["date"])}</span></td>'
        f'<td class="c t">{disp(e["last"]["best"]["time"])}<span class="sub">{e["last"]["short"]} {md(e["last"]["date"])}</span></td>'
        f'<td class="c t pbc">{disp(e["pb"]["best"]["time"])}<span class="sub">{e["pb"]["short"]} {md(e["pb"]["date"])}</span></td>'
        f'<td class="c t strong">{sign(-e["gain"]) if len(e["steps"]) > 1 else "기준"}</td>'
        f'<td class="c t">{format(e["gain_pct"], ".1f") + "%" if len(e["steps"]) > 1 else "–"}</td>'
        f'<td class="c t">{(sign(-e["per_month"]) + "/월") if e["per_month"] else "–"}</td></tr>'
        for e in evs)

    cards = []
    for e in multi:
        trs = ""
        for s in e["steps"]:
            pre, fin = s["pre"], s["fin"]
            trs += (f'<tr><td class="nw">{md(s["date"])}</td><td class="nw">{esc(s["short"])}</td>'
                    f'<td class="c t">{disp(pre["time"]) + " (" + pre["rank"] + "위)" if pre else "–"}</td>'
                    f'<td class="c t">{disp(fin["time"]) + " (" + fin["rank"] + "위)" if fin else "–"}</td>'
                    f'<td class="c t nw">{sign(s["pre_to_fin"])}</td>'
                    f'<td class="c t{" pbc" if s["best"]["sec"] == e["pb"]["best"]["sec"] else ""}">{disp(s["best"]["time"])}</td>'
                    f'<td class="c t nw">{sign(s["delta_prev"])}</td>'
                    f'<td class="c">{"★" if s["is_pb"] and s["delta_prev"] is not None else ""}</td></tr>')
        cards.append(f"""<section class="ev"><div class="evh"><h3>{esc(e["event"])}</h3>
<div class="g"><span class="gl">첫 대회 대비</span> <span class="gv">{sign(-e["gain"])}</span>
<span class="sub">{disp(e["first"]["best"]["time"])} → {disp(e["pb"]["best"]["time"])} · {e["gain_pct"]:.1f}% · 기록 경신 {e["pb_count"]}회</span></div></div>
<div class="evb"><div class="chart">{chart(e)}<div class="cap">대회별 최고기록 · 위로 갈수록 빠름 · 숫자는 직전 대회 대비 · ● 최고</div></div>
<div class="evt"><table><thead><tr><th>날짜</th><th>대회</th><th>예선(순위)</th><th>결승(순위)</th><th class="nw">예→결</th><th class="nw">대회 최고</th><th class="nw">직전 대비</th><th class="nw">경신</th></tr></thead>
<tbody>{trs}</tbody></table></div></div></section>""")

    single_html = ""
    if singles:
        single_html = ('<h3 class="oth">기준 기록 (1개 대회 출전 종목)</h3><table><thead><tr><th>종목</th><th>날짜</th><th>대회</th>'
                       '<th>경기구분</th><th>기록</th><th class="nw">순위</th></tr></thead><tbody>' + "".join(
                           f'<tr><td class="nw strong">{esc(e["event"])}</td><td class="nw">{md(e["pb"]["date"])}</td>'
                           f'<td>{esc(e["pb"]["meet"])}</td><td class="c nw">{e["pb"]["best"]["round_raw"]}</td>'
                           f'<td class="c t pbc">{disp(e["pb"]["best"]["time"])}</td><td class="c">{e["pb"]["best"]["rank"]}</td></tr>'
                           for e in singles) + '</tbody></table>')

    # meet timeline: what each meet added
    tl = ""
    for m in meets_order:
        mr = [r for r in rows if r["meet"] == m]
        evn = []
        for e in evs:
            s = next((s for s in e["steps"] if s["meet"] == m), None)
            if not s:
                continue
            tag = ("첫 기록" if s["delta_prev"] is None else ("★ 경신 " + sign(s["delta_prev"]) if s["is_pb"] else sign(s["delta_prev"])))
            evn.append(f'{esc(e["event"])} {disp(s["best"]["time"])} <span class="tg">{tag}</span>')
        d0, d1 = min(r["date"] for r in mr), max(r["date"] for r in mr)
        tl += (f'<tr><td class="nw">{d0[:4]}. {md(d0)}{"–" + md(d1) if d1 != d0 else ""}</td><td>{esc(m)}</td>'
               f'<td class="c">{len(mr)}</td><td>{"<br>".join(evn)}</td></tr>')

    up = ""
    if upcoming:
        by = {e["event"]: e for e in evs}
        trs = ""
        for u in upcoming:
            e = by.get(u["stroke"])
            heat = f'{u["overall_heat"]}/{u["total_heats"]}조' if u.get("combined") else f'{u["heat"]}/{u["n_heats"]}조'
            trs += (f'<tr><td class="nw">{u["date_label"]}</td><td class="nw strong">{esc(u["stroke"])}</td>'
                    f'<td class="c">{heat} · {u["lane"]}레인</td>'
                    f'<td class="c t pbc">{disp(e["pb"]["best"]["time"]) if e else "-"}</td>'
                    f'<td class="c t">{disp(e["last"]["best"]["time"]) if e else "-"}<span class="sub">{e["last"]["short"] if e else ""}</span></td>'
                    f'<td class="sm">{"최고기록 경신이면 " + str(e["pb_count"] + 1) + "번째 경신" if e else "첫 출전 종목 — 첫 공식 기록"}</td></tr>')
        up = (f'<h2>5. {esc(meet_label)} 체크포인트</h2><table><thead><tr><th>날짜</th><th>종목</th><th>조·레인</th>'
              f'<th>현재 최고</th><th>직전 대회 최고</th><th>비고</th></tr></thead><tbody>{trs}</tbody></table>')

    obs = "".join(f"<li>{o}</li>" for o in observations(evs))
    today = date.today()
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>{esc(name)} 성장 리포트</title>
<style>
@page {{ size:A4; margin:12mm 12mm; }}
* {{ box-sizing:border-box; }}
body {{ font-family:'NanumSquare','NanumGothic',sans-serif; color:#1b2430; font-size:9.6pt; margin:0; }}
h1 {{ font-size:20pt; margin:0 0 3px; letter-spacing:-.5px; }}
.meta {{ color:#5b6675; font-size:9.6pt; }}
h2 {{ font-size:13pt; margin:14px 0 7px; padding-left:8px; border-left:4px solid {NAVY}; }}
h3 {{ font-size:12pt; margin:0; color:{NAVY}; }}
.tiles {{ display:flex; gap:8px; margin:10px 0 2px; }}
.tile {{ flex:1; border:1px solid #dfe5ec; border-radius:6px; padding:7px 10px; }}
.tile .k {{ font-size:18pt; font-weight:800; color:{NAVY}; }} .tile .l {{ font-size:8.8pt; color:#5b6675; }}
table {{ width:100%; border-collapse:collapse; }}
th {{ background:{NAVY}; color:#fff; font-size:8.5pt; padding:4px 4px; font-weight:700; }}
td {{ border-bottom:1px solid #e3e8ee; padding:3px 4px; font-size:8.8pt; vertical-align:middle; }}
tbody tr:nth-child(even) td {{ background:#f4f7fb; }}
.c {{ text-align:center; }} .t {{ font-variant-numeric:tabular-nums; }} .nw {{ white-space:nowrap; }}
.strong {{ font-weight:800; }} .pbc {{ font-weight:800; color:{NAVY}; }} .sm {{ font-size:8.2pt; color:#5b6675; }}
.sub {{ display:block; font-size:7.8pt; color:#6b7684; font-weight:400; }}
.ev {{ border:1px solid #dfe5ec; border-radius:6px; padding:9px 11px; margin-bottom:9px; break-inside:avoid; }}
.evh {{ display:flex; justify-content:space-between; align-items:baseline; margin-bottom:5px; }}
.g {{ text-align:right; }} .g .sub {{ display:inline; margin-left:4px; }}
.gl {{ font-size:8.3pt; color:#5b6675; }} .gv {{ font-size:15pt; font-weight:800; color:{NAVY}; }}
.evb {{ display:flex; gap:10px; align-items:flex-start; }}
.chart {{ width:36%; flex:none; }} .evt {{ flex:1; }}
.cap {{ font-size:7.5pt; color:#6b7684; text-align:center; }}
svg .ax {{ font-size:9px; fill:#5b6675; font-family:'NanumGothic',sans-serif; }}
svg .ax2 {{ font-size:8px; fill:#8a94a1; font-family:'NanumGothic',sans-serif; }}
svg .dl {{ font-size:9.5px; fill:#1b2430; font-weight:700; font-family:'NanumGothic',sans-serif; }}
.oth {{ font-size:11pt; margin:4px 0 4px; }}
.tg {{ font-size:7.8pt; color:#5b6675; }}
ul.obs {{ margin:0; padding-left:16px; line-height:1.6; }}
.p2 {{ break-before:page; }}
.notes {{ margin-top:10px; font-size:8.2pt; color:#5b6675; line-height:1.5; }}
</style></head><body>
<h1>{esc(name)} · 종목별 성장 리포트</h1>
<div class="meta">{esc(team)} · {esc(info.get("성별", ""))} · {esc(info.get("출생년도", ""))} · 기간 {rows[0]["date"].replace("-", ".")} – {rows[-1]["date"].replace("-", ".")} · 자료: 대한체육회 경기결과 시스템(수영) · {today.year}.{today.month:02d}.{today.day:02d} 조회</div>
<div class="tiles">{tiles_html}</div>
<h2>1. 종목별 성장 요약</h2>
<table><thead><tr><th>종목</th><th>대회</th><th>첫 대회</th><th>최근 대회</th><th>최고 기록</th><th>단축</th><th>단축률</th><th>월평균</th></tr></thead><tbody>{summ}</tbody></table>
<h2>2. 종목별 대회 흐름</h2>
{''.join(cards)}
<section>{single_html}
<h2>3. 대회별 성장 타임라인</h2>
<table><thead><tr><th>기간</th><th>대회</th><th>경기</th><th>종목별 대회 최고 (직전 대회 대비)</th></tr></thead><tbody>{tl}</tbody></table>
<h2>4. 성장 분석</h2><ul class="obs">{obs}</ul>
{up}
<div class="notes">· 기록·순위는 대한체육회 경기결과 시스템의 선수 대회참가이력을 그대로 옮겼습니다. 이 시스템에 있는 모든 대회를 반영했고, 시스템에 없는 시·구 대회는 빠져 있습니다.<br>
· '대회 최고'는 한 대회의 예선·결승 중 빠른 기록, '단축'은 첫 대회 최고 대비 전체 최고, '월평균'은 첫 대회부터 최고기록 대회까지의 기간으로 나눈 값입니다. 예선 순위는 예선 전체 순위입니다.<br>
· 성장 분석은 기록에서 읽히는 경향이며, 코칭 판단은 지도자와 함께 확인하세요.</div></section>
</body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name"); ap.add_argument("team"); ap.add_argument("out")
    ap.add_argument("--schedule"); ap.add_argument("--meet", default="")
    a = ap.parse_args()
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (team growth report)"
    s.get(f"{BASE}/INF001.do", timeout=30)
    idno, _ = find_player(s, a.name, a.team)
    info, raw = fetch_history(s, idno, a.name)
    rows, meets_order, evs = build(raw)
    if not rows:
        sys.exit("기록 없음")
    upcoming, label = [], a.meet
    if a.schedule:
        sched = json.loads(Path(a.schedule).read_text())
        label = label or sched["roster"]["meet"]
        for r in sched["rows"]:
            if r.get("name") == a.name and not r.get("missing"):
                d = date.fromisoformat(sched["roster"]["days"][r["day"]])
                upcoming.append({**r, "date_label": f'{d.month}/{d.day}({"월화수목금토일"[d.weekday()]})'})
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    stem = out / f"{a.name}_성장리포트"
    Path(f"{stem}.json").write_text(json.dumps({"name": a.name, "idNo": idno, "info": info, "events": evs},
                                               ensure_ascii=False, indent=2, default=str))
    Path(f"{stem}.html").write_text(render(a.name, info, rows[-1]["team"], rows, meets_order, evs, upcoming, label))
    to_pdf_png(f"{stem}.html", f"{stem}.pdf")
    for e in evs:
        print(e["event"], len(e["steps"]), "meets", e["first"]["best"]["time"], "->", e["pb"]["best"]["time"],
              "gain", round(e["gain"], 2), "pb_count", e["pb_count"])
    for o in observations(evs):
        print("-", o)


if __name__ == "__main__":
    main()
