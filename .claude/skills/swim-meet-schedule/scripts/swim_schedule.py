#!/usr/bin/env python3
"""Build a team schedule (heat, lane, estimated call/swim times) from a
Korean swim-meet start list PDF (경영 출전선수 명단) and render it as PDF.

Usage:
  python3 swim_schedule.py START_LIST.pdf ROSTER.json OUT_DIR

ROSTER.json:
{
  "meet": "2026 MBC배 전국수영대회",
  "venue": "김천실내수영장",
  "team": "서울성일초",
  "days": {"1": "2026-12-10", "2": "2026-12-11", "3": "2026-12-12",
           "4": "2026-12-13", "5": "2026-12-14"},
  "morning_start": "09:00", "afternoon_start": "16:00",
  "call_before_min": 20,
  "swimmers": [{"name": "손윤성", "grade": "중2", "club": "PYD swim club"}],
  "expected": [{"name": "손세담", "day": "1", "event": "자유형50m"}]   # optional cross-check
}

Writes OUT_DIR/schedule.json, OUT_DIR/schedule.html and OUT_DIR/schedule.pdf.
"""
import json
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

HEADER = re.compile(r"^\s*(\d{3})(?:-(\d+))?\s+(\S*부)\s+(\S+?)\s+(예|결)\s*$")
LANE = re.compile(r"^\s*([1-9])(?:\s+(.*?))?\s*$")
WEEKDAY = "월화수목금토일"

# Minutes one heat occupies the pool (swim + clear + start), by distance.
# Tuned for age-group (유년·초등·중학) national meets; adjust if the meet runs
# faster or slower than this.
HEAT_MIN = {50: 1.5, 100: 2.5, 200: 4.0, 400: 7.0, 800: 13.0, 1500: 23.0}
EVENT_CHANGE_MIN = 1.0  # extra gap between events


def distance(stroke):
    m = re.search(r"(\d+)m", stroke)
    return int(m.group(1)) if m else 100


def heat_minutes(stroke):
    d = distance(stroke)
    if "계영" in stroke or "혼계영" in stroke:
        return HEAT_MIN.get(d, 7.0) + 0.5
    return HEAT_MIN.get(d, d / 50 * 1.5)


def parse_startlist(pdf):
    text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"],
                          capture_output=True, text=True, check=True).stdout
    events = {}   # no -> dict
    order = []
    cur = None
    for line in text.splitlines():
        h = HEADER.match(line)
        if h:
            no, heat, div, stroke, rnd = h.groups()
            no = int(no)
            if no not in events:
                events[no] = {"no": no, "div": div, "stroke": stroke,
                              "round": rnd, "heats": {}}
                order.append(no)
            cur = {"heat": int(heat) if heat else 1, "lanes": {}}
            events[no]["heats"][cur["heat"]] = cur
            continue
        if cur is None:
            continue
        m = LANE.match(line)
        if m and m.group(2):
            rest = m.group(2).split()
            if len(rest) >= 2 and not re.fullmatch(r"\d+", rest[0]):
                # rest: [name, 시도, 소속..., 학년/기록?]
                tail = rest[-1] if re.fullmatch(r"\d+", rest[-1]) else ""
                body = rest[:-1] if tail else rest
                cur["lanes"][int(m.group(1))] = {
                    "name": body[0], "sido": body[1] if len(body) > 1 else "",
                    "club": " ".join(body[2:]), "grade": tail}
    for no in order:
        ev = events[no]
        ev["n_heats"] = max(ev["heats"])
        ev["entries"] = sum(len(h["lanes"]) for h in ev["heats"].values())
    return [events[n] for n in order]


