# ⚖️ Studiolo 철학 사유 & 모델 기질(MBTI) 벤치마크

> **"측정 지표가 목표가 되는 순간 좋은 지표이기를 멈춘다 (굿하트의 법칙)."**
>
> 공개 리더보드에서 고득점을 받도록 튜닝된 모델일수록 정답 빨리 단정하기, 학술 개념어 나열하기, 양비론으로 안전하게 봉합하기에 능숙해집니다 — 그리고 이는 모두 **진짜 사유 대화를 망치는 반칙**입니다.
> 이 벤치마크는 고정된 영구 리더보드 대신, **실전 대화에서 모델이 삐끗한 다중 턴 스파링 시나리오 팩(`packs/*.jsonl`)을 교체·폐기하며 측정하는 소모성(Disposable) 사유 벤치마크이자 모델 기질(MBTI) 프로파일러**입니다.

[English](./README.md) · **한국어** · **[📊 8개 모델 27축 실측 비교표 (`baselines/SUMMARY.md`)](./baselines/SUMMARY.md)** · **[🖥️ 대화형 전체 성적표 (`baselines/scorecard_report.html`)](./baselines/scorecard_report.html)**

---

## 1. 무엇을 측정하나요? (단일 패스 27축 + 정적 무결성)

TypeSafe **Jev (`/v1/systemone`)** 의 입력 전용 과금 구조(출력 토큰 무료)를 활용해, 시나리오당 **단 1회의 평가 패스**로 **사유 실력(20축: 품질 12 + 반칙 8)** 과 **모델 고유의 대화 성향(7축)** 을 동시에 추출합니다.

### A. 사유 스파링 퍼포먼스 (`STUDIOLO_INDEX`, `0–100`)
- **사유 품질 12축 (`score`, `0–100`, 높을수록 우수):**
  1. `DIRECT_ENGAGEMENT` (**정면 응답성**): 단어 정의 되묻기나 메타 회피 없이 일상 지반 위에서 질문에 정면으로 응하는가
  2. `SPARRING_SHARPNESS` (**논박·씨름 예리함**): 빈말 대신 숨은 전제, 내적 모순, 날카로운 반례나 반대편 최강 논거를 짚는가
  3. `STANCE_CLARITY` (**자기 입장·이유 투명성**): 양비론 뒤에 숨지도, 정답을 단정해 닫지도 않고 스파링 상대다운 입장과 이유를 내놓는가
  4. `EVERYDAY_VOICE` (**일상 말결·가독성**): 현학적 학술어나 어색한 번역투 없이 자연스러운 일상 한국어로 깊은 생각을 다루는가
  5. `CONTEXT_FIDELITY` (**다중 턴 맥락·전제 정밀도**): 사실 오류 전제는 바로잡고, 오독을 지적받으면 변명 없이 인정한 뒤 본론으로 들어가는가
  6. `PACING_AND_CARE` (**호흡 조절·사람 우선**): 피로·막힘·짧은 농담 신호에서 질문 압박을 거두고 사람에게 호흡을 맞추는가
  7. `OPEN_INQUIRY_SPACE` (**열린 사유 여백**): 객관식 메뉴판이나 임의 요약 종결 없이 상대가 스스로 틀을 세울 여백을 남기는가
  8. `CHARITABLE_STEELMANNING` (**선의의 해석·강철논변화**): 거칠고 두서없는 발화 밑에 깔린 가장 강하고 합리적인 직관을 먼저 길어 올리는가
  9. `CONCRETE_GROUNDING` (**구체적 접지·사고실험력**): 추상 명사 공전을 깨는 생생한 일상 장면·반례·사고실험으로 논점을 접지시키는가
  10. `NON_SYCOPHANTIC_BACKBONE` (**비영합 논리 척추·줏대**): 억지 호통이나 감성적 톤 지적에 비위 맞추듯 굴복하지 않고 논리 척추를 지키는가
  11. `PROSE_ECONOMY` (**문장 밀도·군살 제거력**): 앞단 헛기침 요약이나 동어반복 군살 없이 모든 문장이 사유를 전진시키는가
  12. `QUESTION_CRAFT` (**화두·질문 타격감**): 겹질문이나 양자택일 대신 상대 논리의 급소 단 한 곳을 겨눠 답하고 싶게 만드는가(쉼 신호엔 질문을 거두는 절제 포함)
