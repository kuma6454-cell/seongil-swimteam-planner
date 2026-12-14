# 전체 작업 인수인계 (2026 MBC배 · 선수 기록 분석) — 2026-12-14

이 문서는 iOS 세션 「2026 MBC배 전국수영대회 대진표」에서 한 작업 전체를 다음 세션이 이어받을 수 있게 정리한 것입니다.
도구 사용법 위주의 안내는 `HANDOFF.md`(내부용)와 `HANDOFF_공유용.md`(익명화)를 보세요. 이 문서는 **결과·발견 사항·남은 일**까지 담습니다.

## 0. 받는 법

- GitHub: `kuma6454-cell/seongil-swimteam-planner`
- 브랜치: `claude/mbc-swimming-championship-bracket-0nw6hq` (모든 작업 커밋·푸시 완료, `main` 미병합, PR 없음)
- `git fetch origin claude/mbc-swimming-championship-bracket-0nw6hq && git checkout claude/mbc-swimming-championship-bracket-0nw6hq`

## 1. 도구 (스킬 `.claude/skills/swim-meet-schedule/`)

| 스크립트 | 하는 일 | 실행 |
|---|---|---|
| `swim_schedule.py` | 대진표 PDF → 우리 선수 스케줄표(날짜·조·레인·예상 소집/출전, 전체 N조 중 n조, 1조 소집 시각) | `python3 $S/swim_schedule.py 대진표.pdf roster.json OUT/` |
| `swimmer_report.py` | 한 선수 한 해 종목별·대회별 기록 리포트 (+공통: 선수 검색·이력 조회) | `python3 $S/swimmer_report.py 이름 소속 2026 OUT [--schedule schedule.json] [--meet 대회명]` |
| `growth_report.py` | 전 대회·전 종목 성장 리포트 (요약/대회 흐름/타임라인/성장 분석/체크포인트) | `python3 $S/growth_report.py 이름 소속 OUT [--schedule ...]` |
| `event_ranking.py` | 대진표 한 종목 출전자 전원 PB 순위표 (기록없음 하단 가나다순) | `python3 $S/event_ranking.py 대진표.pdf OUT 203 316 --year 2026 --highlight 서울성일초 --title "..."` |
| `heat_sheet_pb.py` | 특정 일차, 지정 선수들이 나오는 종목의 대진표를 조별·레인별 전 선수 PB 포함으로 (실제 경기번호 순, 슬로우+패스트 연결) | `python3 $S/heat_sheet_pb.py 대진표.pdf OUT --day 3 --swimmers 손세담,김서하,... --year 2026 --title "..." [--from-json 이전결과.json]` |

`S=.claude/skills/swim-meet-schedule/scripts`. 결과는 HTML → PDF(+PNG) (Node Playwright + Chromium). `--from-json`으로 조회 없이 재렌더 가능.

### 핵심 규칙
- 대진표: `pdftotext -layout`. 조 헤더 `^\s*(\d{3})(?:-(\d+))?\s+(\S*부)\s+(\S+?)\s+(예|결)\s*$` + 레인 1~8행. '출전기록' 칸 = 실제로는 학년.
- 경기번호 백의 자리 = 일차 (MBC: 1xx 12/10, 2xx 12/11, 3xx 12/12, 4xx 12/13).
- 오전 = 첫 '출전자 없는 결승' 전까지, 이후 오후. 오전 '결'인데 출전자가 있으면 타임레이스 슬로우 조 → 오후 같은 부·종목(패스트)과 연결, 조 번호 통산.
- 시간 추정: 오전 09:00/오후 16:00 시작, 조당 50m 1.5 · 100m 2.5 · 200m 4 · 400m 7 · 800m 13 · 1500m 23분, 종목 간 +1분, 소집 = 출전 20분 전. **예상치**.
- 기록 출처: 대한수영연맹 → 대한체육회 경기결과 시스템 `result.sports.or.kr/SW`
  - 선수 검색 `POST /SW/INF500_3.do`(목록·페이지), 이력 `POST /SW/INF503.do` (`idNo`, `searchKeyword`, `classCd=" ('D2', 'E2', 'F2') "`, `pclassCd=SW`, `pageIndex=1`)
  - 이력 표 caption "대회참가이력", 대회 헤더 행 `colspan=7`, 날짜 빈칸 = 윗행과 같은 날, 라운드 전각 숫자(예선경기４).
- 동일인 판별: 이름+성별+출생년도(초 `연도-6-학년`, 중 `연도-12-학년`, 고 `연도-15-학년`)+시도+소속. 못 찾음/동명이인/소속 다름은 표에 표시.

## 2. 환경

- 클라우드 개인 환경 「seongil-swimteam-planner」: 허용 호스트 `korswim.co.kr`, `www.korswim.co.kr`, `result.sports.or.kr` (+패키지 매니저)
- 셋업 스크립트: `apt-get install -y fonts-nanum || (apt-get update && apt-get install -y fonts-nanum)` (새 세션에서 아직 미검증)
- 로컬에서 돌릴 때: Python3 + `requests`, `beautifulsoup4`; `pdftotext`(poppler); Node + `playwright` Chromium; 나눔 글꼴.

