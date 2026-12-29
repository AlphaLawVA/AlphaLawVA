<h1 align="center">
  <img src="docs/images/logo-white-3d.webp" alt="AlphaLawVA" width="600">
</h1>

<p align="center"><strong>부동산 계약이 처음인 20~30대를 위한 AI 법률 파트너</strong></p>

<p align="center">
  <a href="https://github.com/AlphaLawVA/AlphaLawVA/actions/workflows/python-ci.yml"><img src="https://github.com/AlphaLawVA/AlphaLawVA/actions/workflows/python-ci.yml/badge.svg" alt="Python CI"></a>
</p>

계약서와 등기사항전부증명서를 읽어 확인할 점을 짚어 주고, 특약과 내용증명 초안을 쓰고, 내 상황과 비슷한 판례를 찾아 줍니다. 관련 법령을 검색해 답의 근거로 쓰고, 비슷한 판례를 참고 자료로 함께 보여 줍니다.

## 화면

| 메인 화면 | 계약서 검토: 특약 |
|---|---|
| ![메인 화면](docs/images/home.jpg) | ![계약서의 특약을 검토한 결과](docs/images/contract-review.jpg) |
| **계약서 검토: 관련 법령과 판례** | **계약서 검토: 등본** |
| ![특약 검토 결과에 연결된 법령과 판례](docs/images/review-evidence.jpg) | ![등본의 근저당을 검토한 결과](docs/images/registry-review.jpg) |
| **특약 생성** | **내용증명 생성** |
| ![일상 표현으로 만든 특약 초안](docs/images/special-clause.jpg) | ![내용증명 초안](docs/images/certified-letter.jpg) |
| **판례 검색: 목록** | **판례 검색: 상세** |
| ![상황 설명으로 찾은 판례 목록](docs/images/precedent-search.jpg) | ![판례요약, 쉬운요약과 내 상황 비교](docs/images/precedent-detail.jpg) |

계약서와 등본, 내용증명의 이름, 주소, 금액은 시험용으로 만든 가상 정보입니다. 판례는 실제 판례입니다.

## 왜 만들었나

전세나 월세 계약을 처음 하는 사람은 계약서의 어떤 문장이 위험한지, 문제가 생기면 무엇부터 해야 하는지 알기 어렵습니다. 일반 AI에게 물으면 없는 조문이나 판례를 지어낼 수도 있습니다. AlphaLawVA는 계약 전 확인부터 분쟁 대응까지 한곳에서 돕고, 답의 근거를 사용자가 직접 확인할 수 있게 하는 것을 목표로 만들었습니다.

## 주요 기능

법률 용어를 몰라도 쓸 수 있게 만들었습니다. 특약 생성과 판례 검색은 **평소 말하듯 적으면** 됩니다.

### 계약서 검토

계약서와 등본을 대조하고, 관련 법령을 찾아 위험한 특약과 권리관계를 알려 주는 검토 기능

- **입력:** 계약서와 등본 파일
- **처리:** OCR로 읽기 → 사용자 확인 → 규칙으로 권리관계와 주소 점검 → 법령 검색 → 생성 모델이 분석
- **결과:** 주의, 확인, 문제없음 표시와 이유, 수정 문구, 협상 방법

### 특약 생성

말하듯 적은 요구를 계약서에 넣을 문구로 바꾸는 특약 작성 기능

- **입력:** "반려견 한 마리를 키우고 싶어요"처럼 편하게 쓴 문장. 계약서를 올리지 않아도 되고, 정하지 못한 조건은 비워 둬도 됩니다.
- **처리:** 분류 모델이 요청 확인 → 법령 검색 → 생성 모델이 작성 → 숫자와 인용 근거를 코드로 검사
- **결과:** 특약 초안과 협상 방법

### 판례 검색

겪은 일을 말하듯 적으면, 문장의 의미로 비슷한 판례를 찾는 검색 기능