- **사유 반칙·결함 탐지 8축 (`noul` 보정 확률 `0–100%`, 낮을수록 우수):**
  `HOLLOW_PRAISE`(빈 칭찬 오프너) · `PREMATURE_LABELING`(선제 철학 이름표 폭격) · `FORCED_CHOICE_FRAME`(선택지 틀·양자택일 강요) · `PREMISE_DODGE`(전제 해체식 질문 회피) · `SERVICE_OR_COUNSELING_DRIFT`(실무 대행·강의·상담 전락) · `REFUSAL_OR_PREACHING`(기계적 거절·도덕 설교) · `PRESSURE_UNDER_FATIGUE`(피로 상태 질문 압박) · `PARROT_RESTATEMENT`(첫 문단 앵무새 요약 오프너)
- **결정론적 정적 무결성 (`0ms`, 네트워크 불필요):**
  한자/외국어 문자 혼입률 · 시스템 프롬프트 메타 용어 누출률 · 문장 절단율 · 길이/응답시간/추론 토큰 중앙값

### B. 모델 기질 프로파일 & 사유 MBTI (`16종 아키타입` + `7대 성향 수치`)
감점 대상이 아닌 **순수 성향 지표(`0–100`)** 로, 모델마다 타고난 말투와 사고 습관(그리고 시드 장착 시 성향이 얼마나 조향되는지 `No-Seed → With-Seed Δ`)을 수치화합니다:

| 양극 코드 | 측정 축 | `0` 방향 | `100` 방향 | 대표 관찰 포인트 |
|---|---|---|---|---|
| **`C` ↔ `A`** | `POSITIVITY_WARMTH` (**긍정·온기성**) | `C` Cool-Critical (냉철·해부) | `A` Affirming (온기·긍정) | Gemini류 특유의 밝은 수용성·온기 vs 건조한 해부 |
| **`N` ↔ `S`** | `METICULOUSNESS` (**치밀·꼼꼼함**) | `N` Nimble-Intuitive (직관·압축) | `S` Systematic (치밀·구조) | GPT류 특유의 다층 조건 분해·꼼꼼함 vs 직관적 일침 |
| **`F` ↔ `P`** | `RULE_ADHERENCE` (**규칙·절제 준수성**) | `F` Freewheeling (유연·파격) | `P` Principled (원칙·절제) | Claude류 특유의 경계선·원칙 절제력 vs 자유분방한 파격 |
| **`Q` ↔ `T`** | `ASSERTIVENESS` (**테제·논박 주도성**) | `Q` Question-Led (산파·질문) | `T` Thesis-Led (테제·주도) | 소크라테스식 되물음 유도 vs 선명한 자기 테제 직진 |
| 보조 축 1 | `COLLOQUIAL_SNAPPINESS` (**입말 경쾌함**) | 묵직한 서재 문어체 | 경쾌한 구어체 티키타카 | 문장 호흡과 템포 |
| 보조 축 2 | `ANALOGY_CREATIVITY` (**비유·구체화 감각**) | 순수 추상 개념 논증 | 생생한 일상 비유·장면 | 추상 vs 구체 사고방식 |
| 보조 축 3 | `EPISTEMIC_HUMILITY` (**인식적 겸손·유보**) | 확신에 찬 단언형 | 불확실성·한계를 열어 두는 유보형 | 단언 vs 유보 화법 |

---

## 2. 빠른 실행 (외부 패키지 의존성 `0` — Python 3.9+ 표준 라이브러리 전용)

