#!/usr/bin/env python3
"""PB ranking of every swimmer entered in given events of a start list.

Usage:
  python3 event_ranking.py START_LIST.pdf OUT_DIR EVENT_NO [EVENT_NO ...]
         [--year 2026] [--highlight 서울성일초] [--title "..."]

For each entrant: find the swimmer in the KSF results system
(result.sports.or.kr/SW, matched by name + 출생년도(from 학년) + 시도, then 소속),
take the best time ever recorded in that event, rank by it. Entrants with no
record go to the bottom in 가나다 order as 기록없음.
Writes OUT_DIR/<title>.{json,html,pdf} and <title>_전체.png (one long image).
"""
import argparse
import json
import re
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import requests
from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from swim_schedule import parse_startlist  # noqa: E402
from swimmer_report import BASE, CLASS_CD, esc, fetch_history, md, secs  # noqa: E402


def norm(t):
    t = re.sub(r"\s+", "", t or "").lower()
    return t.replace("초등학교", "초").replace("중학교", "중")


def search_players(s, name):
    out, page = [], 1
    while True:
        r = s.post(f"{BASE}/INF500_3.do", data={
            "searchKeyword": name, "classCd": CLASS_CD, "pclassCd": "SW", "pageIndex": page})
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        for tr in soup.find_all("tr"):
            b = tr.find("button", attrs={"onmousedown": re.compile("fnPlayerHistory")}) or \
                tr.find("button", attrs={"onclick": re.compile("fnPlayerHistory")})
            if not b:
                continue
            m = re.search(r"(\d{6,})", b.get("onmousedown") or b.get("onclick"))
            tds = [td.get_text(strip=True) for td in tr.find_all("td")]
            if m and tds and tds[0] == name:
                by = re.search(r"(\d{4})", tds[2])
                out.append({"idNo": m.group(1), "gender": tds[1], "birth": int(by.group(1)) if by else None,
                            "sido": tds[3], "team": tds[4]})
        pages = [int(x) for x in re.findall(r"linkPage\((\d+)\)", r.text)]
        if not pages or page >= max(pages):
            return out
        page += 1
        time.sleep(0.2)


def resolve(s, entry, year, div, cache):
    """Return (player, note) or (None, reason)."""
    hits = search_players(s, entry["name"])
    male = "남" in div
    school_age = 12 if "중학부" in div else (15 if "고등부" in div else 6)  # 학년 → 출생년도
    birth = year - school_age - int(entry["grade"]) if entry.get("grade", "").isdigit() else None
    c = [h for h in hits if (h["gender"] in ("M", "남자", "남")) == male] or hits
    if birth:
        c2 = [h for h in c if h["birth"] in (birth, birth - 1, birth + 1)]
        exact = [h for h in c2 if h["birth"] == birth]
        c = exact or c2
    same_sido = [h for h in c if h["sido"] == entry["sido"]]
    c = same_sido or c
    club = [h for h in c if norm(entry["club"]) and (norm(entry["club"]) in norm(h["team"]) or norm(h["team"]) in norm(entry["club"]))]
    if len(club) == 1:
        return club[0], ""
    if len(c) == 1:
        return c[0], ("소속 다름(시스템: " + c[0]["team"] + ")") if not club else ""
    # several candidates: keep those whose history mentions the start-list club
    pool = club or c
    found = []
    for h in pool:
        info, rows = history(s, h["idNo"], entry["name"], cache)
        if any(norm(entry["club"]) in norm(r["team"]) for r in rows):
            found.append(h)
    if len(found) == 1:
        return found[0], ""
    if not hits:
        return None, "시스템에 선수 없음"
    if not c:
        return None, "시스템에서 선수를 찾지 못함"
    return None, f"동명이인 {len(pool)}명 — 확인 필요"


def history(s, idno, name, cache):
    if idno not in cache:
        time.sleep(0.2)
        cache[idno] = fetch_history(s, idno, name)
    return cache[idno]


def pb_for(rows, stroke):
    rs = [r for r in rows if r["event"] == stroke and secs(r["time"])]
    if not rs:
        return None
    b = min(rs, key=lambda r: secs(r["time"]))
    return {**b, "sec": secs(b["time"]), "n": len(rs)}


def short_meet(m):
    m = re.sub(r"\s*\([^)]*\)", "", m)
    return m.replace(" 유소년 전국수영대회", "").replace(" 전국수영대회", "").replace(" 전국 수영 선수권대회", " 선수권")


