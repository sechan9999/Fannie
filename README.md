# SGFairLending — Selling Guide 규칙 엔진 × 공정 대출 평가

예측 노트 1번(Selling Guide를 실행 가능한 규칙으로)과 5번(공정 대출 평가 체계)을 하나로 묶은 시제품.

> LLM은 서류를 읽고 값을 **제안**한다. 규칙 엔진이 적격 여부를 **판정**한다. 추출 값마다 원본 쪽·위치가 붙는다. 배포 전에 하위집단별 차이를 검사하고, 기준을 넘으면 배포를 막는다.

## 구조

```
서류(paystub, VOE) ─▶ 추출기(제안 + 출처) ─▶ PROV-001 출처 검증 ─▶ 규칙 엔진(DOC/EMP/INC/DTI) ─▶ 판정 + 추적 기록
                                                                                    │
                       같은 규칙 엔진 × 실제 값 = gold 판정 ──────────────────────▶ 공정성 게이트 (집단별 비교)
```

| 파일 | 역할 |
|---|---|
| `rules/income_dti_rules.json` | 규칙 ID, 임계값, Selling Guide 인용(검증 필요 표시) |
| `sgfl/engine.py` | 결정론적 판정. 출처 검증 실패 시 계산 전에 REFER |
| `sgfl/extract.py` | `RegexExtractor`(기준), `NoisyLLMSimulator`(LLM 실패 유형 재현), `LLMExtractor`(모델 무관 어댑터) |
| `sgfl/fairness.py` | 집단별 AIR, Wilson CI, 2비율 검정, 오거절·검토 부담·조용한 오류, 원인 분해 |
| `sgfl/synth.py` | 합성 대출 파일. 서류 품질(스캔)과 급여명세 양식이 집단과 상관되도록 설계 |
| `sgfl/cli.py` | 실행, `audit.jsonl`·`decisions.csv`·`metrics.json`·`fairness_report.md` 출력 |

## 핵심 설계

1. **gold와 pipeline 비교**: 같은 규칙을 실제 값에 적용한 결과가 gold. 집단 간 차이 중 gold에 이미 있는 부분은 신청자 특성, gold와 pipeline 사이 차이는 **AI 파이프라인이 만든 차이**(`AIR drop`). 둘을 분리해야 공정 대출 검토에서 원인을 설명할 수 있다.
2. **출처 검증의 한계를 숫자로 보여 줌**: 숫자 오독·출처 누락은 PROV-001이 잡는다(→ REFER, 검토 부담). 같은 쪽의 다른 실제 숫자를 고르는 "혼동"은 출처 검증을 통과한다(→ 조용한 오류). 그래서 공정성 평가가 따로 필요하다.
3. **모델 교체 가능**: `LLMExtractor`는 `complete(prompt) -> str` 함수만 받는다. 인용문 위치는 모델이 아니라 코드가 원문에서 찾는다.
4. **배포 게이트**: 게이트 실패 시 CLI 종료 코드 1 → CI에서 배포 차단.

## 실행

```powershell
python -m sgfl run --extractor regex --out out/regex
python -m sgfl run --extractor llm_sim --out out/llm_sim
python -m pytest -q
```

## 결과 (n=3000, seed=7, 합성 데이터)

| 추출기 | 게이트 | gold 일치율 | 비고 |
|---|---|---|---|
| regex | PASS | 100% | 규칙 엔진 자체는 집단 차이를 더하지 않음 |
| llm_sim | FAIL (9건) | 93.6% | 농촌(rural) AIR 0.977 → 0.886 (drop +0.091), 검토(REFER) 비율 29.8% vs 22.9% (p=4e-5) |

원인 분해(`fairness_report.md` 하단): 출처 실패 REFER는 스캔 서류에서 14–25%, 디지털 1–3%. 조용한 오류는 B 양식(시급·인센티브형 급여명세)에서 1–7%, A 양식 0–1%. 농촌은 스캔 비율이, 집단 B는 B 양식 비율이 높아 차이가 생긴다. 즉 대응책은 모델 교체보다 **스캔 전처리와 B 양식 라벨 검증**이 먼저다.

## 한계 (사실과 가정 구분)

- 규칙 임계값(30일, 24개월, 36%/45%, 680점, 6개월 적립금)과 인용 섹션은 Selling Guide를 본뜬 **예시**다. 현재 Guide 원문으로 확인 전에는 실제 판단에 쓰지 말 것.
- 데이터와 집단(A/B/C)은 합성이다. 실제 공정 대출 분석은 HMDA 등 실데이터와 보호 속성 추정(BISG 등) 방법론 검토가 필요하다.
- 사람 심사자 대신 gold(규칙 × 실제 값)를 기준으로 썼다. 12개월 지표 "규칙 판정과 사람 심사자의 일치율"은 실제 심사 표본으로 따로 측정해야 한다.
- 게이트 임계값(`fairness.POLICY`)은 시작값이다. 기준 설정은 컴플라이언스 부서와 합의할 사항.

## 다음 단계

1. 실제 Selling Guide 소득 산정 장 한 개를 원문 인용과 함께 규칙화
2. PROV-002: 인용문의 라벨이 필드와 맞는지 검사 → "혼동" 오류 차단 후 게이트 재측정
3. `LLMExtractor`에 실제 모델 2개를 연결해 같은 게이트로 비교 (모델 교체 평가기, 예측 노트 7번)
4. `audit.jsonl`을 감사 기록 계층으로 확장 (모델 버전, 프롬프트 해시, 사람 결정)
