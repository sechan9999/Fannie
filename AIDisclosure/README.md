# AIDisclosure — 대출 기관 AI 공개 검토 도우미 × GenAI 감사 기록 계층

**한국어** | [English](README.en.md)

예측 노트 4번(대출 기관 AI 공개 내용 검토 도우미)과 6번(GenAI 감사 기록 계층)을 하나로 묶은 시제품. 같은 저장소의 [SGFairLending](../README.md) (1번 × 5번), [FraudLens](../FraudLens/README.md) (2번 × 3번)와 짝을 이룬다.

> 에이전트가 대출 기관의 AI 사용 공개 문서를 읽고 기준별로 점검한다. 모든 단계, 즉 모델 호출(프롬프트·출력·모델 버전), 규칙 평가, 사람의 수정, 최종 판정은 **해시 사슬로 묶인 추가 전용 감사 기록**에 남는다. 감사 요청이 오면 기록만으로 판정을 다시 만들어 낼 수 있는지 버튼 하나로 확인한다.

**라이브 데모 (서버 없는 정적 버전):** https://sechan9999.github.io/Fannie/aidisclosure/

정적 버전은 게시 시점의 감사 기록(이벤트, 보존된 프롬프트·출력·문서, 규칙 재실행 결과)을 페이지에 넣고, 브라우저 안의 작은 모듈(`app/static-api.js`)이 로컬 서버와 같은 `/api/*` 요청에 답한다. 방문자가 남기는 수정과 판정은 게시된 해시 체인을 이어 붙여 그 브라우저(localStorage)에만 저장되며, "Export my events"로 JSON 파일로 내려받고 "Reset my events"로 지울 수 있다. 저장된 기록을 고치면 감사 체인이 BROKEN으로 바뀐다. 규칙 재실행은 Python 규칙 엔진으로 게시 시점에 한 결과를 쓴다. 빌드: `python -m aidr --data <dir> export-static --out <site>`.

## 흐름

```
공개 문서 ─▶ 모델 호출(시스템별, 값 + 인용) ─▶ 인용 검증 ─▶ 기준 AI-01~08 결정론적 평가 ─▶ 검토자 수정 ─▶ 판정
    │               │ prompt/output/model 버전           │ findings 스냅샷               │ 사유 필수      │ 규칙 강제
    └───────────────┴──────────────────────────────▶ events.jsonl (해시 사슬) + blobs/ (SHA-256 내용 주소 저장)
                                                                       │
                                               재구성: 문서·프롬프트·출력 다시 읽기 → 규칙 재실행 → 수정 재적용 → 해시 비교
```

| 파일 | 역할 |
|---|---|
| `rules/criteria.json` | 점검 기준 AI-01~08 (예시, 아래 한계 참고) |
| `aidr/checks.py` | 시스템별 추출 프롬프트, 시뮬레이션 추출기, 인용 검증, 기준 평가 |
| `aidr/audit.py` | 해시 사슬 이벤트 기록, 내용 주소 blob 저장, 변조 검사 |
| `aidr/review.py` | 에이전트 검토 실행, 이벤트에서 상태 도출, 수정·판정 규칙, 재구성 |
| `aidr/server.py`, `app/index.html` | 검토자 앱 (표준 라이브러리 HTTP 서버) |
| `aidr/static_export.py`, `app/static-api.js` | 서버 없는 정적 빌드 (GitHub Pages) |
| `aidr/metrics.py` | 재구성 가능 비율, 에이전트 결과와 합성 정답 비교 |

## 점검 결과 상태

| 상태 | 뜻 |
|---|---|
| PASS | 확인된 인용으로 기준 충족 |
| GAP | 공개 누락, 12개월 넘은 검증, 프롬프트 미보존, 사람 감독 없음 등 |
| REVIEW | 사람이 봐야 함: 모호한 표현("periodically" 등), 날짜 없음, **인용이 원문과 다름**, 추출기가 놓친 필드 |
| N/A | 적용 대상 아님 (예: 신용 결정과 무관한 시스템의 공정 대출 시험) |

판정 규칙(서버가 강제): REVIEW가 남아 있으면 REQUEST_INFO만 가능. GAP이 남아 있으면 SATISFACTORY 불가. 수정과 판정은 검토자 이름과 사유(10자 이상)가 필요. 판정 뒤에 수정이 생기면 그 판정은 "stale"로 표시되고 재구성이 실패한다.

## 판정 기준 / Decision criteria

판정은 두 층이다. 기준별 점검 결과는 규칙이 정하고, 대출 기관에 대한 최종 판정은 검토자가 하되 서버가 규칙을 강제한다.
There are two layers: rules set each criterion's finding, and the reviewer makes the lender determination under rules the server enforces.

### 1. 기준별 점검 / Per-criterion findings (`rules/criteria.json`, `aidr/checks.py`)

