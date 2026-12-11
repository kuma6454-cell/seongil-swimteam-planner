#!/usr/bin/env python3
"""Start list (대진표) with every swimmer's PB filled in, heat by heat.

Usage:
  python3 heat_sheet_pb.py START_LIST.pdf OUT_DIR --day 3 --swimmers 손세담,김서하 \
      [--year 2026] [--title "..."] [--subtitle "..."] [--from-json saved.json]

Events = every event on that day (경기번호 백의 자리) in which any of --swimmers
is entered, plus the matching afternoon fast heat of a timed final, in start-list
order. Writes <title>.json/.html/.pdf and <title>_전체.png (one long image).
"""
import argparse
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from event_ranking import history, pb_for, render_outputs, resolve, short_meet  # noqa: E402
from swim_schedule import assign_sessions, link_slow_fast, parse_startlist  # noqa: E402
from swimmer_report import BASE, esc  # noqa: E402


def disp(t):
    t = re.sub(r"^00:", "", t or "")
    return re.sub(r"^0(\d:)", r"\1", t)


def pick_events(events, day, names):
    by_day = assign_sessions(events)
    link_slow_fast(by_day)
    evs = by_day[str(day)]
    chosen = set()
    for e in evs:
        if any(x["name"] in names for h in e["heats"].values() for x in h["lanes"].values()):
            chosen.add(e["no"])
            if e.get("fast_no"):
                chosen.add(e["fast_no"])
            if e.get("slow_no"):
                chosen.add(e["slow_no"])
    return [e for e in evs if e["no"] in chosen]


def lookup(events, year, cache_path):
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (team heat sheet)"
    s.get(f"{BASE}/INF001.do", timeout=30)
    hist, who = {}, {}
    for e in events:
        for h in sorted(e["heats"]):
            for lane, x in sorted(e["heats"][h]["lanes"].items()):
                key = (x["name"], x["sido"], x["club"], x["grade"])
                try:
                    if key not in who:
                        who[key] = resolve(s, x, year, e["div"], hist)
                        time.sleep(0.15)
                    p, note = who[key]
                    rows = history(s, p["idNo"], x["name"], hist)[1] if p else []
                except Exception as err:  # one bad page must not lose the whole run
                    p, note, rows = None, f"조회 오류({type(err).__name__})", []
                    who[key] = (None, note)
                x["note"] = note
                if p:
                    pb = pb_for(rows, e["stroke"])
                    if pb:
                        x["pb"] = {k: pb[k] for k in ("time", "sec", "date", "meet", "round_raw")}
                    elif not note:
                        x["note"] = "이 종목 공식 기록 없음"
                print(e["no"], h, lane, x["name"], x.get("pb", {}).get("time", "기록없음"), x["note"], flush=True)
    Path(cache_path).write_text(json.dumps(events, ensure_ascii=False, indent=2, default=str))
    return events


