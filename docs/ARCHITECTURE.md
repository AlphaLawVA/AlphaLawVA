# ARCHITECTURE.md

This document describes the current AlphaLawVA architecture. The first version,
written in June 2026, was a plan made before implementation. It has since been
updated to match what was built, and the main differences are listed under
"Changes from the Initial Plan". Stable coding, security, testing, and reporting
rules belong in `RULES.md`.

## Project Overview

AlphaLawVA helps users handle real-estate legal issues without relying on a
legal expert for every step. The service covers prevention before signing a
contract, contract review and special-clause drafting, and dispute response
after a problem occurs.

The project is being upgraded by a small ML-centered team of two people. The
team will handle frontend, backend, and ML work together.

Database schema, model choice, embedding model, RAG strategy, evaluation setup,
and frontend screen structure reflect the experiments done so far. Treat those
parts as current design choices that may change, not permanent rules.

## Service Scope

Supported transaction types:

- Lease: jeonse and monthly rent
- Sale and purchase

Supported legal areas:

- Registry and ownership relations
- Ownership, mortgage, jeonse rights
- Opposing power
- Preferential repayment right
- Deposit return
- Jeonse fraud
- Contract termination

## Core Features

1. Contract review
   - Analyze risk by clause for lease and sale contracts.
   - Cross-check contract contents with registry documents.

2. Special-clause generation
   - Do not describe the feature as replacing a final legal contract prepared by a legal professional.
   - Generate draft special clauses for lease and sale transactions from the user's request.

3. Certified letter generation
   - Generate draft certified letters or legal notice text for deposit return, contract termination, and jeonse fraud response.
   - Keep statute evidence used for drafting separate from similar precedents
     returned for reference.
   - Follow the provisional workflow and API contract in
     `docs/CERTIFIED_LETTER_DESIGN.md`.

4. Precedent-based dispute search
   - Search similar precedents with a question written in everyday language.
   - Explain how the user's situation and each precedent are similar.

## Current Tech Stack

Languages:

- Python
- TypeScript

Backend:

- FastAPI
- Backend and ML are integrated in the same service boundary.
- The FastAPI entrypoint is `api/main.py`.
- API code may import ML modules from `ml/` while keeping folder responsibilities separate.

Frontend:

- Next.js
- Responsive web UI
- Frontend dependencies should live under `frontend/package.json` unless the team intentionally chooses a different monorepo layout.

AI and RAG:

- LangGraph for the contract review, special-clause, and certified-letter workflows
- `gpt-6.1-terra` for generation and `gemini-3.5-flash-lite` for input scope classification
- BGE-M3 for embeddings and KURE-Reranker-nano for reranking

Document processing:

- Google Document AI for contract and registry OCR

Databases:

- Supabase Auth for account creation, login sessions, and user identity
- MySQL for confirmed contract and registry snapshots, generated-result history,
  favorites, and other application-owned records
- ChromaDB for statute and precedent vector search

Development and deployment:

- GitHub Actions runs Ruff and the unit tests.
- Docker Compose runs the local MySQL server only.
- The service is not publicly deployed yet.

## Project Directory Structure

This is the current structure. New directories may be added as needed, but do
not reorganize or rename existing top-level directories without discussion.

```text
AlphaLawVA/
├── api/
│   ├── main.py
│   ├── routers/
│   ├── services/
│   ├── models/
│   └── dependencies/
├── ml/
│   ├── agent/
│   │   └── certified_letter/
│   ├── rag/
│   ├── document_processing/
│   │   └── contracts/
│   ├── data_collection/
│   │   ├── statutes/
│   │   └── precedents/
│   ├── preprocessing/
│   │   ├── statutes/
│   │   ├── precedents/
│   │   └── legal_terms/
│   ├── embedding/
│   │   └── precedents/
│   └── evaluation/
├── precedents/
├── frontend/
│   ├── package.json
│   ├── package-lock.json
│   └── src/
├── data/
│   ├── contracts/
│   │   └── evaluation/
│   ├── statutes/
│   │   ├── metadata/
│   │   └── evaluation/
│   └── precedents/
│       ├── metadata/
│       └── evaluation/
├── tests/
├── docs/
├── .env.example
├── compose.mysql.yml
├── pyproject.toml
├── requirements-*.txt
└── AGENTS.md
```

Large data and models are kept outside Git. Statute sources, chunks, vector
stores, and the embedding model cache are stored under `data/statutes/`. Precedent
data and reranker models are stored under `local_data/`.

Responsibilities:

- `api/`: FastAPI entrypoint, routers, request/response models, login verification, and backend services.
- `ml/agent/`: LangGraph workflows and output validation.
- `ml/rag/`: statute and precedent retrieval, reranking, and the searchable-precedent list.
- `ml/document_processing/`: extraction and masking of contract and registry OCR results.
- `ml/data_collection/`: statute and legal-term collection, and statute selection
  with its version-controlled configuration.
- `ml/preprocessing/`: statute normalization, precedent chunking, and legal-term processing.
- `ml/embedding/`: vector store builds.
- `ml/evaluation/`: retrieval, reranker, and generation evaluation.
- `precedents/`: precedent collection, classification, and summary generation.
- `frontend/`: Next.js frontend application.
- `data/`: version-controlled selection lists and evaluation datasets.
- `tests/`: backend, ML, and data pipeline tests.
- `docs/`: project instructions, design documents, and experiment records.
- `compose.mysql.yml`: local MySQL server.
- `requirements-*.txt`: Python dependencies split by purpose.
- `AGENTS.md`: repository entrypoint instructions for AI coding agents.

