# 수영대회 분석 도구 인수인계서

서울성일초 수영팀이 대회 때 쓰는 분석 도구 모음입니다. 대진표(출전선수명단) PDF와 대한체육회 경기결과 시스템을 이용해 아래 네 가지를 만듭니다.

| 만드는 것 | 내용 | 스크립트 |
|---|---|---|
| 대회 스케줄표 | 선수별 날짜·종목·조·레인, 예상 소집·출전 시간, 해당 종목 1조 소집 시간 | `swim_schedule.py` |
| 시즌 기록 리포트 | 한 선수의 한 해 종목별·대회별 기록 | `swimmer_report.py` |
| 성장 리포트 | 한 선수의 전체 대회·전 종목 기록 변화, 경신 횟수, 경향 | `growth_report.py` |
| 종목 PB 순위표 | 대진표 한 종목 출전 선수 전원의 PB 순위, 기록 없는 선수는 하단 가나다순 | `event_ranking.py` |

모든 결과는 PDF와 이미지(PNG)로 나옵니다. 이미지는 한 장짜리(`_전체.png`)도 있어 카톡으로 보내기 좋습니다.

---

## 1. 구성

### 저장소

- GitHub: `kuma6454-cell/seongil-swimteam-planner`
- 작업 브랜치: `claude/mbc-swimming-championship-bracket-0nw6hq` (아직 `main`에 합치지 않음)

```
.claude/skills/swim-meet-schedule/   ← Claude Code 스킬 (저장소를 열면 자동으로 쓰임)
  SKILL.md                           ← 스킬 설명서: 언제·어떻게 쓰는지
  scripts/swim_schedule.py           ← 대진표 → 스케줄표
  scripts/swimmer_report.py          ← 시즌 기록 리포트 (+ 공통 함수: 기록 조회)
  scripts/growth_report.py           ← 성장 리포트
  scripts/event_ranking.py           ← 종목 PB 순위표
meets/2026-mbc/                      ← 2026 MBC배 자료
  roster.json                        ← 우리 팀 선수 명단과 팀 일정표(대조용)
  2026_MBC배_서울성일초_대회스케줄.pdf / -1.png / -2.png
  rankings/                          ← 남자초등부 평영 50m·200m PB 순위
reports/2026/                        ← 손세담·김주로 기록·성장 리포트
```

### 스킬, 프롬프트, 플러그인

- **스킬:** `swim-meet-schedule` 하나입니다. 저장소 안(`.claude/skills/`)에 있어서, 이 저장소를 Claude Code로 열면 따로 설치하지 않아도 Claude가 읽고 씁니다.
- **프롬프트:** 이 작업을 위해 따로 넣은 시스템 프롬프트나 `CLAUDE.md`는 없습니다. 작업 방법은 모두 `SKILL.md`에 적혀 있습니다.
- **플러그인·커넥터:** 필수는 없습니다. 차트 모양은 Claude Code 기본 데이터 시각화 지침을 참고했지만, 결과물에는 영향 없이 스크립트 안에 들어 있습니다.

---

## 2. 다른 사람이 쓰려면

### 2-1. Claude Code(웹 또는 데스크톱)에서 쓰기 (권장)

