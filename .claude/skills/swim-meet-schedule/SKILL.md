---
name: swim-meet-schedule
description: 수영대회 출전선수 명단(대진표) PDF에서 우리 팀 선수들의 종목·조·레인을 찾아, 날짜별 예상 소집/출전 시간과 "전체 N개 조 중 n조 / 해당 종목 1조 예상 소집 시간"을 정리한 스케줄표 PDF를 만든다. "대진표 확인", "조/레인 체크", "대회 스케줄표", "소집 시간" 요청 시 사용.
---

# 수영대회 팀 스케줄표 만들기

입력: 대회 측 `경영 출전선수명단` PDF (경기번호 `101-3 남자유년부 자유형50m 예` 형식의 조 헤더와 레인 1–8 행) + 선수 명단.
출력: `schedule.pdf` (1. 날짜별 출전 스케줄, 2. 종목별 조 편성·첫 조 소집 시간), `schedule.json`, `schedule.html`.

## 순서

1. **대회 확인** – `pdftotext -layout`로 앞부분을 보고 대회명이 맞는지 본다(다른 대회 명단이 올라오는 경우가 있음). 대회명·장소·날짜는 팀 일정표 이미지에서 가져온다.
2. **roster.json 작성** – `meets/<대회>/roster.json`. 형식은 스크립트 docstring 참고.
   - `days`: 경기번호 백의 자리(1xx, 2xx …) → 날짜. 팀 일정표의 날짜별 종목과 맞춰 정한다.
   - `swimmers`: 이름. 다른 팀에 동명이인이 있으면 `club`을 넣는다.
   - `expected`: 팀 일정표(날짜·선수·종목)가 있으면 넣는다. 스크립트가 대진표와 대조해 불일치를 표시한다.
3. **실행**
   ```bash
   python3 .claude/skills/swim-meet-schedule/scripts/swim_schedule.py START_LIST.pdf meets/<대회>/roster.json OUT_DIR
   ```
   콘솔 출력에서 `MISSING`, `CHECK MISMATCH`가 없는지 확인한다.
4. **결과 확인** – `pdftoppm -r 60 -png schedule.pdf pg`로 렌더링해 보고, 완성 PDF를 사용자에게 보낸다.

## 계산 방식

- 세션 구분: 날짜마다 경기번호 순서로 보다가, 처음으로 **선수가 비어 있는 결승**이 나오는 곳부터 오후(결승) 세션.
- 타임레이스(자유형 400m·800m·1500m 등): 오전에 선수가 들어 있는 `결` 종목(슬로우 조)과 오후의 같은 부·종목(패스트 조)을 묶는다. 전체 조 수 = 슬로우 조 수 + 패스트 조 수. 조 번호는 슬로우 1조부터 매기고 패스트 조가 마지막.
- 시간: 오전/오후 시작 시각부터 조당 소요시간(`HEAT_MIN`)과 종목 사이 1분을 누적한 예상치. 소집 = 출전 `call_before_min`분 전(기본 20분).
- 대회 측 시간표(종목별 시작 시각)가 있으면 그 시각을 우선한다. 이 경우 `estimate_times`의 시작점을 보정한다.

## 필요 도구

`pdftotext`(poppler), Node `playwright`(사전 설치된 Chromium), 한글 글꼴(`apt-get install -y fonts-nanum`).

## 선수 시즌 기록 리포트

대한수영연맹 홈페이지의 '대회결과'는 대한체육회 경기결과 시스템(result.sports.or.kr/SW)으로 연결된다. 선수 이름으로 통합검색 → 기록확인(대회참가이력)을 가져와 종목별·대회별 기록 리포트를 만든다.

```bash
python3 .claude/skills/swim-meet-schedule/scripts/swimmer_report.py 손세담 서울성일초 2026 reports/2026 \
  --schedule OUT_DIR/schedule.json   # 선택: 다가오는 대회 출전 종목과 시즌 최고기록 비교
```

- 네트워크에서 `result.sports.or.kr`이 허용돼 있어야 한다.
- 출력: `<이름>_<연도>_기록리포트.pdf`, 쪽별 PNG, JSON. 종목별 시즌 최고·첫 대회 대비 단축·결승 최고 순위, 대회별 전 경기 기록.
- 시스템에 없는 대회(시·구 대회 등)는 빠진다는 점을 사용자에게 알린다.

## 선수 성장 리포트 (전체 대회·전 종목)

```bash
python3 .claude/skills/swim-meet-schedule/scripts/growth_report.py 손세담 서울성일초 reports/2026 --schedule OUT_DIR/schedule.json
```

경기결과 시스템에 있는 모든 대회를 대상으로, 종목별 첫 대회→최근→최고 기록, 단축 폭·단축률·월평균, 대회별 예선→결승 변화와 직전 대회 대비, 기록 경신 횟수, 대회별 타임라인, 기록에서 읽히는 경향, 다가오는 대회 체크포인트를 정리한다.

## 종목별 출전 선수 PB 순위표

```bash
python3 .claude/skills/swim-meet-schedule/scripts/event_ranking.py START_LIST.pdf OUT_DIR 203 316 \
  --year 2026 --highlight 서울성일초 --title "2026 MBC배 남자초등부 평영 50m·200m PB 순위"
```

대진표 경기번호의 출전 선수 전원을 경기결과 시스템에서 찾아(이름 + 학년→출생년도 + 시도 + 소속) 해당 종목 PB로 순위를 매긴다. 기록 없는 선수는 하단에 '기록없음'으로 가나다순. 출력: PDF, 한 장짜리 PNG(`_전체.png`), JSON. `--from-json`으로 조회 없이 다시 그릴 수 있다.

## 대진표 + 전 선수 PB (조별)

```bash
python3 .claude/skills/swim-meet-schedule/scripts/heat_sheet_pb.py START_LIST.pdf OUT_DIR --day 3 \
  --swimmers 손세담,김서하 --title "2026 MBC배 3일차 대진표 PB"
```

그날 우리 선수가 나가는 종목(타임레이스는 오후 패스트 조 포함)을 대진표 순서 그대로, 조마다 레인 1~8 선수 전원의 PB와 종목 내 PB 순위를 채운다. 183명 기준 약 30분 걸리므로 백그라운드로 돌린다. `--from-json`으로 조회 없이 다시 그린다.
학년 → 출생년도: 초등 `연도-6-학년`, 중학 `연도-12-학년`, 고등 `연도-15-학년`.