## Layering and Dependency Rules

Keep entrypoints thin and isolate external dependencies behind clear modules.

- FastAPI routers should handle request/response concerns and delegate business, ML, retrieval, and data access logic to explicit modules.
- Frontend components should not directly contain backend, RAG, data collection, or provider API logic.
- Do not call external APIs directly from routers or UI components.
- Keep Open Law API, LLM provider, OCR provider, ChromaDB, and MySQL access behind explicit client, service, repository, or adapter-style modules.
- Asynchronous generation features share only job lifecycle concerns through
  `api/services/job_store.py`: UUID, queued/processing/completed/failed state,
  TTL, Idempotency-Key, request fingerprint, and locking. Feature-specific
  result types, outcomes, and error details remain in each feature service.
- Avoid crossing folder responsibilities only for convenience.

## Data Design

The following structure is in use and may change as experiments and evaluation
progress.

### User Identity and Saved Results

- Supabase Auth owns passwords and login sessions. AlphaLawVA does not store or
  compare raw passwords in MySQL.
- FastAPI verifies the Supabase access token before accepting saved-result or
  favorite requests. The verified token subject is the only source of
  `user_id`; a client-provided user identifier is not trusted.
- MySQL stores application results with that Supabase user UUID. Queries for
  list, detail, update, and deletion must include the verified `user_id`.
- `certified_letter_results` stores searchable metadata in columns and the
  complete generated output in a JSON payload so the result UI can be restored.
- `generation_results` stores contract-review and special-clause results in the
  same way, with a result kind and a source ID that prevents duplicate saves.
- `confirmed_contract_snapshots` and `confirmed_registry_snapshots` store the
  values the user confirmed after OCR, with the payload encrypted by AES-256-GCM.
- `precedent_favorites` stores the original user question, selected precedent
  retrieval result, and similarity-explanation state together. This preserves
  the question-to-precedent grouping required by the My Page UI.
- The current local development tables are created lazily by repository
  adapters when `SNAPSHOT_STORE_BACKEND=mysql`. A migration framework may
  replace this bootstrap behavior before production deployment.

### Precedent DB

- Store 24,267 chunks built from court reasoning and generated summaries in
  ChromaDB with BGE-M3 embeddings.
- The precedent search page uses vector search and keeps its order.
- Related precedents in contract review, special-clause generation, and
  certified-letter generation are retrieved with vector search and then
  reranked with KURE-Reranker-nano.
- All features search only the precedents in the version-controlled eligibility
  list under `data/precedents/metadata/`.

### Statute DB

- Normalize each statute into hierarchical JSON. Every unit has a `node_id` and a
  `parent_node_id`, so the original parent-child relationship is preserved.
- Chunk by article and split only articles that are too long. 8,932 articles
  from 103 statutes are stored in ChromaDB with BGE-M3 embeddings.
- Each chunk keeps the `source_node_id` of the article it came from.
- Retrieve with vector search and rerank with KURE-Reranker-nano.

## Data Collection

### Statutes

- Source: Korean Ministry of Government Legislation Open API (`open.law.go.kr`)
- Search keywords, relevance rules, and selection decisions are version-controlled
  in `ml/data_collection/statutes/config/`.
- Collection flow:
  1. Search the API with the keyword list and collect candidate statutes.
  2. Score relevance from the statute name, purpose article, and key terms in articles.
  3. Select statutes with staged rules and human review.
  4. Collect the XML source of the selected statutes.
  5. Normalize the XML into hierarchical JSON and create article chunks.

### Precedents

- Source: Korean Ministry of Government Legislation Open API
- Search keywords are version-controlled in `precedents/precedent_keywords.py`.
- Collection flow:
  1. Collect candidate precedents with case-name and full-text keywords, including their full text.
  2. Separate the order, claim, and reasoning, and preserve source metadata.
  3. Classify relevance with an LLM in stages, using the issue and holding first
     and other fields for cases that lack them or remain uncertain.
  4. Generate summaries for the 3,015 selected precedents and create chunks.

## Agent Architecture

AlphaLawVA uses bounded LangGraph workflows with fixed steps instead of an
open-ended ReAct loop.

- Contract review: `ml/agent/contract_review_graph.py`
- Special-clause generation: `ml/agent/special_clause_graph.py`
- Certified-letter generation: `ml/agent/certified_letter/graph.py`

Common flow:

1. Check the input. Special-clause and certified-letter requests are also
   classified as in or out of scope.
2. Build search queries and retrieve statutes and related precedents.
3. Generate the result with retrieved statutes as evidence. Precedents are
   returned separately for reference.
4. Validate the format and cited evidence in code, and request one repair when
   validation fails.
5. Do not return a result that still fails validation.

Precedent search does not use LangGraph. `api/services/precedent_search_service.py`
handles scope classification, vector search, and similarity explanations.

## Changes from the Initial Plan

The initial plan is preserved in the Git history of this file.

| Area | Initial plan (June 2026) | Current |
|---|---|---|
| Statute hierarchy | Neo4j graph linked to ChromaDB | Hierarchical JSON with `node_id` and `parent_node_id`; ChromaDB for search |
| Precedent retrieval | Vector search, BM25, and Kiwi hybrid | Vector search; related precedents are also reranked |
| Agent | LangChain and a ReAct-style agent | LangGraph workflows with fixed steps |
| Contract drafting | Contract templates and clause suggestions | Special-clause generation |
| Precedent classification | Local LLM, `True` or `False` | Staged LLM classification, Gemini by default |
| Deployment | Docker and AWS EC2 | Not publicly deployed; Docker for local MySQL only |
