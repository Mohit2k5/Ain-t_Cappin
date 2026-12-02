# Deployment Notes (`deployment_notes.md`)

## 1. Production Configuration

Production deployment on Northflank (512MB RAM tier) must retain lightweight deterministic embeddings while using the selected `V3` prompt:

```env
USE_LIGHTWEIGHT_EMBEDDINGS=true
RAG_PROMPT_VERSION=v3
GEMINI_MODEL=gemini-2.5-flash
```

- **Backend Dockerfile (`backend/Dockerfile`):** Sets `ENV USE_LIGHTWEIGHT_EMBEDDINGS=true` and `CMD` with dynamic `${PORT:-8000}` expansion.
- **No Sentence Transformer Loading in Production:** When `USE_LIGHTWEIGHT_EMBEDDINGS=true`, `EmbeddingService` skips importing `torch` and `sentence-transformers`, keeping startup instantaneous (<1s) and process memory well within Northflank's 512MB limit.
- **Verified Local Lightweight Compatibility (E5):** `10/10` passed in `evaluation/milestone3/end_to_end/local_lightweight_results.csv` (`3.72s`–`6.60s` per fact-check, `0.002s` for HTTP 422 validation).

## 2. Pending Production Verification (Experiment E7 & E8)

Per team approval policy, changes have **not** been pushed or deployed automatically. Once the team commits, pushes to `main`, and Northflank redeploys:

```powershell
cd D:\Ain't_Cappin\backend
.\.venv\Scripts\python.exe scripts/evaluate_end_to_end.py --base-url https://v1--ain-t-cappin--v858ms7syn8f.code.run --label production-lightweight
```

Confirm in Northflank environment variables:
- `USE_LIGHTWEIGHT_EMBEDDINGS=true`
- `RAG_PROMPT_VERSION=v3`
- `GEMINI_API_KEY`, `TAVILY_API_KEY`, `ALLOWED_ORIGINS=https://ain-t-cappin.pages.dev`