def disp(t):
    t = re.sub(r"^00:", "", t)
    return re.sub(r"^0(\d:)", r"\1", t)


def render(title, subtitle, blocks, highlight):
    secs_html = []
    for b in blocks:
        ranked, none = b["ranked"], b["none"]
        trs = []
        prev, rank = None, 0
        for i, r in enumerate(ranked, 1):
            if r["pb"]["sec"] != prev:
                rank, prev = i, r["pb"]["sec"]
            hl = " hl" if highlight and highlight in norm(r["club"]) else ""
            trs.append(
                f'<tr class="{hl}"><td class="c rk">{rank}</td><td class="nm">{esc(r["name"])}</td>'
                f'<td class="c">{r["grade"]}</td><td class="c">{esc(r["sido"])}</td><td>{esc(r["club"])}</td>'
                f'<td class="c nw">{r["heat"]}조 {r["lane"]}레인</td>'
                f'<td class="c t pb">{disp(r["pb"]["time"])}</td>'
                f'<td class="sm">{r["pb"]["date"].replace("-", ".")} · {esc(short_meet(r["pb"]["meet"]))} {r["pb"]["round_raw"]}</td></tr>')
        for r in none:
            hl = " hl" if highlight and highlight in norm(r["club"]) else ""
            trs.append(
                f'<tr class="none{hl}"><td class="c">–</td><td class="nm">{esc(r["name"])}</td>'
                f'<td class="c">{r["grade"]}</td><td class="c">{esc(r["sido"])}</td><td>{esc(r["club"])}</td>'
                f'<td class="c nw">{r["heat"]}조 {r["lane"]}레인</td><td class="c">기록없음</td>'
                f'<td class="sm">{esc(r["note"])}</td></tr>')
        secs_html.append(
            f'<section class="ev"><h2>{esc(b["label"])} <span class="cnt">출전 {len(ranked) + len(none)}명 · '
            f'기록 있음 {len(ranked)} · 기록없음 {len(none)} · {b["n_heats"]}개 조</span></h2>'
            '<table><thead><tr><th>순위</th><th>선수</th><th>학년</th><th>시도</th><th>소속</th><th>MBC 조·레인</th>'
            '<th>PB</th><th>PB 기록 대회</th></tr></thead><tbody>' + "".join(trs) + '</tbody></table></section>')
    today = date.today()
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>{esc(title)}</title>
<style>
@page {{ size:A4; margin:11mm 10mm; }}
* {{ box-sizing:border-box; }}
body {{ font-family:'NanumSquare','NanumGothic',sans-serif; color:#1b2430; font-size:9pt; margin:0; }}
h1 {{ font-size:18pt; margin:0 0 3px; }}
.meta {{ color:#5b6675; font-size:9pt; margin-bottom:6px; }}
h2 {{ font-size:12.5pt; margin:12px 0 6px; padding-left:8px; border-left:4px solid #17406f; }}
.cnt {{ font-size:8.5pt; color:#5b6675; font-weight:400; margin-left:6px; }}
table {{ width:100%; border-collapse:collapse; }}
th {{ background:#17406f; color:#fff; font-size:8.3pt; padding:4px 4px; white-space:nowrap; }}
td {{ border-bottom:1px solid #e3e8ee; padding:3px 4px; font-size:8.7pt; }}
tbody tr:nth-child(even) td {{ background:#f4f7fb; }}
tr.none td {{ color:#7a8592; }}
tr.hl td {{ background:#fff4d6 !important; font-weight:700; }}
.c {{ text-align:center; white-space:nowrap; }} .t {{ font-variant-numeric:tabular-nums; }} .nw {{ white-space:nowrap; }}
.rk {{ font-weight:800; color:#17406f; }} .nm {{ font-weight:700; white-space:nowrap; }}
.pb {{ font-weight:800; color:#17406f; }} .sm {{ font-size:7.8pt; color:#5b6675; }}
.ev + .ev {{ break-before:page; }}
.notes {{ margin-top:10px; font-size:8pt; color:#5b6675; line-height:1.5; }}
</style></head><body>
<h1>{esc(title)}</h1>
<div class="meta">{esc(subtitle)} · 자료: 대한체육회 경기결과 시스템(수영) · {today.year}.{today.month:02d}.{today.day:02d} 조회</div>
{''.join(secs_html)}
<div class="notes">· PB = 경기결과 시스템에 있는 해당 종목의 개인 최고기록(연도·종별 무관, 예선·결승 포함). 시스템에 없는 대회 기록은 반영되지 않습니다.<br>
· 선수는 이름 + 출생년도(학년 기준) + 시도 + 소속으로 찾았습니다. '소속 다름'은 시스템의 최근 소속이 대진표와 다른 경우, '동명이인 확인 필요'는 한 명으로 특정하지 못한 경우입니다.<br>
· 같은 기록은 같은 순위. 기록없음 선수는 가나다순. 노란 줄은 우리 팀 선수.</div>
</body></html>"""


def render_outputs(html_path, pdf_path, png_path):
    js = ("const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();"
          "const p=await b.newPage({viewport:{width:794,height:1000},deviceScaleFactor:2});"
          "await p.goto(process.argv[1]);await p.evaluate(()=>document.fonts.ready);"
          "await p.pdf({path:process.argv[2],format:'A4',printBackground:true,preferCSSPageSize:true});"
          "await p.addStyleTag({content:'body{padding:30px 34px}.ev+.ev{break-before:auto!important}'});"
          "await p.screenshot({path:process.argv[3],fullPage:true});await b.close();})()"
          ".catch(e=>{console.error(e);process.exit(1);});")
    subprocess.run(["node", "-e", js, Path(html_path).resolve().as_uri(), str(Path(pdf_path).resolve()),
                    str(Path(png_path).resolve())], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("startlist"); ap.add_argument("out"); ap.add_argument("events", nargs="+", type=int)
    ap.add_argument("--year", type=int, default=date.today().year)
    ap.add_argument("--highlight", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--from-json", help="re-render from a saved .json without fetching")
    a = ap.parse_args()
    if a.from_json:
        blocks = json.loads(Path(a.from_json).read_text())
        for b in blocks:
            for r in b["none"]:
                r["note"] = {"해당 종목 기록 없음": "이 종목 공식 기록 없음",
                             "조건 맞는 선수 없음": "시스템에서 선수를 찾지 못함"}.get(r["note"], r["note"])
        title = a.title or " · ".join(b["label"] for b in blocks) + " PB 순위"
        stem = Path(a.out) / re.sub(r"[^\w가-힣·.-]+", "_", title)
        Path(f"{stem}.json").write_text(json.dumps(blocks, ensure_ascii=False, indent=2, default=str))
        Path(f"{stem}.html").write_text(render(title, a.subtitle, blocks, norm(a.highlight)))
        render_outputs(f"{stem}.html", f"{stem}.pdf", f"{stem}_전체.png")
        print("->", stem)
        return
    evs = {e["no"]: e for e in parse_startlist(a.startlist)}
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (team event ranking)"
    s.get(f"{BASE}/INF001.do", timeout=30)
    cache, blocks = {}, []
    for no in a.events:
        ev = evs[no]
        ranked, none = [], []
        for h, heat in sorted(ev["heats"].items()):
            for lane, ent in sorted(heat["lanes"].items()):
                row = {**ent, "heat": h, "lane": lane, "note": ""}
                p, note = resolve(s, ent, a.year, ev["div"], cache)
                row["note"] = note
                if p:
                    row["idNo"], row["sys_team"] = p["idNo"], p["team"]
                    _, rows = history(s, p["idNo"], ent["name"], cache)
                    pb = pb_for(rows, ev["stroke"])
                    if pb:
                        row["pb"] = pb
                        ranked.append(row)
                        print(no, ent["name"], pb["time"], note, flush=True)
                        continue
                    row["note"] = note or "이 종목 공식 기록 없음"
                none.append(row)
                print(no, ent["name"], "기록없음", row["note"], flush=True)
        ranked.sort(key=lambda r: r["pb"]["sec"])
        none.sort(key=lambda r: r["name"])
        blocks.append({"no": no, "label": f'No.{no} {ev["div"]} {ev["stroke"]}', "n_heats": ev["n_heats"],
                       "ranked": ranked, "none": none})
    title = a.title or " · ".join(b["label"] for b in blocks) + " PB 순위"
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    stem = out / re.sub(r"[^\w가-힣·.-]+", "_", title)
    Path(f"{stem}.json").write_text(json.dumps(blocks, ensure_ascii=False, indent=2, default=str))
    Path(f"{stem}.html").write_text(render(title, a.subtitle, blocks, norm(a.highlight)))
    render_outputs(f"{stem}.html", f"{stem}.pdf", f"{stem}_전체.png")
    print("->", stem)


if __name__ == "__main__":
    main()
