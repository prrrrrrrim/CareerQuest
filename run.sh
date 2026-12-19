#!/usr/bin/env bash
# Start CareerQuest on http://localhost:8000
# Optional: CQ_EMBEDDER=tfidf (force offline embeddings) | CQ_OLLAMA_MODEL=llama3 (local LLM rewrites)
cd "$(dirname "$0")"
exec python3 -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