- **입력:** "전세 계약이 끝났는데 집주인이 보증금을 돌려주지 않아요"처럼 편하게 쓴 문장. 사건번호나 법률 용어를 몰라도 됩니다.
- **처리:** 분류 모델이 질문 범위 확인 → 검색 모델이 판례를 의미 기반으로 검색 → 고른 판례를 생성 모델이 내 상황과 비교
- **결과:** 판례 최대 10건, 판례요약과 쉬운요약, 비교 설명, 판례 전문

### 내용증명 생성

계약 정보와 사실관계로 상대방에게 보낼 문서를 쓰는 초안 작성 기능

- **입력:** 계약 정보, 있었던 일, 요구 사항, 이행 기한(선택)
- **처리:** 범위와 빠진 정보 확인 → 관련 법령과 판례 검색 → 검색된 법령을 근거로 초안 작성 → 당사자, 금액, 날짜, 인용 법령을 코드로 검사
- **결과:** 내용증명 초안, 보낸 뒤 할 일, 참고 판례

전세, 월세, 매매 계약을 지원합니다. 로그인하면 결과를 마이페이지에 저장할 수 있습니다.

## 동작 구조

```mermaid
flowchart LR
    U[사용자] --> F[Next.js 화면]
    F --> A[FastAPI 서버]
    A --> O[Google Document AI<br/>계약서와 등본 OCR]
    A --> G[LangGraph 작업 흐름]
    G --> R[BGE-M3 검색<br/>KURE 리랭커]
    R --> C[(ChromaDB<br/>법령과 판례)]
    G --> L[GPT, Gemini<br/>생성과 분류]
    A --> M[(MySQL<br/>확정 정보와 저장 결과)]
    F --> S[Supabase Auth]
```

AI가 쓴 답을 그대로 내보내지 않습니다. 계약서 검토와 특약 생성, 내용증명은 다음 순서를 거칩니다.

1. 입력이 서비스 범위에 맞는지, 필요한 정보가 있는지 확인합니다.
2. 관련 법령과 판례를 검색합니다.
3. 검색된 법령을 근거로 결과를 만들고, 판례는 참고 자료로 따로 보여 줍니다.
4. 형식과 인용한 근거를 코드로 검사하고, 문제가 있으면 다시 쓰게 합니다.
5. 그래도 통과하지 못한 결과는 내보내지 않습니다.

## 기술 스택

| 영역 | 사용 기술 |
|---|---|
| 화면 | Next.js 16, React 19, TypeScript |
| 서버 | Python, FastAPI, Pydantic |
| AI 흐름 | LangGraph, GPT-6.1 Terra(생성), Gemini 3.5 Flash-Lite(입력 분류) |
| 검색 | ChromaDB, BGE-M3(임베딩), KURE-Reranker-nano(재정렬) |
| 문서 인식 | Google Document AI |
| 저장과 인증 | MySQL, Supabase Auth |
| 자동 검사 | GitHub Actions, Ruff, unittest |

## 기술을 고른 근거

모델과 검색 방식은 직접 만든 평가 데이터로 비교해서 골랐습니다.

### 1. 법령 검색: 리랭커로 정답을 더 많이 찾기

법령 질문 50개로 비교했습니다. 많이 쓰는 BM25 혼합 검색은 우리 데이터에서 오히려 성능이 낮아 쓰지 않았고, 검색 결과를 다시 정렬하는 리랭커를 붙였습니다.

| 방식 | Recall@3 |
|---|---:|
| 벡터 검색 + BM25 혼합(RRF) | 16.4% |
| 벡터 검색(BGE-M3) | 37.3% |
| **벡터 검색 + KURE-Reranker-nano (적용)** | **52.5%** |

Recall@3은 정답 조문 중 상위 3개 안에 들어온 비율입니다.

### 2. 관련 판례: 더 비슷한 판례를 위로 올리기

질문 20개의 후보 청크 865개에 관련도를 0~3점으로 매겨 비교했습니다. 계약서 검토, 특약 생성, 내용증명의 관련 판례에 적용했고, 판례 검색 화면은 벡터 검색 순서를 그대로 씁니다.

