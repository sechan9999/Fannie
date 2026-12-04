# Presentation script — Mortgage GenAI prototypes (ideas 1–7)

Deck: https://claude.ai/artifact/QfzjPuL4JrK6s47xaWaeUW · 15 slides · about 16 minutes
Each slide has an English script (as presented) and a Korean version (for rehearsal). Times are targets.

---

## 1. Cover — Mortgage GenAI prototypes (0:40)

**EN**
Good morning. The forecast note listed seven GenAI ideas for the next twelve months. Instead of debating them on paper, I built them: seven ideas, four working demos, all live on GitHub Pages and all on synthetic data. In the next fifteen minutes I’ll show what each one proves, and the one lesson that came out of all four.

**KO**
안녕하세요. 예측 노트에는 앞으로 12개월의 GenAI 아이디어 7개가 있었습니다. 종이 위에서 논의하는 대신 직접 만들어 봤습니다. 아이디어 7개를 작동하는 데모 4개로 만들었고, 모두 GitHub Pages에 공개되어 있으며 합성 데이터로 동작합니다. 15분 동안 각 데모가 무엇을 증명하는지, 그리고 네 데모 모두에서 나온 공통 교훈 하나를 말씀드리겠습니다.

---

## 2. One pattern runs through all seven ideas (1:00)

**EN**
All four demos share one shape. Documents come in. The LLM only proposes: a value plus the exact quote it came from. Code — not the model — checks that the quote really is on that page, with the right label. Deterministic rules and gates make the decision. A named person confirms, with a written reason. And every step lands in a log that can be replayed.
Three rules follow from that. Nothing is used without a source. The model never decides alone. And a failed gate blocks the release, naming the group or category that failed.

**KO**
네 데모는 모두 같은 구조입니다. 서류가 들어오면 LLM은 제안만 합니다. 값과, 그 값이 나온 정확한 인용문입니다. 인용문이 그 쪽에 실제로 있고 라벨이 맞는지는 모델이 아니라 코드가 확인합니다. 판정은 결정론적 규칙과 게이트가 하고, 이름을 밝힌 사람이 사유를 적어 확인합니다. 모든 단계는 다시 재생할 수 있는 기록에 남습니다.
여기서 세 가지 원칙이 나옵니다. 출처 없는 값은 쓰지 않는다. 모델 혼자 결정하지 않는다. 게이트를 통과하지 못하면 배포를 막고, 어느 그룹이나 범주에서 실패했는지 밝힌다.

---

## 3. Ideas were paired where one needs the other (0:40)

**EN**
Seven ideas became four demos because some ideas only make sense together. Executable rules give fair-lending testing its baseline. Provenance gives fraud detection evidence it can trust. A disclosure review is only defensible with an audit record behind it. Model swapping, idea seven, stands on its own.

**KO**
아이디어 7개가 데모 4개가 된 이유는, 어떤 아이디어는 짝이 있어야 의미가 있기 때문입니다. 실행 가능한 규칙은 공정 대출 평가의 기준선이 됩니다. 출처 추적은 사기 탐지에 믿을 수 있는 근거를 줍니다. 공개 내용 검토는 감사 기록이 뒷받침해야 방어할 수 있습니다. 7번, 모델 교체는 단독으로 섰습니다.

---

## 4. Idea 1 — The LLM proposes values; a rule engine decides (1:00)

**EN**
Idea one: turn the Selling Guide into executable rules. Here are the seven rules in the prototype. The orange ones come first: PROV-001 checks that each value links to a verbatim span; PROV-002 checks that the span carries the field’s own label. If either fails, the loan is referred to a person before any income math happens.
Then documentation, employment, income and DTI rules decide ELIGIBLE, INELIGIBLE or REFER. The same rules run on the true values to produce what I call the gold decision — the yardstick for everything that follows. The thresholds are modeled on the Guide but illustrative; they’d need to be checked against the current text.

**KO**
1번 아이디어는 Selling Guide를 실행 가능한 규칙으로 만드는 것입니다. 시제품의 규칙 7개입니다. 주황색 두 개가 먼저 적용됩니다. PROV-001은 값마다 원문 그대로의 구간이 연결되어 있는지, PROV-002는 그 구간에 해당 필드의 라벨이 있는지 확인합니다. 하나라도 실패하면 소득 계산 전에 사람에게 넘깁니다.
그다음 서류, 재직, 소득, DTI 규칙이 적격, 부적격, 사람 검토 중 하나로 판정합니다. 같은 규칙을 실제 값에 적용한 결과를 gold 판정이라고 부르고, 이후 모든 비교의 기준으로 씁니다. 임계값은 Guide를 본뜬 예시이므로 실제 사용 전에 현행 원문과 대조해야 합니다.