| 기준 Criterion | 내용 (KO) | Content (EN) | 적용 대상 Applies to |
|---|---|---|---|
| AI-01 | 목록 항목 완비: 업체, 모델 유형, 목적, 신용 결정 영향 | Inventory complete: vendor, model type, purpose, credit decision impact | 전체 All |
| AI-02 | 신용에 영향을 주는 사용에 사람 감독 | Human oversight for credit-impacting use | 신용 영향 Credit-impacting |
| AI-03 | 검증 근거가 최근 12개월(365일) 이내 | Validation evidence within the last 12 months (365 days) | 전체 All |
| AI-04 | 공정 대출 시험이 최근 12개월 이내 | Fair lending testing within the last 12 months | 신용 영향 Credit-impacting |
| AI-05 | 외부 업체 AI도 같은 통제 적용 | Third-party AI held to the same controls | 외부 업체 Third-party |
| AI-06 | GenAI 기록 보존: 프롬프트·출력·업로드 문서, 3년 이상 | GenAI records retained: prompts, outputs, uploads, 3+ years | 생성형 Generative |
| AI-07 | 모델 변경 관리 | Model change management | 전체 All |
| AI-08 | 사고·상향 보고 절차 | Incident and escalation process | 전체 All |

| 결과 Result | 조건 (KO) | Condition (EN) |
|---|---|---|
| PASS | 확인된 인용으로 기준 충족 | Criterion met with a verified quote |
| GAP | 공개 누락, 감독 없음(AI-02), 12개월 넘은 근거(AI-03/04), 보존 항목 누락 또는 3년 미만(AI-06) | Not disclosed, no oversight (AI-02), evidence older than 12 months (AI-03/04), retention missing items or under 3 years (AI-06) |
| REVIEW | 모호한 표현("periodically", "as needed" 등), 날짜 없음, 인용이 원문과 다름, 추출기가 놓친 필드, 적용 범위 판단 필드 미확인 | Vague wording ("periodically", "as needed", ...), no date, quote does not match source, field missed by extractor, scoping fields unconfirmed |
| N/A | 적용 대상 아님 | Not applicable |

### 2. 대출 기관 판정 / Lender determination (`aidr/review.py`, 서버가 강제 / server-enforced)

| 판정 Determination | 허용 조건 (KO) | Allowed when (EN) |
|---|---|---|
| SATISFACTORY | REVIEW와 GAP이 하나도 남아 있지 않음 | No REVIEW and no GAP findings remain |
| DEFICIENCIES | REVIEW가 남아 있지 않음 | No REVIEW findings remain |
| REQUEST_INFO | 언제든 가능 | Always |

- 점검 결과 수정과 판정에는 검토자 이름과 사유 10자 이상이 필요하다. / Overrides and determinations need a reviewer name and a reason of at least 10 characters.
- 판정 뒤 수정이 생기면 그 판정은 stale이 되고 재구성이 실패한다. / A change after a determination marks it stale, and reconstruction fails.
- **재구성 가능** = 해시 체인 정상, 판정이 기록되어 있고 stale이 아님, 공개 문서·기준 버전·프롬프트·출력이 모두 보존됨, 규칙을 다시 실행한 결과가 기록된 점검 결과와 같음, 사람의 수정을 다시 적용한 결과가 판정 시점의 점검 결과와 같음. / **Reconstructable** = hash chain intact; a determination is recorded and not stale; the disclosure, criteria version, prompts and outputs are all retained; replaying the rules reproduces the recorded findings; re-applying human overrides reproduces the findings at determination time.
- 기준과 임계값(12개월, 3년)은 2026년 AI 거버넌스 요구 요약에서 만든 예시이며 원문과 대조가 필요하다. / Criteria and thresholds (12 months, 3 years) are illustrative, derived from a summary of 2026 AI governance expectations; verify against the source text.

## 실행

`AIDisclosure` 폴더에서 실행한다.

```powershell
cd AIDisclosure
python -m aidr init
python -m aidr serve
python -m aidr verify
python -m aidr reconstruct LND01
python -m pytest -q
```

`init`은 `data/`를 초기화하고 합성 대출 기관 10곳의 공개 문서를 검토한다. 7곳은 시뮬레이션 검토자가 판정한다(지표 시연용). 나머지 3곳은 앱에서 직접 판정할 수 있다. 앱은 http://127.0.0.1:8790 에서 열린다. 비교 기준선: `python -m aidr --data data_trust init --trust-llm` (인용 검증 끔).

