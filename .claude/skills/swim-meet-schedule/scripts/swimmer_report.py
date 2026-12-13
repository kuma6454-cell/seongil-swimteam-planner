#!/usr/bin/env python3
"""Season results report for one swimmer, from the KSF results system
(result.sports.or.kr/SW, 통합검색 → 선수 기록확인).

Usage:
  python3 swimmer_report.py NAME TEAM YEAR OUT_DIR [--schedule schedule.json] [--meet "2026 MBC배"]

  NAME      선수 이름 (예: 손세담)
  TEAM      소속 일부 (예: 서울성일초) — 동명이인 구분용
  YEAR      시즌 (예: 2026)
  --schedule  swim_schedule.py가 만든 schedule.json. 있으면 다가오는 대회
              출전 종목과 시즌 최고기록을 나란히 보여준다.

Writes OUT_DIR/<NAME>_<YEAR>_기록리포트.{json,html,pdf} and one PNG per page.
Needs network access to result.sports.or.kr.
"""
import argparse
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://result.sports.or.kr/SW"
CLASS_CD = " ('D2', 'E2', 'F2') "
FULLWIDTH = str.maketrans("０１２３４５６７８９", "0123456789")
STROKE_ORDER = ["자유형", "배영", "평영", "접영", "개인혼영"]


def find_player(s, name, team):
    r = s.post(f"{BASE}/INF500_1.do", data={
        "searchKeyword": name, "classCd": CLASS_CD, "pclassCd": "SW", "pageIndex": 1})
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    hits = []
    for a in soup.find_all(attrs={"onclick": re.compile(r"fnPlayerHistory")}) + \
            soup.find_all("a", href=re.compile(r"fnPlayerHistory")):
        src = a.get("onclick") or a.get("href")
        m = re.search(r"fnPlayerHistory\(\W*(\d+)", src)
        row = a.find_parent("tr") or a.find_parent("li") or a.parent
        text = " ".join(row.get_text(" ").split()) if row else ""
        if m and name in text:
            hits.append((m.group(1), text))
    for idno, text in hits:
        if team in text:
            return idno, text
    if len(hits) == 1:
        return hits[0]
    raise SystemExit(f"선수를 특정할 수 없음: {name} / {team} → {hits}")


def fetch_history(s, idno, name):
    r = s.post(f"{BASE}/INF503.do", data={
        "idNo": idno, "searchKeyword": name, "classCd": CLASS_CD,
        "pclassCd": "SW", "pageIndex": 1})
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    info = {}
    basic = soup.find("caption", string="기본정보")
    if basic:
        cells = [c.get_text(strip=True) for c in basic.find_parent("table").find_all(["th", "td"])]
        info = dict(zip(cells[0::2], cells[1::2]))
    table = soup.find("caption", string="대회참가이력").find_parent("table")
    rows, meet, last_date = [], None, None
    for tr in table.find("tbody").find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) == 1:
            meet = tds[0].get_text(strip=True)
            continue
        if len(tds) < 7:
            continue
        v = [td.get_text(strip=True) for td in tds]
        last_date = v[0] or last_date
        rnd = v[2].translate(FULLWIDTH)
        m = re.match(r"(예선|결승|타임레이스)?\D*(\d*)", rnd)
        rows.append({
            "meet": meet, "date": (last_date or "").replace(".", "-"), "event": v[1],
            "round": "결승" if "결승" in rnd else ("예선" if "예선" in rnd else rnd),
            "heat": m.group(2) if m else "", "round_raw": rnd,
            "division": v[3], "team": v[4], "time": v[5], "rank": v[6]})
    return info, rows


def secs(t):
    m = re.match(r"(?:(\d+):)?(\d+(?:\.\d+)?)$", t.strip())
    if not m:
        return None
    return int(m.group(1) or 0) * 60 + float(m.group(2))


def fmt(sec):
    m, s = divmod(sec, 60)
    return f"{int(m)}:{s:05.2f}" if m else f"{s:.2f}"


def event_key(ev):
    stroke = re.sub(r"\d+m", "", ev)
    dist = int(re.search(r"(\d+)m", ev).group(1))
    return (STROKE_ORDER.index(stroke) if stroke in STROKE_ORDER else 9, dist)