---

## 5. Idea 5 — The gate measures only the disparity the AI adds (1:10)

**EN**
Idea five is the fair-lending gate, and the key move is on this slide. Gold — rules on true values — already has gaps between groups, because applicant profiles differ. The pipeline — rules on extracted values — has gaps too. The difference between the two, the AIR drop, is the part the AI pipeline created. That separation is what a fair-lending review needs to explain the cause.
The gate checks four things per subgroup: AI-added disparity over 0.05, wrongful denials concentrated two points above the best group, referrals concentrated five points above, and accuracy below 99.5% on the loans the pipeline decided itself. A referral is a safe hold, so it doesn’t count as a wrong answer. Each failure is labeled safety or equity. Any failure blocks the release. These thresholds are policy starting points, not regulatory standards.

**KO**
5번 아이디어는 공정 대출 게이트이고, 핵심은 이 슬라이드에 있습니다. 실제 값에 규칙을 적용한 gold에도 신청자 특성 차이 때문에 그룹 간 격차가 이미 있습니다. 추출 값에 규칙을 적용한 파이프라인에도 격차가 있습니다. 둘의 차이, 즉 AIR 하락이 AI 파이프라인이 만든 부분입니다. 이렇게 나눠야 공정 대출 검토에서 원인을 설명할 수 있습니다.
게이트는 하위 그룹마다 네 가지를 봅니다. AI가 더한 격차 0.05 초과, 부당 거절이 가장 낮은 그룹보다 2%p 넘게 몰림, 사람 검토가 5%p 넘게 몰림, 그리고 파이프라인이 스스로 내린 판정의 정확도 99.5% 미만. 사람 검토는 안전한 보류이므로 틀린 답으로 세지 않습니다. 실패마다 safety와 equity를 구분해 표시하고, 하나라도 걸리면 배포를 막습니다. 이 임계값은 정책 출발점이지 규제 기준이 아닙니다.

---

## 6. Ideas 1 + 5 data — 3,000 synthetic loans, with group differences built in (1:00)

**EN**
Before the results, a quick look at the data. The generator makes 3,000 loan files with seed 7. Each file has two pages, a paystub and a verification of employment, so 6,000 pages in all, across 400 employers.

The borrowers look ordinary: median base salary about $68,000, credit scores between 620 and 800, and a median debt-to-income ratio of about 0.35 on true values. Two kinds of exception are planted on purpose: 230 paystubs older than 30 days and 385 borrowers with under two years on the job. Those are why 19.3% of loans are referred even with perfect extraction.

The table is the important part. The groups differ on purpose. Group B has twice the share of variable pay and more layout-B paystubs, which are the ones an extractor confuses most. Group C is mostly rural, so it has the most scanned documents. If extraction errors follow document type, they will land unevenly by group, and that is exactly what the gate is built to catch. Full per-variable summaries are in the README.

**KO**
결과를 보기 전에 데이터를 잠깐 보겠습니다. 생성기는 seed 7로 대출 파일 3,000건을 만듭니다. 건마다 급여명세와 재직증명 두 쪽이라 모두 6,000쪽이고, 고용주는 400곳입니다.

차주는 평범합니다. 기본 연봉 중앙값은 약 6만 8천 달러, 신용점수는 620–800, 실제 값 기준 DTI 중앙값은 약 0.35입니다. 예외 두 가지를 일부러 넣었습니다. 30일 넘게 지난 급여명세 230건과 재직 2년 미만 385건입니다. 그래서 추출이 완벽해도 19.3%는 사람 검토로 갑니다.

중요한 건 표입니다. 집단은 일부러 다르게 만들었습니다. B는 변동급여 비율이 두 배이고, 추출기가 가장 많이 헷갈리는 B 양식 급여명세도 많습니다. C는 대부분 농촌이라 스캔 서류가 가장 많습니다. 추출 오류가 서류 유형을 따라 생기면 집단별로 고르지 않게 떨어지고, 게이트는 바로 그걸 잡도록 만들었습니다. 변수별 전체 요약은 README에 있습니다.

---

## 7. Ideas 1 + 5 results — A stricter label check removes silent errors but adds referrals (1:20)