1. **GitHub 권한:** 저장소 소유자가 협업자로 초대합니다. 본인 계정에서 Claude GitHub App이 이 저장소에 접근할 수 있어야 푸시가 됩니다 (https://github.com/apps/claude/installations/select_target).
2. **클라우드 환경 만들기:** Claude Code 환경 설정에서 개인 환경을 하나 만들고 아래처럼 설정합니다.
   - **네트워크:** Limited로 두고, 허용 호스트에 `result.sports.or.kr`, `www.korswim.co.kr`, `korswim.co.kr`를 넣습니다. 패키지 매니저 허용은 켭니다.
   - **셋업 스크립트:** 한글 글꼴을 설치합니다.
     ```bash
     apt-get install -y fonts-nanum || (apt-get update && apt-get install -y fonts-nanum)
     ```
3. 저장소와 위 환경을 골라 새 세션을 시작하고, 아래 예시처럼 요청합니다.

### 2-2. 내 컴퓨터에서 직접 돌리기

필요한 것은 Python 3.10 이상(`requests`, `beautifulsoup4`), `pdftotext`(poppler-utils), Node.js와 `playwright`(Chromium), 한글 글꼴(나눔)입니다.

```bash
pip install requests beautifulsoup4
npm install -g playwright && npx playwright install chromium
# macOS: brew install poppler   /  Ubuntu: apt-get install -y poppler-utils fonts-nanum
```

---

## 3. 요청 예시 (Claude Code에 그대로 쓰면 됨)

| 하고 싶은 일 | 요청 예시 |
|---|---|
| 대회 스케줄표 | (대진표 PDF와 팀 일정표 이미지 첨부) "대진표 확인해서 우리 선수 조·레인 체크하고 날짜별 소집/출전 시간 스케줄표 PDF로 만들어줘" |
| 타임레이스 포함 | "손윤성(중2) 자유형 400·1500 추가. 오전 슬로우/오후 패스트 통합해서 정렬해줘" |
| 시즌 기록 리포트 | "서울성일초 손세담 26년도 출전 대회 종목별·대회별 기록 리포트" |
| 성장 리포트 | "같은 학교 5학년 김주로 성장 리포트" |
| 한 장 이미지 | "파일 내용 한 번에 볼 수 있게 한 파일로 연결해줘" |
| 종목 순위표 | "남초 평 50, 평 200 대진표 선수들 PB 확인해서 순위표. 기록 없는 선수는 하단에 기록없음, ㄱㄴㄷ순" |

### 직접 실행할 때

```bash
S=.claude/skills/swim-meet-schedule/scripts

# 스케줄표: roster.json에 선수 이름, 날짜(경기번호 백의 자리 → 날짜), 예선/결승 시작 시각을 적고 실행
python3 $S/swim_schedule.py 대진표.pdf meets/2026-mbc/roster.json out/

# 시즌 기록 리포트 / 성장 리포트 (--schedule을 주면 이번 대회 출전 종목과 비교)
python3 $S/swimmer_report.py 손세담 서울성일초 2026 reports/2026 --schedule out/schedule.json
python3 $S/growth_report.py  김주로 서울성일초 reports/2026 --schedule out/schedule.json

# 종목 PB 순위표 (경기번호 여러 개 가능)
python3 $S/event_ranking.py 대진표.pdf out/rankings 203 316 --year 2026 --highlight 서울성일초 \
  --title "2026 MBC배 남자초등부 평영 50m·200m PB 순위"
```

---

## 4. 작동 방식과 주의할 점

**대진표 읽기**

- 대회 측 `경영 출전선수명단` PDF의 `101-3 남자유년부 자유형50m 예` 같은 조 표시와 레인 1~8 행을 읽습니다. 다른 형식의 대진표는 먼저 확인이 필요합니다.
- 다른 대회 명단이 올라오는 일이 있으니(예: 광양만배 명단을 MBC배로 착각), 표지 대회명을 먼저 확인합니다.
- '출전기록' 칸에 실제로는 학년이 적혀 있습니다.

**스케줄 시간은 예상치입니다**

- 오전 09:00, 오후 16:00부터 경기번호 순서로 조당 시간(50m 1.5분, 100m 2.5분, 200m 4분, 400m 7분, 1500m 23분)을 쌓아서 계산합니다.
- 소집 시각은 출전 20분 전으로 정했습니다.
- 대회 측 시간표가 나오면 그 시각을 우선합니다.

**타임레이스(400m·800m·1500m)**

- 오전 슬로우 조와 오후 패스트 조를 묶어 "전체 N개 조 중 n조"로 셉니다. 슬로우 1조부터 번호를 매기고 패스트 조가 마지막입니다.

**기록 조회**

- 대한수영연맹 홈페이지의 '대회결과'는 대한체육회 경기결과 시스템(result.sports.or.kr/SW)으로 연결됩니다. 선수 검색 → 기록확인(대회참가이력)을 읽습니다.
- 이 시스템에 없는 시·구 대회 기록은 빠집니다.
- 선수는 이름, 출생년도(학년으로 계산), 시도, 소속으로 구분합니다. 못 찾거나 동명이인이면 표에 그렇게 표시합니다.
- 경기결과 시스템은 공공 사이트이므로 한 번에 수십 명 정도만 천천히 조회합니다. 스크립트가 요청 사이에 잠깐씩 쉽니다.

**성장 분석 문구**

- 기록에서 읽히는 경향만 적었습니다. 훈련 판단은 지도자와 함께 확인합니다.

**개인정보**

- 리포트에는 초등학생 선수의 이름, 학교, 출생년도, 기록이 들어 있습니다. 공개 사이트 자료이지만, 팀과 학부모 외에 공유할 때는 당사자 동의를 받는 것이 좋습니다.

---

## 5. 지금까지 만든 결과물 (2026 MBC배, 2026.12.10~12.13)

- **대회 스케줄표:** 7명, 14건. 팀 일정표와 14건 모두 일치합니다.
  - 손세담, 김서하, 김주로, 손지인, 김지나, 김유나, 손윤성(PYD swim club)
- **손세담:** 2026 시즌 기록 리포트, 성장 리포트 (6개 대회, 19경기)
- **김주로:** 성장 리포트 (2025.7~2026.11, 6개 대회, 12경기)
- **남자초등부 평영 PB 순위표:** 50m 35명, 200m 23명

### 다음에 할 수 있는 일

- MBC배 결과가 시스템에 올라오면 성장 리포트를 다시 실행해 반영합니다.
- 다른 선수의 리포트와 다른 종목의 순위표를 같은 방법으로 만듭니다.
- 작업 브랜치를 `main`에 합칩니다 (PR 생성).
