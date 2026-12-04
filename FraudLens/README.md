# FraudLens — 출처 추적형 서류 처리 × 포트폴리오 사기 탐지

**한국어** | [English](README.en.md)

예측 노트 2번(출처 추적형 서류 처리)과 3번(대출 포트폴리오 단위 사기 탐지 에이전트)을 하나로 묶은 시제품. 같은 저장소의 자매 프로젝트: [SGFairLending](../README.md) (1번 × 5번).

> 에이전트는 여러 대출 기관에 걸친 패턴을 찾아 사건(case)으로 묶고 순위를 매기고 초안을 쓴다. **판정은 조사관만 한다.** 사건을 뒷받침하는 사실은 모두 원본 서류의 쪽·글자 위치나 시스템 기록에 연결되며, 근거가 확정되지 않은 사실이 남아 있으면 "사기 확정" 버튼이 잠긴다.

**라이브 데모:** https://sechan9999.github.io/Fannie/fraudlens/ (GitHub Pages, `main` 푸시마다 `.github/workflows/pages.yml`이 테스트 후 다시 빌드)

## 흐름

```
대출 기관 12곳의 서류 ─▶ 추출기(값 + 인용 + 위치 제안) ─▶ 검증기: CONFIRMED / ESTIMATED / UNSUPPORTED
                                                                │
       교차 기관 탐지기 4종 ◀────── UNSUPPORTED 값은 탐지에 쓰지 않음 ─┘
             │
       사건 묶기(union-find) ─▶ 점수·순위 ─▶ 에이전트 초안 ─▶ 조사관 앱 (출처 확인 → 판정 → 내보내기)
```

| 상태 | 뜻 | 앱에서 |
|---|---|---|
| CONFIRMED | 인용문이 원문 위치와 일치하고, 라벨이 맞고, 값이 같음 (또는 시스템 기록) | 초록 |
| ESTIMATED | 값은 있으나 인용이 없음 (추정) | 노랑, 조사관 확인 필요 |
| UNSUPPORTED | 인용은 있으나 원문이 다른 값을 말함 | 빨강, 탐지에서 제외 |
| HUMAN_VERIFIED | 조사관이 원문을 보고 메모와 함께 확인 | 파랑 (앱에서만 생성) |

## 탐지기

| 탐지기 | 패턴 | 단일 기관이 못 보는 이유 |
|---|---|---|
| SHARED_EMPLOYER | 검증 등록부에 없는 고용주 전화번호가 3개 이상 기관의 대출에 반복 | 각 기관엔 1–2건뿐 |
| MULTI_PRIMARY(_3PLUS) | 같은 차입자가 1년 안에 서로 다른 집 2채(3채 이상) 이상을 주거용으로 신청 | 기관마다 다른 집 한 채만 봄 |
| APPRAISAL_OUTLIER | 같은 감정평가사가 AVM보다 15% 넘게 높게 평가한 건이 3건 이상 | 기관별로 흩어짐 |
| DUPLICATE_PAYSTUB | 다른 차입자들이 같은 고용주·지급일·기본급·누적액의 급여명세 제출 | 같은 서식이 다른 기관에 제출됨 |

합성 데이터에는 실제 사기 고리 13개와 **겉보기에 비슷한 정상 사례**를 함께 넣었다: 등록부에 없는 작은 정상 고용주, 이직으로 인한 주거 2회, 같은 집 재융자, 공격적이지만 정직한 감정평가사, 대형 고용주의 노조 임금표(같은 급여명세가 정상). 대형 고용주의 중복 급여명세는 가중치를 낮춘다.

## 판정 기준 / Decision criteria

판정은 세 층이다. 추출 값마다 근거 상태를, 탐지기와 점수가 사건의 검토 순위를, 조사관이 사기 여부를 정한다. **에이전트는 사기를 판정하지 않는다.**
There are three layers: each extracted value gets an evidence status, detectors and a score rank cases for review, and the investigator decides fraud. **The agent never decides fraud.**

### 1. 추출 값의 근거 상태 / Evidence status per extracted value