def analyse(rows, year):
    season = [r for r in rows if r["date"].startswith(str(year))]
    for r in season:
        r["sec"] = secs(r["time"])
    blank = [r for r in season if not r["sec"] and r["round"] == "예선"]
    rows = [r for r in season if r["sec"]]
    rows.sort(key=lambda r: (r["date"], r["round"] != "예선"))
    events = {}
    for r in rows:
        events.setdefault(r["event"], []).append(r)
    summary = []
    for ev in sorted(events, key=event_key):
        rs = events[ev]
        best = min(rs, key=lambda r: r["sec"])
        first = rs[0]
        # best per meet, in date order, for the trend line
        per_meet = {}
        for r in rs:
            k = r["meet"]
            if k not in per_meet or r["sec"] < per_meet[k]["sec"]:
                per_meet[k] = r
        trend = sorted(per_meet.values(), key=lambda r: r["date"])
        finals = [r for r in rs if r["round"] == "결승"]
        best_final = min(finals, key=lambda r: int(r["rank"]) if r["rank"].isdigit() else 99) if finals else None
        summary.append({
            "event": ev, "races": len(rs), "meets": len(per_meet),
            "best": best, "first": trend[0], "latest": trend[-1], "trend": trend,
            "gain": trend[0]["sec"] - best["sec"],
            "finals": len(finals), "best_final": best_final})
    meets = []
    for r in sorted(rows + blank, key=lambda r: (r["meet"], r["date"])):
        if not meets or meets[-1]["meet"] != r["meet"]:
            meets.append({"meet": r["meet"], "start": r["date"], "rows": []})
        meets[-1]["rows"].append(r)
    for m in meets:
        m["end"] = max(r["date"] for r in m["rows"])
        m["start"] = min(r["date"] for r in m["rows"])
    meets.sort(key=lambda m: m["start"])
    return rows, summary, meets


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def md(d):
    y, m, dd = d.split("-")
    return f"{int(m)}/{int(dd)}"


def spark(ev):
    """Small single-series SVG: best time per meet over the season.
    Lower is faster, so the y axis is inverted (faster = higher)."""
    pts = ev["trend"]
    W, H, L, R, T, B = 300, 132, 44, 14, 16, 30
    if len(pts) < 2:
        return ""
    xs = [date.fromisoformat(p["date"]).toordinal() for p in pts]
    ys = [p["sec"] for p in pts]
    x0, x1 = min(xs), max(xs)
    lo, hi = min(ys), max(ys)
    pad = max((hi - lo) * 0.15, 0.2)
    lo, hi = lo - pad, hi + pad
    X = lambda x: L + (x - x0) / (x1 - x0 or 1) * (W - L - R)
    Y = lambda y: T + (y - lo) / (hi - lo) * (H - T - B)   # small time → top
    path = " ".join(f"{'M' if i == 0 else 'L'}{X(x):.1f},{Y(y):.1f}" for i, (x, y) in enumerate(zip(xs, ys)))
    grid = ""
    for g in (lo + pad, hi - pad):
        grid += (f'<line x1="{L}" x2="{W - R}" y1="{Y(g):.1f}" y2="{Y(g):.1f}" stroke="#e3e8ee" stroke-width="1"/>'
                 f'<text x="{L - 6}" y="{Y(g) + 3:.1f}" text-anchor="end" class="ax">{fmt(g)}</text>')
    dots, labels = "", ""
    best_sec = ev["best"]["sec"]
    last_lx = -99
    for p, x, y in zip(pts, xs, ys):
        is_best = abs(y - best_sec) < 1e-9
        dots += (f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{5 if is_best else 4}" '
                 f'fill="{"#17406f" if is_best else "#fff"}" stroke="#17406f" stroke-width="2"/>')
        if X(x) - last_lx >= 30 or p is pts[-1]:
            labels += f'<text x="{X(x):.1f}" y="{H - 10}" text-anchor="middle" class="ax">{md(p["date"])}</text>'
            last_lx = X(x)
    pb = ev["best"]
    bx, by = X(date.fromisoformat(pb["date"]).toordinal()), Y(pb["sec"])
    anchor = "end" if bx > W * 0.7 else "start"
    dx = -8 if anchor == "end" else 8
    labels += f'<text x="{bx + dx:.1f}" y="{by - 7:.1f}" text-anchor="{anchor}" class="pb">최고 {pb["time"]}</text>'
    return (f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" '
            f'aria-label="{esc(ev["event"])} 대회별 최고기록 추이">{grid}'
            f'<path d="{path}" fill="none" stroke="#17406f" stroke-width="2" stroke-linejoin="round"/>'
            f'{dots}{labels}</svg>')