**EN**
Here are three pipelines on 3,000 synthetic loans. The reference reader reads every value correctly, so it matches gold and passes. Note that even here 19.3% are referred — stale paystubs, short employment — that’s the rules working.
The gate now labels each failure as safety — a wrong automatic decision — or equity — added disparity or review burden. Referrals are a safe hold, so they don’t count against accuracy.
The LLM pipeline with only the quote check gets 99.2% of its own decisions right, but that is below the 99.5% floor: 2.2% of loans have silent income errors and 1% are wrongfully denied. That gives seven safety failures. Turning on the label check drives both errors to zero, and safety failures with them. But referrals rise from 25.1 to 29.4%, and they land mostly on scanned and layout-B paystubs, which cluster in some groups. So the gate still fails, with four equity failures: review burden instead of wrong decisions. The next fix is better extraction for those documents, not stricter checks.

**KO**
합성 대출 3,000건에 파이프라인 세 개를 돌린 결과입니다. 기준 판독기는 모든 값을 정확히 읽으므로 gold와 같고 게이트를 통과합니다. 여기서도 19.3%는 사람 검토로 가는데, 오래된 급여명세나 짧은 재직 기간 때문이며 규칙이 제대로 작동한 결과입니다.
게이트는 이제 실패마다 safety(잘못된 자동 판정)와 equity(더해진 격차나 검토 부담)를 구분합니다. 사람 검토는 안전한 보류이므로 정확도에서 빼고 셉니다.
인용 검증만 한 LLM 파이프라인은 스스로 내린 판정의 99.2%가 맞지만 기준선 99.5%에 못 미칩니다. 2.2%에서 조용한 소득 오류가, 1%에서 부당 거절이 나와 safety 실패가 7건입니다. 라벨 검증을 켜면 두 오류가 0이 되고 safety 실패도 사라집니다. 대신 사람 검토가 25.1%에서 29.4%로 늘고, 스캔 서류와 B양식 급여명세에 몰리는데, 이 서류들이 특정 그룹에 많습니다. 그래서 게이트는 equity 실패 4건으로 여전히 실패합니다. 잘못된 판정이 아니라 검토 부담 때문입니다. 다음 해결책은 검증 강화가 아니라 그 서류들의 추출 품질 개선입니다.

---

## 8. Idea 2 — Every extracted value carries an evidence status (1:00)

**EN**
Idea two moves to FraudLens: provenance-tracked document processing. Every value gets one of four statuses. Confirmed: quote, label and value match the source. Estimated: a value with no citation, so an investigator must check it. Unsupported: the source says something else, so it’s excluded from detection. Human-verified: an investigator looked and left a note.
Across 1,588 loans from 12 lenders, 2.2% of values are unsupported — 8.5% on scans, 0.7% on digital documents. That 2.2% is exactly the idea’s twelve-month metric. And it matters beyond audit: the one fraud ring we missed was missed because a borrower ID and an address were unsupported.

**KO**
2번 아이디어는 FraudLens의 출처 추적형 서류 처리입니다. 모든 값은 네 상태 중 하나를 받습니다. 확인됨은 인용문, 라벨, 값이 원문과 일치하는 경우입니다. 추정은 인용 없이 값만 있어 조사관이 확인해야 하는 경우입니다. 근거 없음은 원문이 다른 값을 말하는 경우로 탐지에서 제외합니다. 사람 확인은 조사관이 원문을 보고 메모를 남긴 경우입니다.
12개 기관의 대출 1,588건에서 근거 없는 값은 2.2%입니다. 스캔 서류는 8.5%, 디지털 서류는 0.7%입니다. 이 2.2%가 바로 이 아이디어의 12개월 지표입니다. 감사 문제만이 아닙니다. 놓친 사기 고리 하나는 차입자 ID와 주소가 근거 없음으로 처리되어 연결이 끊겼기 때문이었습니다.

---

## 9. Idea 3 — Fraud rings that no single lender can see (1:10)

**EN**
Idea three: portfolio-level fraud detection. Four detectors look across lenders — a shared unregistered employer phone, several “primary” homes in one year, appraisals far above the AVM, identical paystubs across borrowers. In the top ten cases, precision is 90%; the top thirty find 92% of the thirteen planted rings. A review threshold cuts investigator workload by 42%, and no real fraud case was sent to monitoring.
The agent ranks and drafts, but only an investigator confirms fraud, and that button stays locked while any fact is unverified. One caveat: the threshold was fitted to this synthetic data, so these numbers are optimistic until it’s recalibrated on real decisions.