| 상태 Status | 기준 (KO) | Criterion (EN) | 탐지에 사용 Used in detection |
|---|---|---|---|
| CONFIRMED | 인용문이 원문 위치와 일치하고, 라벨이 맞고, 값이 같음 (또는 시스템 기록) | Quote matches the source span, label matches, value equal (or a system record) | 예 Yes |
| ESTIMATED | 값은 있으나 인용이 없음 | Value present but no citation | 예, 조사관 확인 필요 Yes, needs investigator check |
| UNSUPPORTED | 인용은 있으나 원문이 다른 값을 말함 | Citation present but the source says a different value | 아니오 No |
| HUMAN_VERIFIED | 조사관이 원문을 보고 메모(5자 이상)와 함께 확인 | Investigator checked the source and left a note (5+ chars) | 앱에서만 생성 App only |

### 2. 사건 탐지와 점수 / Case detection and score (`fraudlens/detect.py`)

| 탐지기 Detector | 조건 (KO) | Condition (EN) | 가중치 Weight |
|---|---|---|---|
| SHARED_EMPLOYER | 등록부에 없는 고용주 전화번호가 3곳 이상 기관, 3건 이상 대출에 반복 | Unregistered employer phone on 3+ loans across 3+ lenders | 3.0 |
| MULTI_PRIMARY / _3PLUS | 같은 차입자가 1년 안에 서로 다른 집 2채 / 3채 이상을 주거용으로 신청 | Same borrower claims 2 / 3+ different homes as primary residence within a year | 1.5 / 4.0 |
| APPRAISAL_OUTLIER | 같은 감정평가사가 AVM의 115%를 넘게 평가한 건이 3건 이상 | Same appraiser values 3+ properties above 115% of AVM | 2.5 |
| DUPLICATE_PAYSTUB | 다른 차입자들이 같은 고용주·지급일·기본급·누적액의 급여명세 제출 (대출 20건 이상 대형 고용주는 ×0.3) | Different borrowers submit identical paystubs (×0.3 for employers with 20+ loans) | 3.0 |

- 점수 = Σ 가중치 × (1 + ln 강도) × (1 + 0.15 × (관련 기관 수 − 1)). 여러 기관에 걸칠수록 높다. / Score = Σ weight × (1 + ln strength) × (1 + 0.15 × (lenders − 1)); spanning more lenders scores higher.
- 점수 4.0 이상은 **검토 대기열**, 미만은 **모니터링**(판정 불필요, 빌드마다 재평가). / Score ≥ 4.0 goes to the **review queue**; below goes to **monitoring** (no decision needed, re-scored every build).

### 3. 조사관 판정 / Investigator decision (app)

| 판정 Decision | 조건 (KO) | Condition (EN) |
|---|---|---|
| Confirm fraud | 모든 근거 사실이 CONFIRMED 또는 HUMAN_VERIFIED일 때만 버튼이 열림 | Enabled only when every supporting fact is CONFIRMED or HUMAN_VERIFIED |
| False positive | 언제든 가능 | Always available |
| Need more info | 언제든 가능 | Always available |

- 모든 판정에 메모 10자 이상이 필요하다. / Every decision needs a note of at least 10 characters.
- 기준선 4.0과 가중치는 이 합성 데이터에 맞춘 예시값이다. 실제로는 조사관 판정이 쌓인 뒤 다시 정해야 한다. / The 4.0 threshold and weights are illustrative values fitted to this synthetic data; recalibrate on real investigator decisions.

## 실행

`FraudLens` 폴더에서 실행한다.

```powershell
cd FraudLens
python -m fraudlens build --out out
python -m pytest -q
python -m fraudlens score decisions.json --truth out/truth.json
```

`out/app.html`을 브라우저로 연다(서버 불필요). 판정은 브라우저 localStorage에 저장되고 "Export decisions"로 `decisions.json`을 내려받는다. `truth.json`은 평가 전용이며 앱에는 들어가지 않는다(테스트로 확인).