def render(title, subtitle, events, names):
    # event-wide PB rank; a timed final's slow + fast heats rank together
    groups = {}
    for e in events:
        key = e.get("slow_no") or e["no"]
        groups.setdefault(key, []).append(e)
    for g in groups.values():
        secs = sorted({x["pb"]["sec"] for e in g for h in e["heats"].values()
                       for x in h["lanes"].values() if x.get("pb")})
        n = sum(1 for e in g for h in e["heats"].values() for x in h["lanes"].values() if x.get("pb"))
        for e in g:
            for h in e["heats"].values():
                for x in h["lanes"].values():
                    if x.get("pb"):
                        better = sum(1 for e2 in g for h2 in e2["heats"].values() for y in h2["lanes"].values()
                                     if y.get("pb") and y["pb"]["sec"] < x["pb"]["sec"] - 1e-9)
                        x["rank"] = better + 1
                        x["rank_of"] = n

    toc, blocks = [], []
    for e in events:
        tag = ""
        if e.get("fast_no"):
            tag = '<span class="tg">타임레이스 · 오전 슬로우</span>'
        elif e.get("slow_no"):
            tag = '<span class="tg">타임레이스 · 오후 패스트</span>'
        ours = [x["name"] for h in e["heats"].values() for x in h["lanes"].values() if x["name"] in names]
        toc.append(f'<a href="#e{e["no"]}">No.{e["no"]} {esc(e["div"])} {esc(e["stroke"])} {e["round"]}'
                   f'{" · " + ", ".join(ours) if ours else ""}</a>')
        heats = []
        for h in sorted(e["heats"]):
            lanes = e["heats"][h]["lanes"]
            trs = []
            for lane in range(1, 9):
                x = lanes.get(lane)
                if not x:
                    trs.append(f'<tr class="empty"><td class="c ln">{lane}</td><td colspan="6"></td></tr>')
                    continue
                hl = " hl" if x["name"] in names else ""
                if x.get("pb"):
                    pb = (f'<td class="c t pb">{disp(x["pb"]["time"])}</td>'
                          f'<td class="c rk">{x["rank"]}<span class="of">/{x["rank_of"]}</span></td>'
                          f'<td class="sm">{x["pb"]["date"][2:].replace("-", ".")} {esc(short_meet(x["pb"]["meet"]))}</td>')
                else:
                    pb = f'<td class="c none">기록없음</td><td class="c">–</td><td class="sm">{esc(x.get("note", ""))}</td>'
                trs.append(f'<tr class="{hl}"><td class="c ln">{lane}</td><td class="nm">{esc(x["name"])}'
                           f'<span class="gr">{x["grade"]}학년 · {esc(x["sido"])}</span></td>'
                           f'<td class="club">{esc(x["club"])}</td>{pb}</tr>')
            heats.append(f'<div class="heat"><div class="hh">{h}조 <span>/ {e["n_heats"]}개 조</span></div>'
                         '<table><thead><tr><th>레인</th><th>선수</th><th>소속</th><th>PB</th>'
                         '<th>종목 내<br>PB 순위</th><th>PB 대회</th></tr></thead><tbody>'
                         + "".join(trs) + '</tbody></table></div>')
        blocks.append(f'<section class="ev" id="e{e["no"]}"><h2><span class="no">No.{e["no"]}</span> '
                      f'{esc(e["div"])} {esc(e["stroke"])} <span class="rd">{e["round"]}</span>{tag}'
                      f'<span class="ses">{e["session"]} · {e["n_heats"]}개 조</span></h2>{"".join(heats)}</section>')
    today = date.today()
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title>
<style>
@page {{ size:A4; margin:10mm; }}
* {{ box-sizing:border-box; }}
body {{ font-family:'NanumSquare','NanumGothic',sans-serif; color:#1b2430; font-size:9.4pt; margin:0; padding:0; }}
.wrap {{ max-width:760px; margin:0 auto; }}
h1 {{ font-size:18pt; margin:0 0 3px; }}
.meta {{ color:#5b6675; font-size:9pt; }}
.toc {{ margin:10px 0 4px; display:flex; flex-direction:column; gap:3px; }}
.toc a {{ color:#17406f; text-decoration:none; font-size:9.2pt; }}
.ev {{ margin-top:16px; }}
h2 {{ font-size:13pt; margin:0 0 6px; padding:6px 10px; background:#17406f; color:#fff; border-radius:5px; }}
h2 .no {{ font-weight:800; }} h2 .rd {{ font-size:9pt; opacity:.85; }}
h2 .ses {{ float:right; font-size:9pt; font-weight:400; margin-top:3px; opacity:.9; }}
.tg {{ font-size:8pt; background:#fde9c8; color:#8a4b00; border-radius:3px; padding:1px 5px; margin-left:6px; vertical-align:middle; }}
.heat {{ margin:0 0 9px; break-inside:avoid; }}
.hh {{ font-weight:800; color:#17406f; font-size:10.5pt; margin:4px 0 3px; }} .hh span {{ font-weight:400; color:#6b7684; font-size:8.5pt; }}
table {{ width:100%; border-collapse:collapse; table-layout:fixed; }}
th {{ background:#e9eef5; color:#2f3a48; font-size:8pt; padding:3px 4px; font-weight:700; }}
th:nth-child(1) {{ width:7%; }} th:nth-child(2) {{ width:19%; }} th:nth-child(3) {{ width:25%; }}
th:nth-child(4) {{ width:12%; }} th:nth-child(5) {{ width:11%; }} th:nth-child(6) {{ width:26%; }}
td {{ border-bottom:1px solid #e3e8ee; padding:3px 4px; font-size:8.8pt; vertical-align:middle; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
tr.empty td {{ color:#b8c0ca; height:20px; }}
tr.hl td {{ background:#fff4d6; }} tr.hl .nm {{ color:#8a4b00; }}
.c {{ text-align:center; }} .t {{ font-variant-numeric:tabular-nums; }}
.ln {{ font-weight:800; color:#17406f; }} .nm {{ font-weight:800; }}
.gr {{ display:block; font-size:7.5pt; color:#7a8592; font-weight:400; }}
.club {{ font-size:8.4pt; }}
.pb {{ font-weight:800; color:#17406f; font-size:9.6pt; }} .rk {{ font-weight:700; }} .of {{ font-size:7.5pt; color:#7a8592; font-weight:400; }}
.none {{ color:#9aa4b0; }} .sm {{ font-size:7.8pt; color:#5b6675; }}
.notes {{ margin-top:12px; font-size:8pt; color:#5b6675; line-height:1.5; }}
</style></head><body><div class="wrap">
<h1>{esc(title)}</h1>
<div class="meta">{esc(subtitle)} · PB 자료: 대한체육회 경기결과 시스템(수영) · {today.year}.{today.month:02d}.{today.day:02d} 조회</div>
<div class="toc">{''.join(toc)}</div>
{''.join(blocks)}
<div class="notes">· 종목·조·레인 순서는 대회 측 대진표와 같습니다. 노란 줄은 우리 팀 선수.<br>
· PB = 경기결과 시스템에 있는 해당 종목 개인 최고기록(연도·종별 무관, 예선·결승 포함). 시스템에 없는 대회 기록은 빠져 있습니다.<br>
· 종목 내 PB 순위 = 그 종목 출전 선수 중 기록 있는 선수끼리의 순위. 타임레이스는 오전 슬로우 조와 오후 패스트 조를 합쳐서 매겼습니다.<br>
· 선수는 이름 + 출생년도(학년 기준) + 시도 + 소속으로 찾았습니다.</div>
</div></body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("startlist"); ap.add_argument("out")
    ap.add_argument("--day", type=int, required=True)
    ap.add_argument("--swimmers", required=True, help="comma-separated names")
    ap.add_argument("--year", type=int, default=date.today().year)
    ap.add_argument("--title", default=""); ap.add_argument("--subtitle", default="")
    ap.add_argument("--from-json")
    a = ap.parse_args()
    names = [n.strip() for n in a.swimmers.split(",") if n.strip()]
    title = a.title or f"{a.day}일차 대진표 PB"
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    stem = out / re.sub(r"[^\w가-힣·.-]+", "_", title)
    if a.from_json:
        events = json.loads(Path(a.from_json).read_text())
        for e in events:
            e["heats"] = {int(k): {"heat": v["heat"], "lanes": {int(l): x for l, x in v["lanes"].items()}}
                          for k, v in e["heats"].items()}
    else:
        events = pick_events(parse_startlist(a.startlist), a.day, names)
        events = lookup(events, a.year, f"{stem}.json")
    Path(f"{stem}.html").write_text(render(title, a.subtitle, events, names))
    render_outputs(f"{stem}.html", f"{stem}.pdf", f"{stem}_전체.png")
    print("->", stem)


if __name__ == "__main__":
    main()