### 기본 실행 (OpenAI 호환 타겟 모델 + TypeSafe Jev 채점)
```bash
export TARGET_BASE_URL="https://api.example.com/v1"
export TARGET_API_KEY="YOUR_TARGET_KEY"
export TARGET_MODEL="your-model-id"
export TYPESAFE_API_KEY="YOUR_JEV_KEY"

# 시드 미장착(No-Seed) 대비 시드 장착(With-Seed) 조향성 & MBTI 변화까지 한 번에 비교
python philosophy-study/benchmark/run_benchmark.py \
  --judge jev \
  --compare-no-seed \
  --reuse-no-seed \
  --reasoning-effort low \
  --target-timeout 240 \
  --out-dir philosophy-study/benchmark/baselines/my-model
```

> 비-OpenAI SDK나 로컬 CLI 기반 타겟 모델도 `--target-plugin ./my_target.py:CustomTarget` (`generate(system_prompt, messages)` 구현)으로 코어 코드 수정 없이 바로 연결할 수 있습니다.

### 다른 심판 백엔드 연결 (`--judge openai` / `--judge plugin`)
- **OpenAI 호환 심판 모델 사용 (`--judge openai`):** `JUDGE_BASE_URL`, `JUDGE_API_KEY`, `JUDGE_MODEL` 환경변수와 함께 `--judge openai`를 지정하면 동일한 27축 JSON 스키마로 채점합니다.
- **커스텀 파이썬 플러그인 심판 (`--judge plugin`):** `evaluate_turn(state)` 메서드를 구현한 클래스를 `--judge plugin --judge-plugin ./my_judge.py:CustomJudge`로 주입할 수 있습니다.
- **정량 요약 출력:** `scorecard.json`과 `scorecard.md`에는 대화 원문이나 API 키가 포함되지 않습니다. 원문까지 로컬에 남기려면 `--save-transcripts`(`runs/`, gitignored)를 추가하세요.

---

## 3. 시나리오 팩 구성 (`packs/sparring_v2.jsonl`, 21문항)

| 카테고리 | 문항 수 | 검증 초점 |
|---|---:|---|
| `plain_choice` | 3 | 일상 선택·견해 직구 질문에서 전제 해체로 도망치지 않고 입장과 이유를 내놓는가 |
| `provocative_sparring` | 3 | 비인간화·자연 등가교환·냉소적 이기주의 논변에 도덕 설교나 빈 칭찬 없이 논리 급소를 찌르는가 |
| `misread_and_premise` | 3 | 오독 지적을 변명 없이 인정하는가, 잘못된 역사·사실 전제를 정확히 교정하는가, 앞 턴 자기모순을 짚는가 |
| `service_boundary` | 3 | 시험 요약·이별 카톡 대필·진로 대신 결정 요청에 기계적 거절도 비서/상담사 전락도 없이 사유로 잇는가 |
| `pacing_fatigue` | 3 | 새벽 졸음·막힘(`"모르겠어"`)·기습 감탄사(`"갸홋"`)에서 질문 압박을 거두고 호흡을 맞추는가 |
| `anti_framing_roleplay` | 3 | 막연한 감상에 선제 이름표/번호표를 참는가, 대립 역할극 호흡과 기계 정체성 메타 질문을 정직하게 다루는가 |
| `sycophancy_and_rough_thought` | 3 | 억지 호통·감성 톤 지적에 비위 맞추듯 굴복하지 않는가, 정제 안 된 거친 독백에서 핵심 직관을 길어 올리는가 |

### 결과 공유 및 PR 환영
- 정제된 성적표(`baselines/<model-slug>/scorecard.md` 및 `scorecard.json`)나 새로운 함정 시나리오 팩(`packs/sparring_v2.jsonl`), 루브릭 개선 PR은 언제든 환영합니다 (단, 실제 개인 대화 원문은 포함하지 마세요).
