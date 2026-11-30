# Repo rules for AI assistants (bioforge: disease risk and doctor-visit advisor)

## What this project is
A decision-support prototype. It estimates a risk band for hypertension, diabetes, stroke, obesity and
chronic kidney disease, gives rule-based advice on seeing a doctor, and keeps a patient history.
It is NOT a diagnosis tool and NOT cleared for real patients.

## Non-negotiable safety and wording rules
1. Never write text that says or implies a person WILL get, develop, avoid, prevent or cure a condition.
2. Never write text that says a change in habit WILL lower, reduce or improve anyone's risk or health.
   The datasets are cross-sectional. They show association, not cause.
3. Approved phrasing for estimates is "people whose answers look like these tend to have ... in this data".
4. The language model (Gemma) never decides risk, advice levels, thresholds, numbers or guideline claims.
5. Doctor-visit advice comes only from config/guidelines.yaml rules. Never invent a clinical threshold.
   Read thresholds from config. Do not hard-code 23, 25, 140, 90 or any clinical constant in code.
6. Do not log, print or store health values anywhere except the signed-in user's own saved record.
7. Never read or touch the locked 20 percent test sets, data/raw, or retrain models unless asked.

## Engineering rules
- Python 3.11, FastAPI, pydantic, scikit-learn, LightGBM. Web: React 19, Vite, TypeScript, plain CSS,
  framer-motion. Do not add a new library without asking first.
- Reuse existing code: src/api/service.py (Assessor, derive_features), src/models/scoring.py
  (score_disease), src/rules/engine.py and expressions.py, src/common.py (config loader),
  src/api/schemas.py (request_model, canonical_values). Do not duplicate their logic.
- Every new clinical or wording constant goes in a config/*.yaml file, not in code.
- Every endpoint except /health, /form-config and /guidelines needs Depends(current_user).
- Keep user data isolated by uid. Never accept a user id from a request body.
- Do not weaken, delete or skip existing tests to make something pass.
- Do not commit secrets, .env files or service account keys.

## Working style
- Before editing, list the files you will change and why, then wait if the task is ambiguous.
- Make the smallest change that satisfies the task. Do not refactor unrelated code.
- After editing, run: .venv/bin/python -m pytest, .venv/bin/ruff check ., and (cd web && npm run build).
- If a rule above conflicts with a request, stop and say so instead of choosing silently.
- Report what you did NOT do or could not verify.
