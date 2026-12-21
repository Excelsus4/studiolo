<div align="center">

<p align="center">
  <img src="https://upload.wikimedia.org/wikipedia/commons/b/b1/Antonello_da_Messina_-_St_Jerome_in_his_study_-_National_Gallery_London.jpg" height="220" alt="서재의 성 히에로니무스 — 안토넬로 다 메시나, 1475년경" />
  &nbsp;&nbsp;
  <img src="https://upload.wikimedia.org/wikipedia/commons/c/c7/Studiolo_Montefeltre.jpg" height="220" alt="페데리코 다 몬테펠트로의 스투디올로 — 우르비노 두칼레 궁전, 1476년경" />
</p>

# 🕯️ Studiolo (스투디올로)

### *단독 레포로 빼기엔 작지만 실사용 퀄리티가 아까운 AI 대화 시드·고밀도 프롬프트·작은 실험작들을 모아두는 르네상스 개인 서재.*

<p>
  <a href="./README.md">English</a> · <a href="./README.ko.md"><strong>한국어</strong></a>
</p>

<p>
  <img src="https://img.shields.io/badge/%ED%98%95%EC%8B%9D-%EC%88%9C%EC%88%98_%ED%8F%89%EB%AC%B8_%EC%8B%9C%EB%93%9C-8E2F21?style=for-the-badge" alt="순수 평문 시드" />
  <img src="https://img.shields.io/badge/%EC%82%AC%EC%9A%A9%EB%B2%95-%EB%B3%B5%EC%82%AC_%26_%EB%B6%99%EC%97%AC%EB%84%A3%EA%B8%B0-5C4E3F?style=for-the-badge" alt="복사 및 붙여넣기" />
  <img src="https://img.shields.io/badge/%EC%9D%98%EC%A1%B4%EC%84%B1-0-2F5D62?style=for-the-badge" alt="의존성 0" />
</p>

> *'스투디올로(Studiolo)'는 르네상스 학자와 군주의 작은 개인 서재이자 호기심의 방입니다 — 거대한 공방 작업대에 올리기엔 작지만, 곁에 두고 꺼내 보고 싶은 사유와 작은 도구들을 모아두는 공간입니다.*
>
> **Studiolo**는 단독 저장소를 따로 둘 만큼 크진 않지만, 실제 대화에서 기대 이상의 품질을 보여준 독립형 프롬프트와 대화 시드들을 폴더별로 가볍게 모아두는 저장소입니다.

</div>

---

## 📚 수록 시드

| 폴더 | 시드 / 도구 | 언어 | 설명 |
|---|---|---|---|
| [`philosophy-study/`](./philosophy-study/philosophy_study_seed.md) | **철학 사유 파트너 시드 v5.5** | 한국어 | 교과서 암기·강의·설문·심리상담 루프 없이, 내 관심사와 일상의 화두에서 출발해 자연스럽게 철학을 사유하도록 돕는 대화 엔진 시드 |
| [`philosophy-study/benchmark/`](./philosophy-study/benchmark/README.ko.md) | **철학 사유 & 모델 기질(MBTI) 벤치마크** | Python (stdlib) · 한국어 | 단일 패스 27축 Jev 채점 기반의 소모성 다중 턴 스파링 벤치마크 & 16종 모델 기질 프로파일러 ([8종 모델 실측 비교표](./philosophy-study/benchmark/baselines/SUMMARY.md) 및 [전체 HTML 성적표](./philosophy-study/benchmark/baselines/scorecard_report.html) 수록) |

---

## ⚡ 사용 방법

설치나 CLI 설정 없이 바로 씁니다:

1. 위 표에서 원하는 시드 `.md` 파일을 엽니다 (GitHub에서 **Raw** 버튼을 누르면 깔끔하게 복사할 수 있습니다).
2. 사용 중인 AI의 맞춤 지침이나 새 채팅 첫 메시지에 그대로 붙여넣습니다 (**Gemini Gem**, **일반 Gemini 채팅**, **Claude Project**, **ChatGPT Custom GPT** 등).
3. 지금 머릿속에 있는 관심사나 질문을 바로 던집니다 *(사유 스파링 시드는 프론티어 모델에서 추론 강도/사고 수준을 **낮음(`Low` / 빠른 응답)**으로 둘 때 가장 경쾌하게 작동합니다)*.

> **Tip (NotebookLM / Gemini Notebook 등 소스 기반 도구):** 소스 제약으로 일상 화두가 막히지 않도록 시드는 소스(자료)가 아니라 **채팅 맞춤 지침**에 넣고, 함께 읽거나 다룰 자료만 소스로 추가하세요.

---

## 🧩 자매 저장소 (르네상스 크래프트 스위트)

설치형 코딩 에이전트 스킬들은 별도 저장소에서 관리합니다:

- **[Sinopia](https://github.com/Excelsus4/sinopia)** — 일상어 착수 상담 & 격리된 시니어 사전 검토
- **[Sfumato](https://github.com/Excelsus4/sfumato)** — 이중 트랙 교차 도메인 아이디어 발산
- **[Senato](https://github.com/Excelsus4/senato)** — 다중 의석 트레이드오프 합의·심의
- **[Bottega](https://github.com/Excelsus4/bottega)** — 의도 보존 위임 & 다면 감사 툴킷
- **[Sprezzatura](https://github.com/Excelsus4/sprezzatura)** — 읽기 전용 결함 클러스터 QA 감사

[MIT 라이선스](./LICENSE)로 배포됩니다. 상단의 르네상스 작품 2점은 모두 Wikimedia Commons 퍼블릭 도메인입니다.
