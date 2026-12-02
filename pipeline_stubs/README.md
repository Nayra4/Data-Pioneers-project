# Stubs (Team 3)

Simple stand-ins for Team 1 and Team 2 functions so the DAG runs end-to-end
before their real modules are merged. They follow the exact contract in
`common/contracts.py`. **Do not build on these** — they get replaced
automatically once `ingestion/`, `processing/`, `quality/` and `ai/` exist.
The enrich stub fakes sentiment from the star rating (model_name =
`stub-rating-heuristic`), so its numbers are NOT real model output.