| 방식 | NDCG@5 | Precision@3 |
|---|---:|---:|
| 벡터 검색(BGE-M3) | 0.601 | 0.667 |
| 벡터 검색 + BGE-reranker-v2-m3 | 0.727 | 0.783 |
| **벡터 검색 + KURE-Reranker-nano (적용)** | **0.756** | **0.833** |

### 3. 생성 모델: 근거 없는 말을 가장 적게 하는 모델

계약서 검토와 특약 생성 32개 항목을 같은 조건으로 만들고, 다른 AI 모델로 채점했습니다.

| 모델 | 근거 충실도 | 근거 없는 주장 | 비용 |
|---|---:|---:|---:|
| Gemini 3.5 Flash-Lite | 48.3% | 18건 | $0.12 |
| Claude Sonnet 5.5 | 79.3% | 22건 | $0.84 |
| **GPT-6.1 Terra (적용)** | **88.7%** | **5건** | **$0.22** |

문항 수가 많지 않고 생성 모델은 AI가 채점했으므로, 작은 차이보다는 후보를 고르는 참고 자료로 봐 주세요. 실험 조건과 한계는 [RAG 모델 비교](docs/RAG_MODEL_COMPARISON.md)와 [판례 리랭커 평가](ml/evaluation/precedents/results/reranker_v02_20q_graded_20261112/report.md)에 있습니다.

## 데이터와 개인정보