**KO**
3번 아이디어는 포트폴리오 단위 사기 탐지입니다. 탐지기 4종이 기관을 가로질러 봅니다. 등록되지 않은 고용주 전화번호 공유, 1년 안에 여러 채를 주거용으로 신청, AVM보다 훨씬 높은 감정가, 차입자끼리 똑같은 급여명세입니다. 상위 10건 정밀도는 90%, 상위 30건이 심어 둔 고리 13개 중 92%를 찾습니다. 검토 기준선을 두면 조사관 업무가 42% 줄고, 실제 사기 사건이 모니터링으로 빠진 경우는 없었습니다.
에이전트는 순위와 초안만 만들고, 사기 확정은 조사관만 합니다. 확인되지 않은 근거가 하나라도 있으면 버튼이 잠깁니다. 주의할 점은, 기준선을 이 합성 데이터에 맞춰 정했기 때문에 실제 판정으로 다시 맞추기 전까지 이 수치는 낙관적이라는 것입니다.

---

## 10. Idea 4 — Checking quotes trades review time for zero missed risk (1:00)

**EN**
Idea four: a review assistant for lenders’ AI-use disclosures, against eight criteria from inventory to incident handling. The table is the honest trade-off. With quote checking off, agreement with truth looks better — 91.7% — but three risky findings slip through as PASS, where the model turned a vague answer into a confident sentence. With it on, missed risk is zero out of 29, and 67 findings go to a person instead of 22.
The server also enforces the rules of determination: no “satisfactory” while a gap is open, and a name and a reason on every change. The criteria are illustrative, built from a summary of the 2026 expectations.

**KO**
4번 아이디어는 대출 기관의 AI 사용 공개 문서를 검토하는 도우미이고, 목록부터 사고 대응까지 기준 8개로 봅니다. 이 표가 솔직한 맞바꿈입니다. 인용 검증을 끄면 정답 일치율이 91.7%로 더 좋아 보이지만, 모델이 모호한 답을 확신 있는 문장으로 바꾼 위험 항목 3건이 PASS로 빠져나갑니다. 켜면 놓친 위험은 29건 중 0건이고, 사람에게 가는 항목이 22건에서 67건으로 늘어납니다.
판정 규칙은 서버가 강제합니다. GAP이 남아 있으면 '만족' 판정을 못 하고, 모든 변경에 이름과 사유가 필요합니다. 기준은 2026년 요구 사항 요약에서 만든 예시입니다.

---

## 11. Idea 6 — Six of seven determinations rebuild from the log alone (1:00)

**EN**
Idea six is the audit record layer under that review desk. Every model call — prompt, output, model version — every rule evaluation, every override and determination is hash-chained to the one before. Reconstructable means: re-read the retained documents and prompts, replay the rules, re-apply the overrides, and get the same hashes. Six of seven determinations pass that test, across 117 events with no break.
The one that fails is the interesting one. That lender was reviewed with a vendor GenAI tool with retention switched off, so only hashes remain. The failure isn’t in the log; it’s in the retention setting — which is exactly the vendor risk the note warned about, now with a number on it.

**KO**
6번 아이디어는 그 검토 도구 아래에 있는 감사 기록 계층입니다. 모델 호출마다 프롬프트, 출력, 모델 버전을, 규칙 평가, 수정, 판정을 모두 앞 기록과 해시로 묶습니다. 재구성 가능하다는 것은 보존된 문서와 프롬프트를 다시 읽고, 규칙을 재실행하고, 수정을 다시 적용했을 때 같은 해시가 나온다는 뜻입니다. 판정 7건 중 6건이 통과했고, 이벤트 117개에 끊김이 없습니다.
실패한 한 건이 중요합니다. 그 기관은 보존 기능을 끈 외부 업체 GenAI 도구로 검토되어 해시만 남았습니다. 문제는 기록 계층이 아니라 보존 설정에 있었고, 노트가 경고한 외부 업체 위험을 수치로 보여 줍니다.

---

## 12. Idea 7 — A higher average can still fail the swap gate (1:10)

**EN**
Idea seven: can we swap the model today? The pipeline knows a model only as one function, so swapping is a config change, and the decision comes from a gate on 240 golden questions. “Frontier-new” passes: 98.3% against the incumbent’s 91.3%, fewer hallucinations, statistically significant. “Fast-small” fails almost everything.
The one to remember is “regressed”. It beats the incumbent by 3.8 points on average, but it invents missing fields nearly twice as often. A leaderboard of averages would have shipped it; the gate holds it, because no category may drop and hallucination may not rise. These are simulated models, so the numbers illustrate the gate, not real vendors.

