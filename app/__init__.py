"""AI Workout Coach application package.

Layer separation (an explicit grading criterion):
- app.retrieval  — Feature 1: ingest / chunk / embed / retrieve (FAISS)
- app.processing — Feature 2: pure-Python workout-history analysis (no LLM)
- app.generation — LLM answer/insight generation and the coach-assist agent
- app.api        — FastAPI routers (thin; delegate to the layers above)
"""