실제 모델: `python -m aidr init --model oai:<model>`로 합성 공개 문서를, `python -m aidr review LND99 disclosure.txt --model oai:<model>`로 직접 가진 문서 한 건을 검토해 감사 기록에 더한다. 환경 변수는 `AIDR_BASE_URL`, `AIDR_API_KEY`, `AIDR_MODEL_VERSION`(감사 기록에 남으므로 고정 버전 권장). 문서에는 `Submitted: YYYY-MM-DD` 줄과 `## System N: <이름>` 구획이 있어야 한다.

인용 검증은 실제 문서의 표기 차이를 허용한다: 대소문자, 굵게(`**Vendor:**`)·글머리표, `:` 대신 `-`, 여러 칸 공백, 다음 줄로 이어지는 값. 그래도 인용이 그 필드의 줄이 아니거나 값이 원문 줄과 다르면(모델이 답을 다듬은 경우) UNSUPPORTED다. 저장되는 인용은 모델이 쓴 글이 아니라 원문이며, 화면 강조는 그 시스템 구획 안에서만 찾는다. 모호한 표현 검사는 기준이 기대는 모든 필드에 적용한다(예: AI-01의 Purpose).

GitHub Pages 정적 판에서 재구성의 '규칙 재실행' 단계는 페이지를 만들 때 Python 규칙 엔진이 실행한 결과를 보여 준다. 브라우저에서 규칙을 다시 돌리지는 않는다. 실제 재실행은 `python -m aidr reconstruct <기관>`이 한다.

## 결과 (seed=7, 대출 기관 10곳, 점검 312건, 합성 데이터)

| 지표 | 인용 검증 켬 | 인용 검증 끔 (`--trust-llm`) |
|---|---|---|
| 놓친 위험 (정답 GAP/REVIEW인데 PASS) | **0 / 29** | 3 / 29 |
| 잘못된 GAP | 0 | 0 |
| 정답과 정확히 일치 | 76.6% | 91.7% |
| 사람에게 넘긴 건 (정답은 PASS지만 REVIEW) | 67 | 22 |

| 감사 기록 지표 (아이디어 6의 12개월 지표) | 값 |
|---|---|
| 해시 사슬 | 117개 이벤트 이상 없음 |
| 감사 요청에 재구성 가능한 판정 비율 | 6 / 7 (86%) |
| 재구성 실패 원인 | LND04: 외부 업체 GenAI 도구로 검토, 프롬프트·출력 보존 꺼짐 → 해시만 남음 |

해석:
- 인용 검증을 끄면 일치율은 높아 보이지만, 모델이 모호하거나 오래된 답을 그럴듯한 문장으로 바꾼 3건을 PASS로 통과시킨다. 검증을 켜면 놓친 위험이 0이 되는 대신 67건이 사람 검토로 넘어간다. 4번 아이디어의 "검토 시간 단축"과 "놓친 위험"은 서로 맞바꾸는 관계이고, 지금 설계는 놓친 위험 0을 우선한다.
- 사람에게 넘기는 건이 많은 주된 이유는 범위 판단 필드(Vendor, Model Type, Credit Decision Impact) 중 하나라도 확인되지 않으면 그 시스템의 기준 전체를 REVIEW로 넘기기 때문이다. 해당 필드만 다시 추출하면 줄일 수 있다(다음 단계 1).
- 재구성 실패는 기록 계층이 아니라 **보존 설정**에서 생긴다. 노트 1장의 "업체 시스템이 기록을 보존하지 않을 위험"을 수치로 보여 준다.

## 한계 (사실과 가정 구분)

- `rules/criteria.json`의 기준은 2026년 패니매 대출 기관 AI 거버넌스 요구에 대한 **요약에서 만든 예시**다. 실제 Selling Guide나 Lender Letter 원문이 아니며, 12개월·3년 같은 임계값도 가정이다. 실제 사용 전에 원문과 대조해야 한다.
- 공개 문서, 대출 기관, 업체 이름은 모두 합성이다. 추출기는 LLM의 실패 유형(필드 누락, 인용 누락, 모호한 답을 확신 있게 바꿈)을 흉내 내는 시뮬레이터다.
- 검토자 이름은 입력값일 뿐 인증이 없다. 실제 운영에는 신원 확인, 쓰기 권한 분리, 외부 앵커링(예: 주기적 해시 공증)이 필요하다.
- 시뮬레이션 검토자는 지표 시연용이며 정답을 보고 판단한다.

## 다음 단계

1. 확인되지 않은 범위 판단 필드만 다시 추출해 사람 검토 건수 줄이기
2. 실제 모델을 `LLMAdapter`로 연결하고, 모델 버전이 바뀌어도 이전 판정이 재구성되는지 확인 (예측 노트 7번과 연결)
3. 보존 정책 점검을 자동화: 업체 도구가 프롬프트를 보존하지 않으면 검토 시작 전에 차단
4. 감사 기록을 SGFairLending의 `audit.jsonl`, FraudLens의 판정 내보내기와 같은 형식으로 통일
