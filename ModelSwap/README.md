# ModelSwap — 모델 교체 가능한 설계 × 빠른 평가기

**한국어** | [English](README.en.md)

예측 노트 7번 시제품. 같은 저장소의 [SGFairLending](../README.md) (1번 × 5번), [FraudLens](../FraudLens/README.md) (2번 × 3번), [AIDisclosure](../AIDisclosure/README.md) (4번 × 6번)와 짝을 이룬다. "새 모델로 바꿔도 되는가"를 정답 질문 세트(golden set)로 하루가 아니라 몇 초~몇 분 안에 판정한다.

**라이브 데모:** https://sechan9999.github.io/Fannie/modelswap/

> 파이프라인은 모델을 `complete(prompt)` 하나로만 안다. 모델 교체는 설정 문자열(`sim:frontier-new`, `oai:<model>`)을 바꾸는 일이다. 교체 여부는 사람이 감으로 정하지 않고, 현행 모델(incumbent) 대비 **교체 기준(gate)** 통과 여부로 정한다.

## 구성

| 파일 | 역할 |
|---|---|
| `golden/golden_v1.jsonl` | 정답 질문 240개 (4개 범주 × 60). 시드로 바이트 단위 재생성 가능, SHA-256으로 버전 고정 |
| `mswap/golden.py` | 정답 세트 생성기. 모든 정답은 함께 주는 문서 안에 있거나, 문서에 없음이 확실함 (모델의 배경지식에 의존하지 않음) |
| `mswap/models.py` | 어댑터: `SimModel`(오류 유형별 확률을 가진 모의 모델 4종), `OpenAICompatible`(/chat/completions 호환 엔드포인트, 표준 라이브러리만 사용) |
| `mswap/evaluate.py` | 채점, 캐시, 범주별 정확도와 Wilson CI, McNemar 정확 검정, 교체 기준 |
| `app/template.html` | 보고서 앱: 순위표, 범주별 막대와 신뢰구간, 기준 통과 여부, 문항별 차이 탐색기 |

## 범주와 채점

| 범주 | 무엇을 보나 |
|---|---|
| extraction | 문서에서 필드 값을 그대로 추출 |
| near_miss | 같은 쪽의 헷갈리는 숫자 (기본급 vs 총지급액, 감정가 vs 이전 매매가) |
| disclosure | AI 사용 공개 문서의 문장형 값 |
| abstention | 문서에 없는 필드 → `null`이어야 정답. 값을 지어내면 환각 |

문항마다 형식 유효성(JSON), 정답 여부, **근거 여부**(인용문이 문서의 한 줄과 똑같고 그 안에 값이 있는가), 환각 여부를 기록한다.

## 판정 기준 / Decision criteria

도전 모델은 아래 기준을 **모두** 통과해야 SWAP, 하나라도 어기면 HOLD다(`mswap/evaluate.py`의 `POLICY`, `gate()`).
A challenger gets SWAP only if it passes **every** check below; any failure means HOLD (`POLICY` and `gate()` in `mswap/evaluate.py`).

### 1. 문항 채점 / Per-item scoring

| 항목 Item | 기준 (KO) | Criterion (EN) |
|---|---|---|
| 형식 Format | 응답이 유효한 JSON | Response is valid JSON |
| 정답 Correct | 값이 정답과 같음. abstention 범주는 `null`이어야 정답 | Value equals the answer; for abstention, `null` is correct |
| 근거 Grounded | 인용문이 문서의 한 줄과 똑같고 그 안에 값이 있음 | Quote equals a line of the document and contains the value |
| 환각 Hallucination | 문서에 없는 값을 지어냄 | Value invented when the document does not contain it |

실패한 API 호출은 버리지 않고 형식 실패로 채점한다. / Failed API calls are scored as format failures, not dropped.

### 2. 교체 기준 / Swap gate