실제 모델: `python -m fraudlens build --model oai:<model> --n 100 --out out_live`. OpenAI 호환 엔드포인트를 쓰며 환경 변수는 `FRAUDLENS_BASE_URL`, `FRAUDLENS_API_KEY`, `FRAUDLENS_MODEL_VERSION`. 서류 한 쪽에 한 번(대출당 3번) 호출해 그 서류의 필드를 모두 받는다. 응답의 ```` ```json ```` 울타리와 앞뒤 설명은 무시하고, 인용은 코드가 원문에서 찾는다(공백·대소문자 차이 허용). 같은 인용이 여러 번 나오면 그 필드 라벨이 있는 줄을 고르고, 고를 수 없으면 인용 없음(ESTIMATED)으로 둔다. 실제 문서로는 아직 검증하지 않았다.

## 합성 데이터 (seed=7, 대출 1,588건)

`python -m fraudlens build` 기본값(`--seed 7 --n 1400`)으로 **대출 1,588건**을 만든다. 건마다 서류 3쪽(대출 신청서 요약, 급여명세, 감정평가서 요약)이라 **총 4,764쪽**이다. 대출은 12개 기관(LND01–LND12)에 121–146건씩 흩어져 있고, 신청일은 2026-01-15–12-17. 아래 수치는 `fraudlens/synth.py`의 `generate(7, 1400)` 결과를 직접 집계한 값이다.

**구성**

| 묶음 | 대출 수 | 내용 |
|---|---|---|
| 일반 대출 | 1,400 | 무작위 프로필 |
| 사기 고리 13개 | 60 (3.8%) | 가짜 고용주 4개 고리 22건 · 주거 용도 사기 4개 12건 · 감정가 부풀리기 2개 16건 · 급여명세 템플릿 재사용 3개 10건. 고리 크기 3–9건, 각 고리는 3–5개 기관에 나뉨 |
| 정상이지만 비슷한 대출 | 128 (8.1%) | 등록부에 없는 작은 고용주 32 · 이사(주거 2채, 7–9개월 간격) 24 · 재융자(같은 주소 2번) 24 · 감정가가 높은 정상 감정평가사 36 · 노조 임금표로 급여명세가 같은 대기업 직원 12 |

일부러 정상 유사 사례를 사기보다 두 배 넣어, 단순 규칙이면 거짓 양성이 나오도록 했다.

**범주형 변수**

| 변수 | 분포 |
|---|---|
| 주거 용도 | Primary Residence 1,360 (85.6%) · Investment Property 228 (14.4%) |
| 고용주 등록부에 있음 | 1,268 (79.8%) · 없음 320 (20.2%) |
| 서류 품질 | digital 1,285 (80.9%) · scan 303 (19.1%) |
| 고용주 유형 | 대기업 6곳 39.5% · 작은 고용주 60.5% |
| 고유 개체 수 | 차입자 1,556 · 고용주 303 · 감정평가사 122 · 물건 주소 1,576 |

**수치형 변수**

| 변수 | 평균 | 표준편차 | 최소 | 25% | 중앙값 | 75% | 최대 |
|---|---|---|---|---|---|---|---|
| 대출금 ($) | 303,380 | 85,180 | 150,000 | 232,000 | 301,000 | 379,000 | 450,000 |
| AVM 시세 ($) | 380,304 | 110,029 | 168,000 | 290,250 | 373,500 | 474,000 | 634,000 |
| 감정가 ($) | 382,219 | 112,080 | 154,000 | 292,250 | 376,000 | 473,000 | 711,000 |
| 감정가 / AVM | 1.006 | 0.060 | 0.818 | 0.969 | 1.003 | 1.040 | 1.390 |
| 대출금 / AVM (LTV) | 0.802 | 0.057 | 0.700 | 0.753 | 0.802 | 0.851 | 0.901 |
| 2주 기본급 ($) | 3,225 | 1,180 | 764 | 2,376 | 3,023 | 3,815 | 8,825 |
| 연환산 기본급 ($) | 83,842 | 30,689 | 19,862 | 61,763 | 78,592 | 99,178 | 229,454 |
| 올해 누적 총급여 ($) | 34,882 | 24,190 | 195 | 16,105 | 31,301 | 48,735 | 156,254 |
| 급여명세 경과일 | 14.3 | 6.7 | 3 | 9 | 14 | 20 | 25 |

- 감정가가 AVM × 1.15를 넘는 대출은 24건이다. 감정가 부풀리기 고리(AVM × 1.2–1.4) 16건과 일부 정상 건이 섞여 있어, 한 건만 보고는 구분되지 않는다.
- 가짜 고용주 고리의 기본급은 일반보다 1.6–2.2배 부풀려 있다.

**추출 결과** (`extract_all`, seed 11): 대출당 사실 17개(서류에서 추출 14개 + 시스템 기록 3개), 모두 26,996개. CONFIRMED 26,505 (98.2%) · ESTIMATED 256 (0.9%) · UNSUPPORTED 235 (0.9%). 서류 추출 값만 보면 근거 없는 비율은 2.2%다(아래 결과 표).

## 결과 (seed=7, 대출 1,588건, 기관 12곳, 합성 데이터)

| 지표 | 값 |
|---|---|
| 근거 없는 추출 값 비율 (아이디어 2의 12개월 지표) | 전체 2.2% · 스캔 8.5% · 디지털 0.7% |
| 사건 수 | 38 |
| 상위 10건 정밀도 / 거짓 양성 비율 (아이디어 3의 지표, 조사관이 정답대로 판정한다고 가정) | 90% / 10% |
| 상위 20건 정밀도 / 고리 재현율 | 50% / 77% |
| 상위 30건 고리 재현율 | 92% (12/13) |
| 상위 사기 사건 중 단일 기관 데이터로는 보이지 않는 비율 | 100% (seed 7) |

### 검토 대기열과 모니터링

점수가 기준선(`--review-threshold`, 기본 4.0) 이상인 사건만 검토 대기열에 올리고, 나머지는 **모니터링**으로 둔다. 모니터링 사건은 판정이 필요 없고, 빌드할 때마다 다시 점수를 매겨 새 대출이 붙어 기준선을 넘으면 검토 대기열로 올라간다. 조사관은 앱에서 "Monitoring"을 골라 언제든 열어 볼 수 있다.

| 지표 (seed 7) | 값 |
|---|---|
| 검토 대기열 / 모니터링 | 22 / 16건 |
| 조사관 검토량 감소 | 42% |
| 검토 대기열의 사기 고리 재현율 | 92% (기준선 없을 때와 같음) |
| 모니터링으로 간 실제 사기 사건 | 0건 |

주의: 4.0은 이 합성 데이터의 점수 분포를 보고 정한 값이다. 같은 데이터에 맞춘 기준선이라 성능이 낙관적이다. 실제로는 조사관 판정이 쌓인 뒤 그 판정으로 다시 정해야 한다. 또 고리의 대출 일부가 추출 오류로 빠지면 점수가 기준선 아래로 내려갈 수 있다(예: 주거 3채 고리가 2채로 보이면 2.92점). 모니터링 재평가는 이 위험을 줄이지만 없애지는 않는다.

관찰:
- **놓친 고리 1개(OCC-3)의 원인은 추출 근거 부족이다.** 3건 중 한 건은 차입자 ID가, 다른 한 건은 주소가 UNSUPPORTED여서 연결이 끊겼다. 근거 없는 추출은 감사 문제일 뿐 아니라 탐지 재현율을 직접 깎는다.
- 상위 11–20위 거짓 양성은 대부분 "등록부에 없는 작은 정상 고용주"다. 조사관 판정이 쌓이면 이 유형의 가중치를 조정할 수 있다.
- 감정평가 고리처럼 규모가 크면 한 기관에 3건 이상 몰려 단일 기관도 볼 수 있다(seed 3 테스트에서 확인). "교차 기관 전용" 표시는 이를 사건별로 계산한다.

## 한계 (사실과 가정 구분)

- 데이터, 기관, 고용주, 차입자는 모두 합성이다. 실제 패니매 데이터·탐지 규칙·임계값을 반영하지 않는다.
- 추출기는 LLM의 실패 유형(인용 누락, 숫자 오독)을 흉내 내는 시뮬레이터다. 실제 모델 연결은 다음 단계.
- 정밀도·재현율은 합성 정답 기준이다. 실제 운영에서는 조사관 판정이 정답이며, 12개월 지표는 `score` 명령으로 그 판정에서 계산한다.
- 차입자 ID는 토큰화 값을 가정한다. 실제 교차 기관 매칭은 개인정보 처리 근거와 격리 설계(해시·접근 통제)가 먼저다.

## 다음 단계

1. UNSUPPORTED 핵심 필드(차입자 ID, 주소, 전화)를 재추출·사람 확인 대기열로 보내 재현율 회복 측정
2. 조사관 판정을 학습해 탐지기 가중치 보정 (작은 정상 고용주 거짓 양성 감소)
3. 실제 모델 추출기 연결 후 근거 없는 추출 비율을 모델별로 비교
4. 판정·확인 기록을 감사 기록 계층(아이디어 6)으로 저장
