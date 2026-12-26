# AlphaLawVA

**부동산 계약이 처음인 20~30대를 위한 AI 법률 파트너**

[![Python CI](https://github.com/AlphaLawVA/AlphaLawVA/actions/workflows/python-ci.yml/badge.svg)](https://github.com/AlphaLawVA/AlphaLawVA/actions/workflows/python-ci.yml)

계약서와 등기사항전부증명서를 읽어 확인할 점을 짚어 주고, 특약과 내용증명 초안을 쓰고, 내 상황과 비슷한 판례를 찾아 줍니다. 관련 법령과 판례를 먼저 검색해 답을 만들고, 찾은 근거를 함께 보여 줍니다.

## 화면

| 메인 화면 | 계약서 검토: 특약 |
|---|---|
| ![메인 화면](docs/images/home.jpg) | ![계약서의 특약을 검토한 결과](docs/images/contract-review.jpg) |
| **계약서 검토: 등본** | **특약 생성** |
| ![등본의 근저당을 검토한 결과](docs/images/registry-review.jpg) | ![일상 표현으로 만든 특약 초안](docs/images/special-clause.jpg) |
| **판례 검색** | **내용증명 생성** |
| ![상황 설명으로 찾은 판례 목록](docs/images/precedent-search.jpg) | ![내용증명 초안](docs/images/certified-letter.jpg) |

계약서와 등본, 내용증명의 이름, 주소, 금액은 시험용으로 만든 가상 정보입니다. 판례는 실제 판례입니다.

## 왜 만들었나

전세나 월세 계약을 처음 하는 사람은 계약서의 어떤 문장이 위험한지, 문제가 생기면 무엇부터 해야 하는지 알기 어렵습니다. 일반 AI에게 물으면 없는 조문이나 판례를 지어낼 수도 있습니다. AlphaLawVA는 계약 전 확인부터 분쟁 대응까지 한곳에서 돕고, 답의 근거를 사용자가 직접 확인할 수 있게 하는 것을 목표로 만들었습니다.

## 주요 기능

| 기능 | 하는 일 |
|---|---|
| **계약서 검토** | 계약서와 등본을 OCR로 읽고, 사용자가 확인한 내용을 바탕으로 특약과 권리관계에서 확인할 점을 근거와 함께 알려 줍니다. |
| **특약 생성** | "고양이를 키우고 싶어요" 같은 일상 표현을 계약서에 넣을 특약 초안으로 바꿉니다. |
| **판례 검색** | 겪고 있는 상황을 문장으로 적으면 비슷한 판례를 찾아 쉬운 요약과 비슷한 점을 보여 줍니다. |
| **내용증명 생성** | 계약 정보와 사실관계로 내용증명 초안을 쓰고, 보낸 뒤 할 일을 안내합니다. |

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
3. 검색된 근거를 참고해 결과를 만듭니다.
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
| BGE-reranker-v2-m3 | 0.727 | 0.783 |
| **KURE-Reranker-nano (적용)** | **0.756** | **0.833** |

### 3. 생성 모델: 근거 없는 말을 가장 적게 하는 모델

계약서 검토와 특약 생성 32개 항목을 같은 조건으로 만들고, 다른 AI 모델로 채점했습니다.

| 모델 | 근거 충실도 | 근거 없는 주장 | 비용 |
|---|---:|---:|---:|
| Gemini 3.5 Flash-Lite | 48.3% | 18건 | $0.12 |
| Claude Sonnet 5.5 | 79.3% | 22건 | $0.84 |
| **GPT-6.1 Terra (적용)** | **88.7%** | **5건** | **$0.22** |

문항 수가 많지 않고 생성 모델은 AI가 채점했으므로, 작은 차이보다는 후보를 고르는 참고 자료로 봐 주세요. 실험 조건과 한계는 [RAG 모델 비교](docs/RAG_MODEL_COMPARISON.md)와 [판례 리랭커 평가](ml/evaluation/precedents/results/reranker_v02_20q_graded_20261112/report.md)에 있습니다.

## 데이터와 개인정보

- **법령:** 국가법령정보 공동활용 Open API에서 모아 주거용 부동산 계약과 관련된 103개 법령을 골랐습니다.
- **판례:** 모은 판례 중 주거용 부동산과 관련 있는지 검토한 680건만 검색에 사용합니다.
- **개인정보:** OCR 글자에서 주민등록번호, 전화번호, 계좌번호를 가립니다. 올린 파일은 OCR 뒤에 지우고, 확정한 계약 정보는 AES-256-GCM으로 암호화해 저장합니다.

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

| 팀원 | 주로 맡은 일 |
|---|---|
| [@ooheunsu](https://github.com/ooheunsu) | 계약서와 등본 OCR, 계약서 검토, 특약 생성, 법령 수집과 벡터 DB, 생성 모델 평가 |
| [@minju0611](https://github.com/minju0611) | 판례 수집과 요약, 판례 검색, 내용증명 생성, 로그인, 판례 검색 평가 |

## 현재 상태와 한계

- 2026년 졸업 작품으로 만든 서비스이고, 아직 공개 배포하지 않았습니다.
- 결과는 참고용 초안이며 변호사의 법률 자문을 대신하지 않습니다. 중요한 계약과 분쟁은 원문과 전문가의 확인이 필요합니다.
- 정해진 표준 양식의 계약서를 기준으로 만들어, 다른 양식은 잘 읽지 못할 수 있습니다.
- 실제 이용자의 문서를 받으려면 개인정보 보관 기간과 동의 절차를 더 갖춰야 합니다.