| 검사 Check | 통과 조건 (KO) | Passes when (EN) |
|---|---|---|
| `category:<name>` | 4개 범주 각각 현행 모델 대비 하락이 2%p 이하 | Each of the 4 categories drops ≤ 2 pp vs the incumbent |
| `hallucination` | 환각률 ≤ 현행 모델 | Hallucination rate ≤ incumbent's |
| `grounding` | 근거율 ≥ 98% | Grounding rate ≥ 98% |
| `format` | 형식 유효율 ≥ 99% | Format validity ≥ 99% |
| `overall accuracy not lower` | 전체 정확도 ≥ 현행 모델 (McNemar p값은 함께 보고, 게이트 조건은 아님) | Overall accuracy ≥ incumbent's (McNemar p reported, not gated) |

- 평균 정확도가 높아도 한 범주가 무너지거나 환각이 늘면 HOLD다(`sim:regressed`). / Higher average accuracy still means HOLD if one category collapses or hallucination rises (`sim:regressed`).
- 임계값(2%p, 98%, 99%)은 예시 정책값이다. 범주당 60문항에서는 2%p 차이가 통계적으로 확실하지 않으므로 범주별 95% CI를 함께 본다. / Thresholds (2 pp, 98%, 99%) are illustrative; with 60 items per category a 2 pp gap is not statistically certain, so per-category 95% CIs are shown alongside.

## 실행

```powershell
cd ModelSwap
python -m mswap golden
python -m mswap eval
python -m pytest -q
```

실제 모델 비교 (OpenAI 호환 API를 내는 어느 엔드포인트든):

```powershell
$env:MSWAP_BASE_URL="https://<endpoint>/v1"; $env:MSWAP_API_KEY="<key>"
python -m mswap eval --incumbent oai:<current-model> --challengers oai:<new-model>
```

응답은 `(모델, 버전, 프롬프트 + 생성 매개변수 해시)`로 `.cache/`에 저장되어 재실행 비용이 0이다. `MSWAP_PARAMS`(JSON, 기본 `{"temperature": 0}`)를 바꾸면 새 결과로 취급한다. `MSWAP_MODEL_VERSION`이 없으면(unpinned) 업체가 같은 이름으로 모델을 바꿔도 알 수 없으므로 **캐시하지 않고** 경고를 낸다. 실패한 호출은 버리지 않고 형식 실패로 채점한다. 응답 해석은 다른 앱의 추출기와 같은 파서(`mswap/llmjson.py`)를 써서, 형식 기준이 실제 파이프라인이 받아들이는 것을 잰다.

종료 코드: 모든 도전 모델이 HOLD면 1, 하나라도 SWAP이면 0. `--fail-on-hold`를 주면 HOLD가 하나라도 있으면 1이다. CI에서 교체를 막는 데 쓴다.

## 결과 (모의 모델, golden v1 `cd70964c3932`, 240문항)

| 모델 | 정확도 | 환각률 | 판정 | 실패한 기준 |
|---|---|---|---|---|
| sim:incumbent-2025 (현행) | 91.3% | 8.3% | - | - |
| sim:fast-small | 85.0% | 10.0% | HOLD | 3개 범주, 환각, 근거, 형식, 전체 |
| sim:frontier-new | 98.3% | 3.3% | **SWAP** | 없음 (McNemar p=0.0002) |
| sim:regressed | 95.0% | 15.0% | HOLD | abstention 범주, 환각, 근거 |

`sim:regressed`는 평균 정확도가 현행보다 3.8%p 높지만, 없는 필드를 지어내는 비율이 두 배 가까워 교체가 막힌다. 평균만 보는 리더보드였다면 통과했을 모델이다.

## 한계 (사실과 가정 구분)

- 모의 모델의 오류율, 지연 시간, 가격은 설명용 가정값이다. 실제 모델 성능에 대한 주장이 아니다.
- 문항 수(범주당 60)에서는 2%p 차이가 통계적으로 확실하지 않다. 범주별 95% CI를 함께 보고, 실제 운영 전에는 범주당 문항 수를 늘려야 한다.
- "모델 교체에 걸리는 기간"(12개월 지표)은 평가 시간만이 아니라 계약·보안 검토·배포를 포함한다. 이 앱이 줄이는 것은 그중 평가와 판정 부분이다.
- 정답 세트가 공개되면 모델이 학습했을 가능성(오염)이 생긴다. 운영용 정답 세트는 비공개로 두고 주기적으로 새 버전을 만든다.