## 3. 결과물 (모두 저장소에 있음)

| 파일 | 내용 |
|---|---|
| `meets/2026-mbc/roster.json` | 우리 선수 7명 + 팀 일정표 대조 목록(14건) |
| `meets/2026-mbc/2026_MBC배_서울성일초_대회스케줄.pdf` (+`-1.png`, `-2.png`) | 7명 14건 스케줄. 팀 일정표와 14건 모두 일치 |
| `meets/2026-mbc/rankings/2026_MBC배_남자초등부_평영_50m·200m_PB_순위.pdf/.json/_전체.png` | 평영50 35명(32 기록, 3 기록없음), 평영200 23명(14 기록, 9 기록없음) |
| `meets/2026-mbc/heatsheets/2026_MBC배_3일차_대진표_PB.pdf/.json` | 3일차 7종목(301·302·316·321·323·354·357), 183명, 10쪽 |
| `reports/2026/손세담_2026_기록리포트.*` | 손세담 2026 시즌 기록 (MBC 전) |
| `reports/2026/손세담_성장리포트.*`, `_전체.png` | 손세담 성장 리포트 |
| `reports/2026/손세담_2026_전체대회리포트_MBC포함.pdf/.json` | **최신** 2026 7개 대회 전체 (MBC 포함) |
| `reports/2026/김주로_성장리포트.*`, `_전체.png` | 김주로(5학년) 성장 리포트 |
| `HANDOFF.md`, `수영대회_분석도구_인수인계서.pdf` | 도구 안내 (내부용) |
| `HANDOFF_공유용.md`, `수영대회_분석도구_안내서_공유용.pdf` | 이름·학교 뺀 공유용 |

## 4. 데이터에서 확인한 사실

- 우리 선수(서울성일초): 손세담, 김서하, 김주로, 손지인, 김지나, 김유나 + 손윤성(중2, PYD swim club)
- **손세담** (idNo 202602009682, 2016년생, 남자유년부). 2026 대회: 김천 → 광주 → 교보 → 꿈나무 → 회장배 → 광양만배 → MBC
  - 자유형50m: 첫 33.90(김천 3/13) → **31.44 PB (MBC 12/10 예선 6조, 12위)**, 2.46초 단축
  - 자유형100m PB 1:08.84 (광양만배 결승 11/8, 7위)
  - 접영50m PB 32.37 (광양만배 결승 11/7, 6위)
  - MBC 접영50m(12/12): 시스템에 **기록 빈칸**(미게시 또는 기권). 리포트에 "기록 없음"으로 표시됨
- **김주로**: 2015년생, 2025.7~2026.11 6개 대회 12경기, 유년부 → 초등부 전환
- **손윤성**: MBC 117 자유형1500 슬로우 2조 중 1조(4레인) — 시스템 기록 18:43.00; 321-2 자유형400 5조 중 2조(6레인), 400 PB 없음
- **김지나**: 323-4, 5조 중 4조
- **손루민**: 자유형200 PB 2:08.63 (꿈나무 결승 2026-08-22). MBC 208 7조 중 4조 4레인, 353 400m 패스트 5레인
- 3일차 대진표에서 시스템에 못 찾은 선수: 이예준, 유바르, 오동원 / 평영50 못 찾음: 김태우

## 5. 알려진 문제·주의

- 시간은 예상치. 대회 측 시간표가 있으면 그쪽 우선.
- 다른 대회 PDF가 섞여 올 수 있음 (광양만배 명단을 MBC로 받은 적 있음) → 표지 대회명 먼저 확인.
- 경기결과 시스템은 공공 사이트: 요청 사이 0.2초 휴식, 대량 조회 시 오래 걸림(183명 ≈ 30분+). 백그라운드 실행 시 타임아웃 넉넉히.
- 이력에 날짜 빈칸 행 있음 → `fetch_history`에서 처리됨. 선수별 조회 오류는 "조회 오류(...)"로 표시되고 계속 진행.
- 리포트에는 초등학생 실명·학교·출생년도 포함. 외부 공유는 공유용 문서 기준.
- 이 클라우드 컨테이너는 사라짐. 저장소에 있는 것만 유효.

## 6. 남은 일 (제안)

1. MBC 결과 전체가 시스템에 올라오면 손세담 리포트 재실행 (접영50 빈칸 확인) — `swimmer_report.py 손세담 서울성일초 2026 OUT --meet "MBC"`
2. 나머지 우리 선수(김서하, 손지인, 김지나, 김유나, 손윤성) 리포트 — 같은 스크립트
3. MBC 결과 반영해 우리 선수 대회 결과 요약(엑셀 정리 시 JSON의 `rows` 활용 가능: meet/date/event/round/heat/time/rank)
4. 작업 브랜치 `main` 병합(PR) — 사용자 요청 시에만