**KO**
7번 아이디어는 "오늘 모델을 바꿔도 되는가"입니다. 파이프라인은 모델을 함수 하나로만 알기 때문에 교체는 설정 변경이고, 결정은 정답 질문 240개에 대한 게이트가 합니다. frontier-new는 통과합니다. 정확도 98.3%로 현행 91.3%보다 높고, 환각이 적고, 차이가 통계적으로 유의합니다. fast-small은 거의 모든 기준에서 실패합니다.
기억할 모델은 regressed입니다. 평균은 현행보다 3.8%p 높지만, 없는 필드를 지어내는 비율이 두 배 가깝습니다. 평균만 보는 순위표였다면 배포됐을 모델을, 어떤 범주도 떨어지면 안 되고 환각이 늘면 안 된다는 게이트가 막습니다. 모의 모델이므로 수치는 게이트를 설명하기 위한 것이지 실제 업체 성능이 아닙니다.

---

## 13. What the four demos show together (0:50)

**EN**
If you remember one slide, make it this one. Stricter checks don’t make risk disappear; they move it to people. Referrals went from 25 to 29% in SGFairLending. Findings routed to a person went from 22 to 67 in the disclosure desk. So the gate has to measure people’s workload too — and FraudLens shows one way to give some of it back: a review threshold with monitoring cut workload by 42% without losing a fraud case.

**KO**
한 장만 기억하신다면 이 슬라이드입니다. 검증을 강화해도 위험은 사라지지 않고 사람에게 옮겨 갑니다. SGFairLending에서 사람 검토는 25%에서 29%로, 공개 검토 도구에서 사람에게 간 항목은 22건에서 67건으로 늘었습니다. 그래서 게이트는 사람의 업무량도 측정해야 합니다. FraudLens는 그 부담을 일부 돌려주는 방법을 보여 줍니다. 검토 기준선과 모니터링으로, 사기 사건을 놓치지 않고 업무를 42% 줄였습니다.

---

## 14. What these prototypes do not prove yet (0:50)

**EN**
To be clear about the limits: all data, lenders and models are synthetic; the LLMs are simulators of known failure modes; the rule thresholds and AI criteria are illustrative, not Guide text; and the gate thresholds are starting values to agree with compliance.
The next steps follow directly. Encode one real Selling Guide chapter with citations. Connect two real models and run them through every gate — each demo already takes a model through a single adapter. Improve scanned-document extraction. Calibrate fraud weights on real investigator decisions. And unify the audit-log format across all four.

**KO**
한계를 분명히 하겠습니다. 데이터, 기관, 모델은 모두 합성입니다. LLM은 알려진 실패 유형을 흉내 내는 시뮬레이터입니다. 규칙 임계값과 AI 기준은 예시이며 Guide 원문이 아닙니다. 게이트 임계값은 컴플라이언스와 합의할 출발점입니다.
다음 단계는 여기서 바로 나옵니다. 실제 Selling Guide 장 하나를 인용과 함께 규칙화하기. 실제 모델 두 개를 연결해 모든 게이트에 통과시키기. 각 데모가 이미 어댑터 하나로 모델을 받기 때문에 가능합니다. 스캔 서류 추출 개선. 실제 조사관 판정으로 사기 가중치 보정. 그리고 네 데모의 감사 기록 형식 통일입니다.

---

## 15. Try the demos (0:30)

**EN**
All four run in the browser, with no sign-in, at sechan9999.github.io/Fannie. Decisions you make stay in your own browser, and you can export or reset them. The code, tests and README in English and Korean are on GitHub. Thank you — I’m happy to take questions, or open any of the demos live.

**KO**
네 데모 모두 로그인 없이 브라우저에서 sechan9999.github.io/Fannie로 열 수 있습니다. 직접 내린 판정은 본인 브라우저에만 저장되고, 내보내거나 초기화할 수 있습니다. 코드, 테스트, 영어·한국어 README는 GitHub에 있습니다. 감사합니다. 질문을 받거나, 원하시는 데모를 바로 열어 보여 드리겠습니다.

---

### Likely questions (short answers)

- **Is any of this real Fannie Mae data or rules?** No. Data are synthetic; rules and criteria are illustrative and marked “verify” against the current Guide.
- **Why not just trust a high-accuracy model?** ModelSwap’s “regressed” model: higher average, twice the hallucination. Averages hide the failure that matters.
- **Doesn’t sending more to humans defeat the purpose?** It is the cost of zero silent errors. The gate measures that cost per group, and thresholds plus monitoring (FraudLens) bring it back down.
- **What would a pilot need first?** Real documents with consent, one real model behind the existing adapter, and compliance sign-off on gate thresholds.
