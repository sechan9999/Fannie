# SGFairLending — Selling Guide 규칙 엔진 × 공정 대출 평가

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
| `sgfl/fairness.py` | 집단별 AIR, Wilson CI, 2비율 검정, 오거절·검토 부담·조용한 오류, 원인 분해 |
| `sgfl/synth.py` | 합성 대출 파일. 서류 품질(스캔)과 급여명세 양식이 집단과 상관되도록 설계 |
| `sgfl/cli.py` | 실행, `audit.jsonl`·`decisions.csv`·`metrics.json`·`fairness_report.md` 출력 |

## 핵심 설계

1. **gold와 pipeline 비교**: 같은 규칙을 실제 값에 적용한 결과가 gold. 집단 간 차이 중 gold에 이미 있는 부분은 신청자 특성, gold와 pipeline 사이 차이는 **AI 파이프라인이 만든 차이**(`AIR drop`). 둘을 분리해야 공정 대출 검토에서 원인을 설명할 수 있다.
2. **2단계 출처 검증**: PROV-001은 인용문이 원문과 같고 값이 인용문 안에 있는지 본다(숫자 오독·출처 누락 차단). 같은 쪽의 다른 실제 숫자를 고르는 "혼동"은 PROV-001을 통과하므로, PROV-002가 인용문에 그 필드의 라벨이 있고 기대한 서류 종류인지, 라벨 옆 값이 추출 값과 같은지 확인한다(예: 기본급 자리에 총지급액, 전년도 자리에 2년 전 값).
3. **모델 교체 가능**: `LLMExtractor`는 `complete(prompt) -> str` 함수만 받는다. 인용문 위치는 모델이 아니라 코드가 원문에서 찾는다.
4. **배포 게이트**: 게이트 실패 시 CLI 종료 코드 1 → CI에서 배포 차단.

## 실행

```powershell
python -m sgfl run --extractor regex --out out/regex
python -m sgfl run --extractor llm_sim --out out/llm_sim
python -m sgfl run --extractor llm_sim --no-label-check --out out/llm_sim_prov1
python -m pytest -q
```

## 결과 (n=3000, seed=7, 합성 데이터)

| 실행 | 게이트 | gold 일치율 | 조용한 오류 (B / C) | 오거절 (B) | REFER rural vs urban | AIR drop rural / B / C |
|---|---|---|---|---|---|---|
| regex | PASS | 100% | 0 / 0 | 0 | 같음 | 0 |
| llm_sim, PROV-001만 | FAIL (9) | 93.6% | 3.4% / 1.8% | 1.8% | 29.8% vs 22.9% | +0.091 / +0.043 / +0.042 |
| llm_sim, PROV-001+002 | FAIL (12) | 89.9% | 0 / 0 | 0 | 33.7% vs 27.4% | +0.083 / +0.055 / +0.051 |

PROV-002는 **조용한 오류와 오거절을 0으로** 만들었다. 대신 그 오류들이 REFER(사람 검토)로 바뀌었고, 혼동이 잦은 B 양식(시급·인센티브형 급여명세)이 많은 집단 B·C에 검토 부담이 몰려 AIR drop이 기준(0.05)을 넘었다. 원인 분해: 출처·라벨 REFER는 디지털 A 양식 3.6–5.3%, 디지털 B 양식 11–17%, 스캔 16–35%.

해석: 잘못된 판정 위험은 없어졌고, 남은 문제는 **처리 지연이라는 형평성 문제**다. 다음 대응은 검증 강화가 아니라 추출 품질 개선(B 양식 라벨 학습, 스캔 전처리)이다.

참고: 현재 `agreement` 게이트는 REFER도 불일치로 센다. 안전한 보류와 잘못된 판정을 같은 실패로 취급하므로, 두 지표를 나눌지는 정책 결정 사항이다.

## 한계 (사실과 가정 구분)

- 규칙 임계값(30일, 24개월, 36%/45%, 680점, 6개월 적립금)과 인용 섹션은 Selling Guide를 본뜬 **예시**다. 현재 Guide 원문으로 확인 전에는 실제 판단에 쓰지 말 것.
- 데이터와 집단(A/B/C)은 합성이다. 실제 공정 대출 분석은 HMDA 등 실데이터와 보호 속성 추정(BISG 등) 방법론 검토가 필요하다.
- 사람 심사자 대신 gold(규칙 × 실제 값)를 기준으로 썼다. 12개월 지표 "규칙 판정과 사람 심사자의 일치율"은 실제 심사 표본으로 따로 측정해야 한다.
- 게이트 임계값(`fairness.POLICY`)은 시작값이다. 기준 설정은 컴플라이언스 부서와 합의할 사항.

## 다음 단계

1. 실제 Selling Guide 소득 산정 장 한 개를 원문 인용과 함께 규칙화
2. B 양식·스캔 서류의 추출 품질 개선 후 REFER 격차 재측정 (PROV-002 이후 남은 병목)
3. `LLMExtractor`에 실제 모델 2개를 연결해 같은 게이트로 비교 (모델 교체 평가기, 예측 노트 7번)
4. `audit.jsonl`을 감사 기록 계층으로 확장 (모델 버전, 프롬프트 해시, 사람 결정)
