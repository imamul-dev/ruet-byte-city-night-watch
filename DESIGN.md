# Night Watch design notes

## Goal
Implement the Mission 01 contract as a deterministic HTTP service. The grader sees only `GET /health` and `POST /decide`; no frontend is needed.

## Decisions
- Python + FastAPI, one Uvicorn worker.
- Deterministic parser and evaluator; no runtime LLM/API dependency.
- One in-memory `Session` per `session_id`, guarded by a per-session async condition/lock.
- Sequence-aware buffering: contiguous events process in `seq` order; a missing sequence waits `gap_timeout_ms`, then the lowest pending sequence advances. Cached responses provide exact duplicate replay.
- Session history is retained in sequence order and used to calculate only the published feature keywords.
- Available balance reflects approved debits and open holds. Analyst verdicts release or capture held amounts; internal transfer credits are applied at the specified time.
- Rules are compiled on `SESSION_START` and every `RULES_UPDATE`; a failed update leaves the prior ruleset active.

## Runtime and hosting constraints
The service must run as one persistent instance with one worker because the competition state is in memory. Do not enable multiple Uvicorn workers or horizontal autoscaling. Keep the process alive throughout the 48-hour evaluation window.

## AI disclosure
ChatGPT (OpenAI) was used for specification analysis, architecture planning, code generation, debugging and test design. Runtime decisions are made by deterministic Python code, not an AI model. Team members must review and be able to explain all submitted code.

## Status
Work in progress. The test suite currently exercises the provided Night 0 fixture, sample rule compilation, strict comparisons, HOLD release, FREEZE, incoming credits, duplicate delivery, out-of-order delivery and a 30-request concurrent burst. The natural-language compiler and full hidden-case conformance still require further audit before submission.