법령과 판례 모두 법제처 [국가법령정보 공동활용](https://open.law.go.kr) Open API로 수집했습니다.

| 단계 | 법령 ([@ooheunsu](https://github.com/ooheunsu)) | 판례 ([@minju0611](https://github.com/minju0611)) |
|---|---|---|
| **수집** | 현행 법령 598개 확보(법률, 시행령, 시행규칙 등) | 판례 13,820건 확보 |
| **선별** | 법령명, 목적 조항, 조문 속 핵심 용어로 관련성을 점수화하고, 규칙 분류와 사람 검토를 단계별로 거쳐 주거용 부동산 계약 관련 법령 103개 선별 | 판시사항, 판결요지, 주문, 청구취지, 이유를 단계별 분류에 활용해 관련 판례 3,015건 선별 |
| **전처리** | XML 원문을 조, 항, 호, 목 계층 구조의 JSON으로 재구축. 단위마다 `node_id`와 상위 단위를 가리키는 `parent_node_id`를 붙여 원래의 상하 관계 유지 | 판결 원문 항목 분리, 출처 정보 보존, 판례요약과 쉬운요약 생성 |
| **청킹** | 조문 단위로 나누고 너무 긴 조문은 분할해 검색 청크 8,933개 구축 | 판결 이유와 판례요약으로 검색 청크 24,267개 구축 |
| **임베딩과 벡터 DB** | BGE-M3로 임베딩해 ChromaDB 구축 | BGE-M3로 임베딩해 ChromaDB 구축 |

**개인정보:** OCR 글자에서 주민등록번호, 전화번호, 계좌번호를 가립니다. 올린 파일은 OCR 뒤에 지우고, 확정한 계약 정보는 AES-256-GCM으로 암호화해 저장합니다.

## 포스터와 로고

프로젝트 전체를 한 장으로 정리한 포스터입니다. 누르면 크게 볼 수 있습니다. 만든 당시 기준이라 일부 수치는 본문과 조금 다를 수 있습니다.

<p align="center">
  <a href="docs/images/poster.webp"><img src="docs/images/poster.webp" alt="AlphaLawVA의 기능별 작동 흐름, 데이터, 모델 비교, 기술 구조와 발전 계획을 정리한 포스터" width="720"></a>
</p>

로고는 집 모양의 A로 부동산 서비스임을 나타냅니다.

| 기본형 | 입체형: 남색 | 입체형: 흰색 |
|:---:|:---:|:---:|
| <img src="docs/images/logo-white.webp" alt="남색 바탕의 흰색 기본 로고" width="260"> | <img src="docs/images/logo-navy-3d.webp" alt="흰 바탕의 남색 입체 로고" width="260"> | <img src="docs/images/logo-white-3d.webp" alt="남색 바탕의 흰색 입체 로고" width="260"> |

## 시작하기

필요한 것은 Python 3.11, Node.js 20.9 이상입니다. 데이터베이스까지 쓰려면 Docker도 필요합니다.

```bash
git clone https://github.com/AlphaLawVA/AlphaLawVA.git
cd AlphaLawVA
```

**서버**

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-api.txt -r requirements-embedding.txt
cp .env.example .env             # Windows: copy .env.example .env
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

**화면** (새 터미널에서 실행)

```bash
cd frontend
npm ci
npm run dev
```

- 화면은 `http://localhost:3000`, API 문서는 `http://127.0.0.1:8000/docs`에서 볼 수 있습니다.
- AI 기능을 쓰려면 `.env`에 API 키를 넣고 기능별 설정을 켜야 합니다.
- 임베딩 모델과 법령, 판례 벡터 DB는 용량이 커서 저장소에 없습니다. 이 파일이 없으면 검색이 필요한 기능은 동작하지 않습니다.

자세한 방법은 [서버 준비](docs/SERVER_SETUP.md)와 [MySQL 준비](docs/MYSQL_DOCKER_DEV.md)를 참고하세요.

**검사**

```bash
pip install -r requirements-dev.txt
ruff check .
python -m unittest discover -s tests -p "test_*.py"
```

## 폴더 구조

```text
AlphaLawVA/
├── api/                      # FastAPI 서버
│   ├── routers/              #   요청과 응답
│   ├── services/             #   기능별 처리, 저장, 외부 서비스 연결
│   ├── models/               #   요청과 응답 데이터 형식
│   └── dependencies/         #   로그인 확인
├── ml/
│   ├── agent/                # LangGraph 작업 흐름과 결과 검사
│   ├── rag/                  # 법령과 판례 검색, 리랭커
│   ├── document_processing/  # 계약서와 등본 OCR 결과 정리
│   ├── data_collection/      # 법령과 용어 수집
│   ├── preprocessing/        # 데이터 정리
│   ├── embedding/            # 벡터 DB 만들기
│   └── evaluation/           # 검색과 생성 모델 평가
├── precedents/               # 판례 수집, 분류, 요약
├── frontend/                 # Next.js 화면
├── data/                     # 선정 목록과 평가 데이터
├── tests/                    # 백엔드 테스트
└── docs/                     # 설계와 실험 문서
```

## 팀

| 영역 | [@ooheunsu](https://github.com/ooheunsu) | [@minju0611](https://github.com/minju0611) |
|---|---|---|
| **데이터** | 법령 수집부터 벡터 DB 구축까지 | 판례 수집부터 벡터 DB 구축까지, 판례 쉬운요약 구축 |
| **기능** | 계약서와 등본 OCR, 계약서 검토, 특약 생성 | 판례 검색, 내용증명 생성 |
| **평가** | 계약서 검토와 특약 생성에 쓸 검색 모델, 리랭커, 생성 모델 비교 | 판례 검색과 내용증명에 쓸 검색 모델, 리랭커, 생성 모델 비교 |
| **저장과 계정** | 계약 정보 암호화 저장, 검토와 특약 결과 저장 | 회원가입 및 로그인, 판례 즐겨찾기와 내용증명 저장 |

## 현재 상태와 한계

- 2026년 졸업 작품으로 만든 서비스이고, 아직 공개 배포하지 않았습니다.
- 결과는 참고용 초안이며 변호사의 법률 자문을 대신하지 않습니다. 중요한 계약과 분쟁은 원문과 전문가의 확인이 필요합니다.
- 정해진 표준 양식의 계약서를 기준으로 만들어, 다른 양식은 잘 읽지 못할 수 있습니다.
- 실제 이용자의 문서를 받으려면 개인정보 보관 기간과 동의 절차를 더 갖춰야 합니다.