def assign_sessions(events):
    """Per day, morning = events before the first final with no entries."""
    by_day = {}
    for ev in events:
        by_day.setdefault(str(ev["no"] // 100), []).append(ev)
    for day, evs in by_day.items():
        session = "오전"
        for ev in evs:
            if session == "오전" and ev["round"] == "결" and ev["entries"] == 0:
                session = "오후"
            ev["day"] = day
            ev["session"] = session
    return by_day


def link_slow_fast(by_day):
    """Timed finals swum as morning slow heats + afternoon fast heat."""
    for evs in by_day.values():
        afternoon = {(e["div"], e["stroke"]): e for e in evs
                     if e["session"] == "오후" and e["entries"] > 0}
        for e in evs:
            if e["session"] == "오전" and e["round"] == "결" and e["entries"] > 0:
                fast = afternoon.get((e["div"], e["stroke"]))
                if fast:
                    e["fast_no"] = fast["no"]
                    fast["slow_no"] = e["no"]


def estimate_times(by_day, morning_start, afternoon_start):
    for evs in by_day.values():
        clock = {"오전": morning_start, "오후": afternoon_start}
        for ev in evs:
            t = clock[ev["session"]]
            ev["heat_start"] = {}
            per = heat_minutes(ev["stroke"])
            for h in sorted(ev["heats"]):
                ev["heat_start"][h] = t
                t += timedelta(minutes=per)
            clock[ev["session"]] = t + timedelta(minutes=EVENT_CHANGE_MIN)
        for s, t in clock.items():
            evs[0].setdefault("session_end", {})[s] = t


def hhmm(t):
    return t.strftime("%H:%M")


def build(pdf, roster, out_dir):
    events = parse_startlist(pdf)
    by_day = assign_sessions(events)
    link_slow_fast(by_day)
    base = datetime(2000, 1, 1)
    ms = base + timedelta(hours=int(roster["morning_start"][:2]),
                          minutes=int(roster["morning_start"][3:]))
    af = base + timedelta(hours=int(roster["afternoon_start"][:2]),
                          minutes=int(roster["afternoon_start"][3:]))
    estimate_times(by_day, ms, af)
    call = timedelta(minutes=roster.get("call_before_min", 20))
    idx = {e["no"]: e for e in events}

    rows = []
    for sw in roster["swimmers"]:
        found = False
        for ev in events:
            for h, heat in ev["heats"].items():
                for lane, ent in heat["lanes"].items():
                    if ent["name"] != sw["name"]:
                        continue
                    if sw.get("club") and sw["club"] not in ent["club"] and ent["club"] not in sw["club"]:
                        continue
                    found = True
                    start = ev["heat_start"][h]
                    row = {
                        "name": sw["name"], "grade": sw.get("grade") or (ent["grade"] and ent["grade"] + "학년"),
                        "club": ent["club"], "day": ev["day"], "event_no": ev["no"],
                        "div": ev["div"], "stroke": ev["stroke"], "round": ev["round"],
                        "session": ev["session"], "heat": h, "n_heats": ev["n_heats"], "lane": lane,
                        "swim": hhmm(start), "call": hhmm(start - call),
                        "first_heat_swim": hhmm(ev["heat_start"][1]),
                        "first_heat_call": hhmm(ev["heat_start"][1] - call),
                        "sort": start,
                    }
                    slow_no, fast_no = ev.get("slow_no"), ev.get("fast_no")
                    if slow_no or fast_no:
                        slow = idx[slow_no] if slow_no else ev
                        fast = idx[fast_no] if fast_no else ev
                        total = slow["n_heats"] + fast["n_heats"]
                        overall = h if ev is slow else slow["n_heats"] + h
                        row.update({
                            "combined": True, "slow_no": slow["no"], "fast_no": fast["no"],
                            "slow_heats": slow["n_heats"], "fast_heats": fast["n_heats"],
                            "total_heats": total, "overall_heat": overall,
                            "part": "오전 슬로우" if ev is slow else "오후 패스트",
                            "slow_first_call": hhmm(slow["heat_start"][1] - call),
                            "slow_first_swim": hhmm(slow["heat_start"][1]),
                            "fast_first_call": hhmm(fast["heat_start"][1] - call),
                            "fast_first_swim": hhmm(fast["heat_start"][1]),
                            "first_heat_call": hhmm(slow["heat_start"][1] - call),
                            "first_heat_swim": hhmm(slow["heat_start"][1]),
                        })
                    rows.append(row)
        if not found:
            rows.append({"name": sw["name"], "missing": True})

    checks = []
    for exp in roster.get("expected", []):
        hit = [r for r in rows if not r.get("missing") and r["name"] == exp["name"]
               and r["day"] == exp["day"] and r["stroke"] == exp["event"]]
        checks.append({**exp, "ok": bool(hit)})

    sessions = {d: {s: hhmm(t) for s, t in evs[0]["session_end"].items()}
                for d, evs in by_day.items()}
    rows.sort(key=lambda r: (r.get("day", "9"), r.get("sort", base)))
    for r in rows:
        r.pop("sort", None)
    data = {"roster": roster, "rows": rows, "checks": checks, "session_end": sessions,
            "heat_min": HEAT_MIN, "n_events": len(events)}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "schedule.json").write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str))
    html = render_html(data)
    (out / "schedule.html").write_text(html)
    to_pdf(out / "schedule.html", out / "schedule.pdf")
    return data


