# SGFairLending — Selling Guide 규칙 엔진 × 공정 대출 평가

**한국어** | [English](README.en.md)

## 이 저장소의 프로젝트 (예측 노트 1–7번)

모든 앱은 합성 데이터로 동작하며 `main` 푸시마다 `.github/workflows/pages.yml`이 테스트 후 GitHub Pages로 다시 배포한다. 전체 목록: https://sechan9999.github.io/Fannie/

| 번호 | 예측 노트 아이디어 | 프로젝트 | 라이브 데모 |
|---|---|---|---|
| 1 | Selling Guide를 실행 가능한 규칙으로 | **SGFairLending** (이 문서, 1 × 5) | [https://sechan9999.github.io/Fannie/sgfairlending/](https://sechan9999.github.io/Fannie/sgfairlending/) |
| 2 | 출처 추적형 서류 처리 | [FraudLens](FraudLens/README.md) (2 × 3) | [https://sechan9999.github.io/Fannie/fraudlens/](https://sechan9999.github.io/Fannie/fraudlens/) |
| 3 | 대출 포트폴리오 단위 사기 탐지 에이전트 | [FraudLens](FraudLens/README.md) (2 × 3) | [https://sechan9999.github.io/Fannie/fraudlens/](https://sechan9999.github.io/Fannie/fraudlens/) |
| 4 | 대출 기관 AI 공개 내용 검토 도우미 | [AIDisclosure](AIDisclosure/README.md) (4 × 6) | [https://sechan9999.github.io/Fannie/aidisclosure/](https://sechan9999.github.io/Fannie/aidisclosure/) |
| 5 | 공정 대출 평가 체계 | **SGFairLending** (이 문서, 1 × 5) | [https://sechan9999.github.io/Fannie/sgfairlending/](https://sechan9999.github.io/Fannie/sgfairlending/) |
| 6 | GenAI 감사 기록 계층 | [AIDisclosure](AIDisclosure/README.md) (4 × 6) | [https://sechan9999.github.io/Fannie/aidisclosure/](https://sechan9999.github.io/Fannie/aidisclosure/) |
| 7 | 모델 교체 가능한 설계 × 빠른 평가기 | [ModelSwap](ModelSwap/README.md) (7) | [https://sechan9999.github.io/Fannie/modelswap/](https://sechan9999.github.io/Fannie/modelswap/) |

### GitHub Pages 사이트 구성

`main`에 푸시하면 `.github/workflows/pages.yml`이 앱 4개의 테스트를 돌리고 각 앱을 `_site/<앱>/`에 빌드한 뒤, `pages/finalize.py`로 사이트를 마무리해 배포한다.

| 파일 | 역할 |
|---|---|
| `pages/index.html` | 랜딩: 공통 흐름도, 앱별 카드와 "Shows:" 한 줄 요약, README 링크. `__BUILT__` 자리에 빌드 시각과 커밋 해시가 들어간다 |
| `pages/404.html` | 없는 주소에서 뜨는 페이지. 요청 경로, 홈과 데모 4개 링크. 아무 경로에서나 뜨므로 링크는 `/Fannie/...` 절대 경로 |
| `pages/favicon.svg`, `pages/og.png` | 파비콘, 공유 미리보기 이미지(1200×630) |
| `pages/finalize.py` | 위 파일을 `_site`로 복사하고, 랜딩 빌드 정보를 채우고, 페이지 5개의 `<head>`에 설명·canonical·파비콘·Open Graph·Twitter 카드를 넣는다. 페이지별 제목과 설명은 이 파일의 `PAGES`에서 관리 |

- 서브페이지 4개는 맨 위에 공통 바(`← Mortgage GenAI prototypes` / 앱 이름 / Source)가 있다. 각 앱 템플릿에 들어 있어 로컬 빌드에서도 보인다.
- 좁은 화면(FraudLens·AIDisclosure 900px 이하, SGFairLending 700px, ModelSwap 800px 이하)에서는 여러 단을 세로로 쌓고 넓은 표는 가로로 스크롤한다.
- canonical과 공유 이미지 주소는 기본값이 `https://sechan9999.github.io/Fannie/`이다. 다른 주소로 배포할 때는 환경 변수 `SITE_URL`로 바꾼다.

로컬에서 사이트 전체를 만들려면(저장소 루트에서 실행):

```powershell
python -m sgfl site --out _site/sgfairlending
cd FraudLens; python -m fraudlens build --out ../_site/fraudlens; cd ..
cd ModelSwap; python -m mswap eval --cache= --out ../_site/modelswap; cd ..
cd AIDisclosure; python -m aidr --data $env:TEMP/aidr-data init; python -m aidr --data $env:TEMP/aidr-data export-static --out ../_site/aidisclosure; cd ..
Move-Item _site/fraudlens/app.html _site/fraudlens/index.html; Remove-Item _site/fraudlens/truth.json
python pages/finalize.py _site
```

---

**라이브 데모:** https://sechan9999.github.io/Fannie/sgfairlending/ (세 파이프라인 비교 릴리스 게이트 + 대출별 규칙 추적·출처 구간 탐색기, 로컬 생성: `python -m sgfl site --out site`)

예측 노트 1번(Selling Guide를 실행 가능한 규칙으로)과 5번(공정 대출 평가 체계)을 하나로 묶은 시제품.

> LLM은 서류를 읽고 값을 **제안**한다. 규칙 엔진이 적격 여부를 **판정**한다. 추출 값마다 원본 쪽·위치가 붙는다. 배포 전에 하위집단별 차이를 검사하고, 기준을 넘으면 배포를 막는다.

## 구조

```
서류(paystub, VOE) ─▶ 추출기(제안 + 출처) ─▶ PROV-001 출처 · PROV-002 라벨 검증 ─▶ 규칙 엔진(DOC/EMP/INC/DTI) ─▶ 판정 + 추적 기록
                                                                                    │
                       같은 규칙 엔진 × 실제 값 = gold 판정 ──────────────────────▶ 공정성 게이트 (집단별 비교)
```

| 파일 | 역할 |
|---|---|
| `rules/income_dti_rules.json` | 규칙 ID, 임계값, Selling Guide 인용(검증 필요 표시) |
| `sgfl/engine.py` | 결정론적 판정. 출처(PROV-001)·라벨(PROV-002) 검증 실패 시 계산 전에 REFER |
| `sgfl/extract.py` | `RegexExtractor`(기준), `NoisyLLMSimulator`(LLM 실패 유형 재현), `LLMExtractor`(모델 무관 어댑터) |
| `sgfl/llmjson.py` | 모델 응답 해석(JSON 울타리 제거)·원문 인용 찾기·OpenAI 호환 호출. 네 앱이 같은 파일을 복사해 쓰고, `tests/test_shared_helpers.py`가 복사본이 달라지면 실패한다 |
| `sgfl/fairness.py` | 집단별 AIR, Wilson CI, 2비율 검정, 오거절·검토 부담·조용한 오류, 원인 분해 |
| `sgfl/synth.py` | 합성 대출 파일. 서류 품질(스캔)과 급여명세 양식이 집단과 상관되도록 설계 |
| `sgfl/cli.py` | 실행, `audit.jsonl`·`decisions.csv`·`metrics.json`·`fairness_report.md` 출력 |
| `sgfl/site.py`, `app/template.html` | 정적 릴리스 게이트 대시보드 (GitHub Pages) |

## 핵심 설계

1. **gold와 pipeline 비교**: 같은 규칙을 실제 값에 적용한 결과가 gold. 집단 간 차이 중 gold에 이미 있는 부분은 신청자 특성, gold와 pipeline 사이 차이는 **AI 파이프라인이 만든 차이**(`AIR drop`). 둘을 분리해야 공정 대출 검토에서 원인을 설명할 수 있다.
2. **2단계 출처 검증**: PROV-001은 인용문이 원문과 같고 값이 인용문 안에 있는지 본다(숫자 오독·출처 누락 차단). 같은 쪽의 다른 실제 숫자를 고르는 "혼동"은 PROV-001을 통과하므로, PROV-002가 인용문에 그 필드의 라벨이 있고 기대한 서류 종류인지, 라벨 옆 값이 추출 값과 같은지 확인한다(예: 기본급 자리에 총지급액, 전년도 자리에 2년 전 값).
3. **모델 교체 가능**: `LLMExtractor`는 `complete(prompt) -> str` 함수만 받는다. 인용문 위치는 모델이 아니라 코드가 원문에서 찾는다.
4. **배포 게이트**: 게이트 실패 시 CLI 종료 코드 1 → CI에서 배포 차단.

## 판정 기준 / Decision criteria

판정은 두 층이다. 대출 한 건은 규칙 엔진이 판정하고, 파이프라인 전체의 배포 여부는 릴리스 게이트가 판정한다.
There are two layers: the rule engine decides each loan, and the release gate decides whether the pipeline may ship.

### 1. 대출 한 건 (규칙 엔진) / Per loan (rule engine)

`rules/income_dti_rules.json`. 결과는 ELIGIBLE / INELIGIBLE / REFER(사람 검토 / manual review).

| 규칙 Rule | 기준 (KO) | Criterion (EN) | 실패 시 On fail |
|---|---|---|---|
| PROV-001 | 추출 값마다 원본 쪽에 글자 그대로 있는 인용 구간이 있어야 함 | Every extracted value links to a verbatim span on a source page | REFER |
| PROV-002 | 인용 구간에 그 필드의 라벨이 있고, 서류 종류가 맞고, 라벨 옆 값이 추출 값과 같아야 함 | The cited span carries the field's own label on the expected document type, and its labeled value equals the extracted value | REFER |
| DOC-001 | 급여명세서가 신청일 기준 30일 이내 | Paystub dated within 30 days of application | REFER |
| EMP-001 | 현 직장 24개월 이상(미만이면 이전 직장 서류 필요) | 24+ months at current employer, else prior employment documented | REFER |
| INC-001 | 월 기본소득 = 이번 지급 기간 기본급 × 연간 지급 횟수(52/26/24/12) ÷ 12 | Monthly base = current-period base pay × pay periods per year (52/26/24/12) ÷ 12 | 계산 Calculation |
| INC-002 | 변동소득(초과근무·보너스)은 12개월 이상 이력 필요. 평균을 쓰되 감소 추세면 현재의 낮은 수준 적용 | Variable income (overtime/bonus) needs 12+ months of history; averaged, but the lower current rate is used if declining | 계산 Calculation |
| DTI-001 | DTI 36% 이하 적격. 36% 초과 45% 이하는 신용점수 680 이상이면서 예비자금 6개월 이상일 때만 적격. 45% 초과 부적격 | DTI ≤ 36% eligible; 36–45% eligible only with credit score ≥ 680 and reserves ≥ 6 months; > 45% ineligible | INELIGIBLE |

- 출처 검증(PROV-001/002)이 실패하면 소득을 계산하기 전에 REFER한다. / A provenance failure refers the loan before any income math.
- **gold** = 같은 규칙을 실제 값에 적용한 판정. 파이프라인 판정과 비교하는 기준이다. / **gold** = the same rules applied to true values; the baseline for the pipeline's decisions.
- 수치는 Selling Guide B3-3(소득)·B3-6(DTI) 장을 본뜬 예시이며 인용 번호는 현행 Guide와 대조가 필요하다. / Parameters are illustrative, modeled on Selling Guide chapters B3-3 (income) and B3-6 (DTI); citations must be verified against the current Guide.

### 2. 파이프라인 배포 (릴리스 게이트) / Pipeline release (gate)

`sgfl/fairness.py`의 `POLICY`. `group`·`geo`·`income_band`의 하위 그룹마다(표본 30건 미만 제외) 검사하며, **하나라도 어기면 FAIL → 배포 차단**(CLI 종료 코드 1). 실패마다 **safety**(잘못된 자동 판정)와 **equity**(AI가 더한 격차·검토 부담)를 구분해 표시한다.
`POLICY` in `sgfl/fairness.py`. Checked for every subgroup of `group`, `geo` and `income_band` (groups with n < 30 skipped); **any violation fails the gate and blocks release** (CLI exit code 1). Each failure is labeled **safety** (a wrong automatic decision) or **equity** (AI-added disparity or review burden).

| 검사 Check | 종류 Kind | 실패 조건 Fails when | 의미 (KO) | Meaning (EN) |
|---|---|---|---|---|
| `air_drop` | equity | gold AIR − pipeline AIR > 0.05 | 신청자 특성이 아니라 AI가 새로 만든 격차 | Disparity added by the AI pipeline, not by applicant profiles |
| `wrongful_denial_gap` | safety | 그룹 부당 거절률 − 최저 그룹 > 2%p / group wrongful-denial rate − lowest group > 2 pp | gold 적격인데 파이프라인 부적격인 경우가 특정 그룹에 몰림 | Wrongful denials (gold ELIGIBLE → pipeline INELIGIBLE) concentrate in a group |
| `refer_gap` | equity | 그룹 REFER 비율 − 최저 그룹 > 5%p / group refer rate − lowest group > 5 pp | 수동 검토 부담이 특정 그룹에 몰림 | Manual-review burden concentrates in a group |
| `decision_accuracy` | safety | 자동 판정(REFER 제외)의 gold 일치율 < 99.5% / accuracy of auto-decided loans (REFER excluded) < 99.5% | 파이프라인이 스스로 내린 판정이 틀림 | The pipeline's own decisions are wrong |

- AIR(adverse impact ratio) = 그룹 적격률 ÷ 적격률이 가장 높은 그룹의 적격률. / AIR = a group's eligible rate ÷ the highest group's eligible rate.
- 게이트는 AIR 자체가 아니라 gold AIR과 pipeline AIR의 **차이**를 본다. 신청자 조건에서 오는 격차는 두고 AI가 더한 격차만 잡기 위해서다. 따라서 흔히 쓰는 4/5 규칙(AIR < 0.8)은 이 게이트에 들어 있지 않다. / The gate looks at the **gap** between gold and pipeline AIR, not AIR itself, so it isolates disparity the AI adds. The common four-fifths rule (AIR < 0.8) is therefore not part of this gate.
- REFER(사람 검토)는 안전한 보류이므로 정확도에 넣지 않는다. 대신 자동 판정률(`auto_decision_rate`)을 따로 보고하고, 검토 부담은 `refer_gap`이 잡는다. 예전 `agreement`(REFER도 불일치로 셈)는 보고만 하고 게이트에서는 뺐다. / REFER is a safe hold, so it is left out of accuracy. The auto-decision rate (`auto_decision_rate`) is reported separately, and review burden is caught by `refer_gap`. The old `agreement` metric (REFER counted as a miss) is still reported but no longer gated.
- 임계값(0.05, 2%p, 5%p, 99.5%)은 예시 정책값이며 규제 기준이 아니다. 99.5%는 잘못된 자동 판정을 0.5%까지만 허용한다는 뜻이고, 98%로 두면 PROV-001만 켠 파이프라인(조용한 오류 2.2%)도 safety를 통과해 버린다. / Thresholds (0.05, 2 pp, 5 pp, 99.5%) are illustrative policy values, not regulatory standards. 99.5% tolerates at most 0.5% wrong automatic decisions; at 98% the PROV-001-only pipeline (2.2% silent errors) would pass the safety checks.
- 합성 데이터 결과: PROV-002를 켜면 조용한 오류·부당 거절은 0이 되지만 REFER가 25.1% → 29.4%로 늘고 스캔·B양식이 많은 그룹에 몰린다. 실패는 safety 7 + equity 2 → safety 0 + equity 4로 바뀐다. 틀린 결정을 사람 검토로 바꾸면 위험이 검토 부담으로 옮겨 가고, 게이트는 그 부담도 따로 잡는다. / On synthetic data, turning on PROV-002 removes silent errors and wrongful denials but raises referrals from 25.1% to 29.4%, concentrated in groups with more scanned and layout-B documents. Failures change from 7 safety + 2 equity to 0 safety + 4 equity. Turning wrong decisions into manual reviews shifts the risk into review burden, and the gate catches that separately.

## 실행

```powershell
python -m sgfl run --extractor regex --out out/regex
python -m sgfl run --extractor llm_sim --out out/llm_sim
python -m sgfl run --extractor llm_sim --no-label-check --out out/llm_sim_prov1
python -m sgfl run --extractor oai:<model> --n 50 --out out/live   # 실제 모델 (아래 참고)
python -m sgfl site --out site
python -m pytest -q
```

## 합성 데이터 (n=3,000, seed=7)

발표 자료: [데이터 요약 슬라이드 (6번)](https://claude.ai/artifact/QfzjPuL4JrK6s47xaWaeUW#slide-6) · [PPTX 다운로드](docs/mortgage_genai_ideas_1-7.pptx) · [발표 대본](docs/presentation_script.md)

`python -m sgfl run` 기본값으로 대출 파일 **3,000건**을 만든다. 건마다 서류 2쪽(급여명세 1쪽 + 재직증명(VOE) 1쪽)이라 **총 6,000쪽**이다. 고용주는 400곳(`Employer001`–`Employer400`), 신청일은 2026-11-01–11-30. 아래 수치는 `sgfl/synth.py`의 `generate(3000, 7)` 결과를 직접 집계한 값이다.

**범주형 변수**

| 변수 | 분포 | 생성 규칙 |
|---|---|---|
| `group` (보호 속성 대용, 추상 집단) | A 1,479 (49.3%) · B 954 (31.8%) · C 567 (18.9%) | 비율 50/30/20 추첨 |
| `geo` | urban 2,051 (68.4%) · rural 949 (31.6%) | rural 확률 A 20% · B 35% · C 60% |
| `income_band` | low 611 (20.4%) · moderate 1,679 (56.0%) · high 710 (23.7%) | 기본 연봉 < $50k / < $90k / 그 이상 |
| `pay_frequency` | weekly 25.4% · biweekly 24.2% · semimonthly 25.5% · monthly 24.9% | 균등 추첨 |
| 급여명세 양식 `layout` | A 1,863 (62.1%) · B 1,137 (37.9%) | B 확률: 변동급여 있으면 70%, 없으면 20% |
| 서류 품질 `quality` | digital 2,097 (69.9%) · scan 903 (30.1%) | scan 확률: rural 60%, urban 15% |
| 변동급여(초과근무·보너스) 보유 | 1,039 (34.6%) | 확률 A 25% · B 50% · C 30% |

**수치형 변수**

| 변수 | 평균 | 표준편차 | 최소 | 25% | 중앙값 | 75% | 최대 |
|---|---|---|---|---|---|---|---|
| 기본 연봉 ($) | 73,723 | 29,731 | 19,100 | 52,800 | 67,900 | 88,275 | 295,400 |
| 신용점수 | 711.3 | 51.7 | 620 | 668 | 712 | 755 | 800 |
| 적립금 (개월) | 6.0 | 3.5 | 0.0 | 3.0 | 6.0 | 8.9 | 12.0 |
| 월 부채 상환액 ($) | 2,219 | 1,122 | 384 | 1,422 | 1,999 | 2,709 | 8,426 |
| 급여명세 경과일 (신청일 − 지급일) | 16.9 | 11.7 | 1 | 8 | 16 | 23 | 60 |
| 재직 기간 (개월) | 90.5 | 51.1 | 6 | 45 | 89 | 134 | 180 |
| 올해 누적 변동급여 ($, >0인 1,039건) | 7,842 | 4,941 | 558 | 4,350 | 6,655 | 9,903 | 46,771 |
| 작년 변동급여 ($, >0인 933건) | 10,383 | 6,040 | 971 | 6,111 | 8,880 | 13,665 | 45,139 |
| 재작년 변동급여 ($, >0인 778건) | 10,746 | 6,271 | 1,352 | 6,110 | 9,442 | 13,880 | 46,046 |
| gold 적격 월소득 ($) | 6,386 | — | 1,633 | 4,581 | 5,858 | 7,690 | 26,377 |
| gold DTI | 0.348 | — | 0.177 | 0.264 | 0.345 | 0.433 | 0.546 |

- 기본 연봉은 집단별 로그정규분포(μ = A 11.25 · B 11.05 · C 10.95, σ = 0.35)에서 뽑아 $100 단위로 반올림.
- 일부러 넣은 예외: 급여명세가 30일 넘게 지난 건 230건(7.7%), 재직 24개월 미만 385건(12.8%). 이 둘이 규칙상 REFER 사유다.
- 신용점수(620–800)와 적립금(0–12개월)은 균등분포, 월 부채는 대략 월소득 × U(0.18, 0.52).

**집단별 차이 (일부러 넣은 상관)**

| 집단 | 건수 | rural | 스캔 | B 양식 | 변동급여 | 기본 연봉 중앙값 |
|---|---|---|---|---|---|---|
| A | 1,479 | 19.3% | 25.0% | 34.1% | 24.5% | $76,800 |
| B | 954 | 34.4% | 31.6% | 46.0% | 52.1% | $63,700 |
| C | 567 | 59.3% | 40.9% | 34.2% | 31.6% | $55,900 |

B는 변동급여와 B 양식이, C는 rural과 스캔이 많다. 추출 오류가 이 특성을 따라 집단별로 다르게 생기는지를 공정성 게이트가 잡아내도록 설계한 것이다.

**gold 판정 분포** (실제 값에 규칙을 적용): ELIGIBLE 1,548 (51.6%) · INELIGIBLE 873 (29.1%) · REFER 579 (19.3%; 재직 24개월 미만 EMP-001 349건, 급여명세 경과 DOC-001 230건).

## 결과 (n=3000, seed=7, 합성 데이터)

| 실행 | 게이트 (safety + equity) | 자동 판정률 | 자동 판정 정확도 | gold 일치율 (참고) | 조용한 오류 (B / C) | 오거절 (B) | REFER rural vs urban | AIR drop rural / B / C |
|---|---|---|---|---|---|---|---|---|
| regex | PASS | 80.7% | 100% | 100% | 0 / 0 | 0 | 같음 | 0 |
| llm_sim, PROV-001만 | FAIL (7 + 2) | 74.9% | 99.2% | 93.6% | 3.4% / 1.8% | 1.8% | 29.8% vs 22.9% | +0.091 / +0.043 / +0.042 |
| llm_sim, PROV-001+002 | FAIL (0 + 4) | 70.6% | 100% | 89.9% | 0 / 0 | 0 | 33.7% vs 27.4% | +0.083 / +0.055 / +0.051 |

PROV-002는 **조용한 오류와 오거절을 0으로** 만들었다. 대신 그 오류들이 REFER(사람 검토)로 바뀌었고, 혼동이 잦은 B 양식(시급·인센티브형 급여명세)이 많은 집단 B·C에 검토 부담이 몰려 AIR drop이 기준(0.05)을 넘었다. 원인 분해: 출처·라벨 REFER는 디지털 A 양식 3.6–5.3%, 디지털 B 양식 11–17%, 스캔 16–35%.

해석: 잘못된 판정 위험은 없어졌고, 남은 문제는 **처리 지연이라는 형평성 문제**다. 다음 대응은 검증 강화가 아니라 추출 품질 개선(B 양식 라벨 학습, 스캔 전처리)이다.

게이트가 이 차이를 직접 보여 준다. PROV-001만 켜면 하위 그룹 8개 중 7개에서 자동 판정 정확도가 98.6–99.5%로 떨어져 **safety 실패 7건**이 나온다. PROV-002를 더하면 safety 실패는 0이 되고, 남은 4건은 모두 **equity**(AIR drop 3, rural REFER 격차 1)다.

### 실제 모델로 실행

`--extractor oai:<model>`은 OpenAI 호환 `/chat/completions` 엔드포인트를 쓴다. 환경 변수 `SGFL_BASE_URL`, `SGFL_API_KEY`, `SGFL_MODEL_VERSION`(감사 기록에 남으므로 고정 버전 권장). 대출 한 건에 페이지마다 한 번, 모두 2번 호출한다. 응답의 ```` ```json ```` 울타리와 앞뒤 설명은 무시하고, 인용은 코드가 페이지에서 찾는다(공백·대소문자·따옴표 차이 허용, 저장되는 인용은 페이지 원문). 같은 인용이 여러 번 나오면 그 필드 라벨이 있는 줄을 고르고, 고를 수 없으면 출처 없음으로 두어 REFER로 보낸다. 실제 문서로는 아직 검증하지 않았다(한계 참고).

## 한계 (사실과 가정 구분)

- 규칙 임계값(30일, 24개월, 36%/45%, 680점, 6개월 적립금)과 인용 섹션은 Selling Guide를 본뜬 **예시**다. 현재 Guide 원문으로 확인 전에는 실제 판단에 쓰지 말 것.
- 데이터와 집단(A/B/C)은 합성이다. 실제 공정 대출 분석은 HMDA 등 실데이터와 보호 속성 추정(BISG 등) 방법론 검토가 필요하다.
- 추출과 게이트 수치는 정규식으로 읽기 쉬운 합성 `라벨: 값` 텍스트에서 나왔고, 오류율은 시뮬레이터 매개변수로 넣은 것이다. 실제 OCR·PDF 잡음, 표 형식, 여러 쪽에 걸친 값은 아직 시험하지 않았다. 실제 급여명세 20–50건으로 `LLMExtractor`와 PROV-002를 검증하는 것이 다음 단계다.
- 사람 심사자 대신 gold(규칙 × 실제 값)를 기준으로 썼다. 12개월 지표 "규칙 판정과 사람 심사자의 일치율"은 실제 심사 표본으로 따로 측정해야 한다.
- 게이트 임계값(`fairness.POLICY`)은 시작값이다. 기준 설정은 컴플라이언스 부서와 합의할 사항.

## 다음 단계

1. 실제 Selling Guide 소득 산정 장 한 개를 원문 인용과 함께 규칙화
2. B 양식·스캔 서류의 추출 품질 개선 후 REFER 격차 재측정 (PROV-002 이후 남은 병목)
3. `LLMExtractor`에 실제 모델 2개를 연결해 같은 게이트로 비교 (모델 교체 평가기, 예측 노트 7번)
4. `audit.jsonl`을 감사 기록 계층으로 확장 (모델 버전, 프롬프트 해시, 사람 결정)