def render(info, name, team_full, year, rows, summary, meets, upcoming, meet_label, src_url):
    best_by_ev = {e["event"]: e for e in summary}
    tiles = "".join(
        f'<div class="tile"><div class="k">{v}</div><div class="l">{l}</div></div>'
        for v, l in [(len(meets), "출전 대회"), (len(rows), "경기 수"), (len(summary), "출전 종목"),
                     (sum(1 for r in rows if r["round"] == "결승"), "결승 진출")])

    # 1. 종목별
    ev_cards = []
    singles = [e for e in summary if e["meets"] == 1 and e["races"] == 1]
    for e in summary:
        if e in singles:
            continue
        b = e["best"]
        gain = (f'시즌 첫 대회 대비 <b>{e["gain"]:.2f}초</b> 단축' if e["meets"] > 1 and e["gain"] > 0.005
                else ("시즌 1개 대회 출전" if e["meets"] == 1 else "시즌 첫 대회 기록이 최고"))
        bf = e["best_final"]
        fin = f'결승 최고 {bf["rank"]}위 ({esc(bf["meet"])})' if bf else "결승 진출 없음"
        trs = "".join(
            f'<tr><td class="nw">{md(r["date"])}</td><td>{esc(r["meet"])}</td>'
            f'<td class="c nw">{r["round"]}{(" " + r["heat"] + "조") if r["heat"] else ""}</td>'
            f'<td class="c t{" pbc" if abs(r["sec"] - b["sec"]) < 1e-9 else ""}">{r["time"]}</td>'
            f'<td class="c">{r["rank"]}</td></tr>'
            for r in rows if r["event"] == e["event"])
        ev_cards.append(f"""<section class="ev"><div class="evh"><h3>{esc(e["event"])}</h3>
<div class="pbbox"><span class="pbl">시즌 최고</span> <span class="pbv">{b["time"]}</span>
<span class="sub">{md(b["date"])} {esc(b["meet"])} {b["round"]}</span></div></div>
<div class="evb"><div class="chart">{spark(e) or '<div class="one">기록 1개 대회 — 추이 없음</div>'}
<div class="cap">대회별 최고기록 추이 · 위로 갈수록 빠름 · ● 시즌 최고</div></div>
<div class="evt"><p class="gain">{gain} · {fin} · {e["races"]}경기</p>
<table><thead><tr><th>날짜</th><th>대회</th><th>경기</th><th>기록</th><th class="nw">순위</th></tr></thead><tbody>{trs}</tbody></table></div></div></section>""")

    single_html = ""
    if singles:
        single_html = ('<h3 class="oth">기타 종목 (시즌 1경기)</h3><table><thead><tr><th>종목</th><th>날짜</th><th>대회</th>'
                       '<th>경기구분</th><th>기록</th><th class="nw">순위</th></tr></thead><tbody>' + "".join(
            f'<tr><td class="nw strong">{esc(e["event"])}</td><td class="nw">{md(e["best"]["date"])}</td>'
            f'<td>{esc(e["best"]["meet"])}</td><td class="c nw">{e["best"]["round_raw"]}</td>'
            f'<td class="c t pbc">{e["best"]["time"]}</td><td class="c">{e["best"]["rank"]}</td></tr>' for e in singles)
            + '</tbody></table>')

    # 2. 대회별
    meet_rows = []
    for m in meets:
        span = md(m["start"]) if m["start"] == m["end"] else f'{md(m["start"])}–{md(m["end"])}'
        body = "".join(
            f'<tr><td class="nw">{md(r["date"])}</td><td class="nw">{esc(r["event"])}</td>'
            f'<td class="c nw">{r["round_raw"]}</td>'
            + (f'<td class="c t{" pbc" if abs(r["sec"] - best_by_ev[r["event"]]["best"]["sec"]) < 1e-9 else ""}">{r["time"]}</td>'
               f'<td class="c">{r["rank"]}</td></tr>' if r["sec"] else
               '<td class="c sm" colspan="2">기록 없음 (결과 미게시·기권 등)</td></tr>')
            for r in sorted(m["rows"], key=lambda r: (r["date"], r["round"] != "예선")))
        meet_rows.append(f'<section class="meet"><h3>{esc(m["meet"])}<span class="span">{span}</span></h3>'
                         f'<table><thead><tr><th>날짜</th><th>종목</th><th>경기구분</th><th>기록</th><th>순위</th></tr></thead>'
                         f'<tbody>{body}</tbody></table></section>')

    up_html = ""
    if upcoming:
        trs = []
        for u in upcoming:
            e = best_by_ev.get(u["stroke"])
            heat = (f'{u["overall_heat"]}/{u["total_heats"]}조' if u.get("combined") else f'{u["heat"]}/{u["n_heats"]}조')
            trs.append(
                f'<tr><td class="nw">{u["date_label"]}</td><td class="nw">{esc(u["stroke"])}</td>'
                f'<td class="c">{heat}</td><td class="c big">{u["lane"]}</td>'
                f'<td class="c t">{u["call"]} / {u["swim"]}</td>'
                f'<td class="c t strong">{e["best"]["time"] if e else "-"}</td>'
                f'<td class="sm">{(md(e["best"]["date"]) + " " + esc(e["best"]["meet"])) if e else "시즌 기록 없음"}</td></tr>')
        up_html = (f'<h2>3. {esc(meet_label)} 출전 종목과 시즌 최고기록</h2>'
                   '<table><thead><tr><th>날짜</th><th>종목</th><th>조</th><th>레인</th><th>예상 소집/출전</th>'
                   '<th>시즌 최고</th><th>기록 낸 대회</th></tr></thead><tbody>' + "".join(trs) + '</tbody></table>')

    today = date.today()
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>{esc(name)} {year} 기록 리포트</title>
<style>
@page {{ size:A4; margin:13mm 12mm; }}
* {{ box-sizing:border-box; }}
body {{ font-family:'NanumSquare','NanumGothic',sans-serif; color:#1b2430; font-size:10pt; margin:0; }}
h1 {{ font-size:21pt; margin:0 0 3px; letter-spacing:-.5px; }}
.meta {{ color:#5b6675; font-size:10pt; }}
h2 {{ font-size:13.5pt; margin:16px 0 8px; padding-left:8px; border-left:4px solid #17406f; }}
h3 {{ font-size:12pt; margin:0; color:#17406f; }}
.tiles {{ display:flex; gap:8px; margin:12px 0 4px; }}
.tile {{ flex:1; border:1px solid #dfe5ec; border-radius:6px; padding:8px 10px; }}
.tile .k {{ font-size:19pt; font-weight:800; color:#17406f; }} .tile .l {{ font-size:9pt; color:#5b6675; }}
table {{ width:100%; border-collapse:collapse; }}
th {{ background:#17406f; color:#fff; font-size:8.8pt; padding:4px 5px; font-weight:700; }}
td {{ border-bottom:1px solid #e3e8ee; padding:3px 5px; font-size:9pt; }}
tbody tr:nth-child(even) td {{ background:#f4f7fb; }}
.c {{ text-align:center; }} .t {{ font-variant-numeric:tabular-nums; }} .nw {{ white-space:nowrap; }}
.pbc {{ font-weight:800; color:#17406f; }}
.big {{ font-size:12pt; font-weight:800; color:#17406f; }} .strong {{ font-weight:800; }} .sm {{ font-size:8.3pt; color:#5b6675; }}
.ev {{ border:1px solid #dfe5ec; border-radius:6px; padding:10px 12px; margin-bottom:10px; break-inside:avoid; }}
.evh {{ display:flex; justify-content:space-between; align-items:baseline; margin-bottom:6px; }}
.pbl {{ font-size:8.5pt; color:#5b6675; }} .pbv {{ font-size:15pt; font-weight:800; color:#17406f; }}
.sub {{ font-size:8.3pt; color:#6b7684; margin-left:4px; }}
.evb {{ display:flex; gap:12px; align-items:flex-start; }}
.chart {{ width:38%; flex:none; }} .evt {{ flex:1; }}
.cap {{ font-size:7.8pt; color:#6b7684; text-align:center; }}
.one {{ height:90px; display:flex; align-items:center; justify-content:center; color:#9aa4b0; font-size:9pt; border:1px dashed #dfe5ec; border-radius:4px; }}
.gain {{ margin:0 0 5px; font-size:9pt; color:#2f3a48; }}
svg .ax {{ font-size:9px; fill:#6b7684; font-family:'NanumGothic',sans-serif; }}
svg .pb {{ font-size:10px; fill:#1b2430; font-weight:700; font-family:'NanumGothic',sans-serif; }}
.meet {{ margin-bottom:7px; break-inside:avoid; }}
.oth {{ font-size:11pt; margin:0 0 4px; }}
.meet h3 {{ font-size:11pt; margin-bottom:4px; }} .span {{ float:right; font-size:9pt; color:#5b6675; font-weight:400; }}
.p2 {{ break-before:page; }}
.notes {{ margin-top:12px; font-size:8.5pt; color:#5b6675; line-height:1.5; }}
</style></head><body>
<h1>{esc(name)} · {year} 시즌 기록 리포트</h1>
<div class="meta">{esc(team_full)} · {esc(info.get("성별", ""))} · {esc(info.get("출생년도", ""))} · 자료: 대한체육회 경기결과 시스템(수영) · {today.year}.{today.month:02d}.{today.day:02d} 조회</div>
<div class="tiles">{tiles}</div>
<h2>1. 종목별 기록</h2>
{''.join(ev_cards)}
<section class="p2">{single_html}<h2>2. 대회별 기록</h2>{''.join(meet_rows)}
{up_html}
<div class="notes">· 기록·순위는 대한체육회 경기결과 시스템({esc(src_url)})의 선수 대회참가이력을 그대로 옮겼습니다. 예선 순위는 예선 전체 순위입니다.<br>
· 굵은 파란 기록은 해당 종목의 시즌 최고기록입니다. 그래프는 대회마다 가장 좋은 기록 하나를 이은 것입니다.<br>
· 시스템에 올라오지 않은 대회(시·구 대회 등)는 포함되지 않습니다.</div></section>
</body></html>"""


def to_pdf_png(html_path, pdf_path):
    js = ("const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();"
          "const p=await b.newPage();await p.goto(process.argv[1]);await p.evaluate(()=>document.fonts.ready);"
          "await p.pdf({path:process.argv[2],format:'A4',printBackground:true,preferCSSPageSize:true});"
          "await b.close();})().catch(e=>{console.error(e);process.exit(1);});")
    subprocess.run(["node", "-e", js, Path(html_path).resolve().as_uri(), str(Path(pdf_path).resolve())], check=True)
    stem = str(pdf_path)[:-4]
    subprocess.run(["pdftoppm", "-r", "200", "-png", str(pdf_path), stem], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name"); ap.add_argument("team"); ap.add_argument("year", type=int); ap.add_argument("out")
    ap.add_argument("--schedule"); ap.add_argument("--meet", default="")
    a = ap.parse_args()
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (team schedule report)"
    s.get(f"{BASE}/INF001.do", timeout=30)
    idno, hit = find_player(s, a.name, a.team)
    info, rows = fetch_history(s, idno, a.name)
    rows, summary, meets = analyse(rows, a.year)
    if not rows:
        sys.exit(f"{a.year}년 기록 없음")
    team_full = rows[-1]["team"]
    upcoming = []
    meet_label = a.meet
    if a.schedule:
        sched = json.loads(Path(a.schedule).read_text())
        meet_label = meet_label or sched["roster"]["meet"]
        for r in sched["rows"]:
            if r.get("name") == a.name and not r.get("missing"):
                d = date.fromisoformat(sched["roster"]["days"][r["day"]])
                upcoming.append({**r, "date_label": f'{d.month}/{d.day}({"월화수목금토일"[d.weekday()]})'})
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    stem = out / f"{a.name}_{a.year}_기록리포트"
    src_url = f"{BASE}/INF503.do"
    data = {"name": a.name, "idNo": idno, "info": info, "rows": rows, "meets": meets,
            "summary": [{k: v for k, v in e.items() if k != "trend"} for e in summary]}
    Path(f"{stem}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str))
    Path(f"{stem}.html").write_text(render(info, a.name, team_full, a.year, rows, summary, meets,
                                           upcoming, meet_label, src_url))
    to_pdf_png(f"{stem}.html", f"{stem}.pdf")
    for e in summary:
        print(e["event"], "PB", e["best"]["time"], e["best"]["meet"], "races", e["races"], "gain", round(e["gain"], 2))
    print("meets", len(meets), "races", len(rows), "->", stem)


if __name__ == "__main__":
    main()