def day_label(roster, day):
    d = date.fromisoformat(roster["days"][day])
    return f"{d.month}/{d.day}", WEEKDAY[d.weekday()]


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def render_html(data):
    roster, rows = data["roster"], [r for r in data["rows"] if not r.get("missing")]
    missing = [r["name"] for r in data["rows"] if r.get("missing")]
    days = sorted({r["day"] for r in rows})
    call_min = roster.get("call_before_min", 20)

    # Part 1: by day, sorted by time
    p1 = []
    for d in days:
        md, wd = day_label(roster, d)
        drows = [r for r in rows if r["day"] == d]
        body = []
        for i, r in enumerate(drows):
            heat = (f'{r["overall_heat"]}/{r["total_heats"]}조 <span class="tag">{r["part"]}</span>'
                    if r.get("combined") else f'{r["heat"]}/{r["n_heats"]}조')
            body.append(
                f'<tr><td class="name">{esc(r["name"])}<span class="sub">{esc(r["grade"] or "")}</span></td>'
                f'<td>{esc(r["div"])} {esc(r["stroke"])}<span class="sub">No.{r["event_no"]} · {r["round"]} · {r["session"]}</span></td>'
                f'<td class="c">{heat}</td><td class="c big">{r["lane"]}</td>'
                f'<td class="c t">{r["call"]}</td><td class="c t strong">{r["swim"]}</td></tr>')
        p1.append(
            f'<section class="day"><h3><span class="date">{md}</span> ({wd})'
            f'<span class="count">{len(drows)}건</span></h3>'
            '<table><thead><tr><th>선수</th><th>종목</th><th>조</th><th>레인</th>'
            '<th>예상 소집</th><th>예상 출전</th></tr></thead><tbody>'
            + "".join(body) + '</tbody></table></section>')

    # Part 2: heat position & first-heat call time per entry
    p2 = []
    for r in rows:
        md, wd = day_label(roster, r["day"])
        if r.get("combined"):
            pos = (f'전체 <b>{r["total_heats"]}</b>개 조 중 <b>{r["overall_heat"]}</b>조'
                   f'<span class="sub">오전 슬로우 {r["slow_heats"]}개조(No.{r["slow_no"]}) + '
                   f'오후 패스트 {r["fast_heats"]}개조(No.{r["fast_no"]}) · 본인 {r["part"]} {r["heat"]}조</span>')
            first = (f'{r["slow_first_call"]}<span class="sub">슬로우 1조 출전 {r["slow_first_swim"]}<br>'
                     f'패스트 조 소집 {r["fast_first_call"]} · 출전 {r["fast_first_swim"]}</span>')
        else:
            pos = f'전체 <b>{r["n_heats"]}</b>개 조 중 <b>{r["heat"]}</b>조'
            first = f'{r["first_heat_call"]}<span class="sub">1조 출전 {r["first_heat_swim"]}</span>'
        p2.append(
            f'<tr><td class="c nw">{md} ({wd})</td><td class="name">{esc(r["name"])}</td>'
            f'<td class="nw">{esc(r["stroke"])}<span class="sub">{esc(r["div"])} · No.{r["event_no"]}</span></td>'
            f'<td>{pos}</td><td class="c big">{r["lane"]}</td><td class="c t">{first}</td></tr>')

    checks = data["checks"]
    check_html = ""
    if checks:
        bad = [c for c in checks if not c["ok"]]
        check_html = ('<p class="ok">팀 일정표와 대조: '
                      + (f'{len(checks)}건 모두 대진표와 일치' if not bad else
                         '불일치 ' + ", ".join(f'{c["name"]} {c["event"]}' for c in bad))
                      + '</p>')
    miss_html = f'<p class="warn">대진표에서 찾지 못한 선수: {", ".join(missing)}</p>' if missing else ""

    hm = data["heat_min"]
    sess = data["session_end"]
    end_lines = " · ".join(
        f'{day_label(roster, d)[0]} 오전 종료 약 {sess[d].get("오전", "-")}' for d in days)
    first_day = day_label(roster, days[0])
    last_day = day_label(roster, days[-1])
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>{esc(roster['meet'])} 스케줄</title>
<style>
@page {{ size: A4; margin: 14mm 12mm 14mm 12mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: 'NanumSquare','NanumGothic',sans-serif; color:#1b2430; font-size:10.5pt; margin:0; }}
h1 {{ font-size:21pt; margin:0 0 4px; letter-spacing:-0.5px; }}
.meta {{ color:#5b6675; font-size:10.5pt; margin-bottom:14px; }}
h2 {{ font-size:13.5pt; margin:18px 0 8px; padding-left:8px; border-left:4px solid #17406f; }}
h3 {{ font-size:12pt; margin:12px 0 6px; color:#17406f; }}
h3 .date {{ font-size:14pt; font-weight:800; }}
h3 .count {{ float:right; font-size:9pt; color:#5b6675; font-weight:400; margin-top:4px; }}
table {{ width:100%; border-collapse:collapse; }}
th {{ background:#17406f; color:#fff; font-weight:700; font-size:9.5pt; padding:6px 6px; }}
td {{ border-bottom:1px solid #dfe5ec; padding:6px 6px; vertical-align:middle; }}
tbody tr:nth-child(even) td {{ background:#f4f7fb; }}
.c {{ text-align:center; }} .t {{ font-variant-numeric: tabular-nums; }}
.big {{ font-size:13pt; font-weight:800; color:#17406f; }}
.strong {{ font-weight:800; font-size:11.5pt; }}
.name {{ font-weight:800; white-space:nowrap; }}
.sub {{ display:block; font-size:8.3pt; color:#6b7684; font-weight:400; margin-top:1px; }}
.tag {{ display:inline-block; font-size:7.8pt; background:#fde9c8; color:#8a4b00; border-radius:3px; padding:0 4px; margin-left:3px; }}
.day {{ break-inside: avoid; }}
.notes {{ margin-top:14px; font-size:8.8pt; color:#5b6675; line-height:1.55; }}
.ok {{ font-size:9pt; color:#1d6b3a; margin:4px 0 0; }} .warn {{ font-size:9pt; color:#b3261e; }}
.p2 {{ break-before: page; }}
.p2 td {{ padding:5px 5px; }}
.nw {{ white-space:nowrap; }}
.p2 .first {{ width:27%; }}
</style></head><body>
<h1>{esc(roster['meet'])} · {esc(roster.get('team', ''))} 대회 스케줄</h1>
<div class="meta">{esc(roster.get('venue', ''))} · {first_day[0]}({first_day[1]}) – {last_day[0]}({last_day[1]}) · 선수 {len({r['name'] for r in rows})}명 · 출전 {len(rows)}건 · 예선 {roster['morning_start']} / 결승 {roster['afternoon_start']}</div>
{check_html}{miss_html}
<h2>1. 날짜별 출전 스케줄 (예상 소집·출전 시간순)</h2>
{''.join(p1)}
<section class="p2">
<h2>2. 종목별 조 편성 · 첫 조 예상 소집 시간</h2>
<table><thead><tr><th>날짜</th><th>선수</th><th>종목</th><th>조 편성</th><th class="nw">레인</th><th>해당 종목 1조<br>예상 소집</th></tr></thead>
<tbody>{''.join(p2)}</tbody></table>
<div class="notes">
<b>시간 산정 기준</b><br>
· 대진표 경기번호 순서대로, 오전 {roster['morning_start']}·오후 {roster['afternoon_start']}부터 조별 소요시간을 누적한 <b>예상치</b>입니다.
조당 소요: 50m {hm[50]}분 · 100m {hm[100]}분 · 200m {hm[200]}분 · 400m {hm[400]}분 · 800m {hm[800]}분 · 1500m {hm[1500]}분, 종목 사이 {EVENT_CHANGE_MIN:g}분.<br>
· 예상 소집 = 예상 출전 {call_min}분 전. 실제 소집 시각은 현장 소집실 안내를 따르세요.<br>
· 자유형 400m·1500m 타임레이스는 오전 슬로우 조와 오후 패스트 조를 하나로 묶어 전체 조 수를 셌습니다(슬로우 1조부터 번호를 매기고 패스트 조가 마지막).<br>
· 참고: {end_lines}<br>
· 경기 일정·순서·시간은 대회 사정에 따라 변경될 수 있습니다. 경기 당일 진행 속도를 보고 다시 확인하세요.
</div></section>
</body></html>"""


def to_pdf(html_path, pdf_path):
    """Print the HTML with headless Chromium through Node Playwright."""
    js = (
        "const {chromium}=require('playwright');(async()=>{"
        "const b=await chromium.launch();const p=await b.newPage();"
        "await p.goto(process.argv[1]);await p.evaluate(()=>document.fonts.ready);"
        "await p.pdf({path:process.argv[2],format:'A4',printBackground:true,preferCSSPageSize:true});"
        "await b.close();})().catch(e=>{console.error(e);process.exit(1);});"
    )
    subprocess.run(["node", "-e", js, Path(html_path).resolve().as_uri(),
                    str(Path(pdf_path).resolve())], check=True)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    data = build(sys.argv[1], json.loads(Path(sys.argv[2]).read_text()), sys.argv[3])
    for r in data["rows"]:
        if r.get("missing"):
            print("MISSING", r["name"])
            continue
        heat = (f'{r["overall_heat"]}/{r["total_heats"]}({r["part"]})' if r.get("combined")
                else f'{r["heat"]}/{r["n_heats"]}')
        print(r["day"], r["name"], r["event_no"], r["stroke"], heat, "L" + str(r["lane"]),
              "소집", r["call"], "출전", r["swim"], "1조소집", r["first_heat_call"])
    for c in data["checks"]:
        print("CHECK", "OK" if c["ok"] else "MISMATCH", c)
    print("session_end", data["session_end"])
