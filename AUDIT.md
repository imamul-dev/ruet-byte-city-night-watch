# Night Watch conformance audit

Compared the restored project against the supplied Problem Statement §§5–14, Rule Language §§1–2 and the P-03 practice fixture. The original bundle has one commit. Its tracked tree matches the separate ZIP, and the repository fixture is byte-identical to the supplied JSON.

| Area | Evidence and limits |
|---|---|
| Event schemas and API | All 15 published types have route validation and positive test traffic. Tests cover all nine named error codes, including replay of a failed update. Individual invalid permutations of every nested field remain untested. |
| Night 0 | All seven statuses and complete JSON objects match over the ASGI route, including the 4-before-3 wave. Independently repeated over local Uvicorn HTTP in sequence order. The fixture is consumed only by tests. |
| Rule compilation | Both official updated rule trees were checked against §1.7. Disabled rules are skipped, lower priority runs first, ties sort by ID, and a matching stop suppresses later matches. A failed update retains the previous ruleset, consumes its sequence and replays its error. |
| Keywords and comparisons | Reviewed the event, built-in and feature tables against aliases, path lookup and feature definitions. All 49 expanded historical feature names have a numerical or text example in the catalogue test. Event paths and built-ins have partial behavioral coverage. Strict booleans, missing facts, negation, mixed list membership and Unicode containment have unit coverage. |
| Ordering and isolation | Tested reverse-order burst of 30, concurrent wave, stale arrival after timeout, payload mismatch, duplicate replay after rule replacement, and two sessions sharing sequence numbers. No production network latency or prolonged multi-session stress measurement. |
| Money and consequences | Tests cover incoming credits, insufficient funds, freeze, hold capacity, FRAUD release and payee marking, internal LEGIT capture and repeated verdict. Window boundaries and every cross-product of rule decisions and ledger state have not been exhausted. |
| Responses | Night 0 includes exact explanation and facts equality. Other tests check selected fields, errors and canonical ACK. Arbitrary paraphrases and explanations outside the practice fixture remain unverified. |
| Hosting and submission | Docker runs one worker. Render blueprint selects one Free instance (can sleep after 15 idle minutes) and manual deployment. State lives in that process and is lost on restart. No live HTTPS, restart recovery, 48-hour uptime or explanation-video verification. Participant Guidelines were referenced in the statement but were not supplied. |

## Known limitations

The compiler uses phrase aliases and heuristic grouping. An unrecognized wording for a published keyword can silently become an undefined fact. Empty-list recognition can collapse an enclosing condition or discard a fact needed in the response. Numeric boundaries and outcome words embedded inside quoted text need additional parser coverage. Complete translation of arbitrary valid desk wording remains unverified.

Feature evaluation scans history for each referenced feature. The 30-request test uses a small history and empty rules. Long-night performance under the eight-second limit is unverified. A persistent host keeps the process running but cannot reconstruct sessions following a process restart.

## Verification

Run the development requirements on Python 3.12 and execute `python -m pytest -q`. Baseline 11 passed. Revised suite 18 passed with zero failures. The README discloses AI assistance. Each team member still needs to walk through compilation, ordered processing and hold capture before submission.
