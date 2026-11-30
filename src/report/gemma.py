"""Gemma writes the wording only. Any failure or failed check falls back to the template."""

from __future__ import annotations

import json
import logging
import os
from typing import Protocol

import httpx

from src.report import template
from src.report.checker import check_report

log = logging.getLogger("risk_advisor.report")

MAX_NEW_TOKENS = 1100
TEMPERATURE = 0.2
SEED = 42

SYSTEM_PROMPT = """You rewrite structured health-risk data into a short, calm,
plain-language report.

Rules, all mandatory:
- Use ONLY facts that appear in the JSON. Add no medical facts, numbers, tests, medicines,
  guidelines, causes or lifestyle claims.
- Do not diagnose. Never write "you have", "diagnosed" or "you will". Say "your profile shows"
  or "factors that contributed to this estimate". Factors are not causes.
- State the overall doctor-visit advice first, copying overall_visit_text exactly.
- Do not name a medicine. Do not suggest any check that is not in suggested_checks.
- Every disease with status "ok" MUST explain its reasons. Copy at least two factor labels
  exactly as written in its factors list. Never leave a disease section with only the band.
- Use exactly this Markdown structure and these headings:

## Overall advice
(overall_visit_text in bold, then the reasons as bullets)

## <disease name>        (one section for every disease, in the given order)
(the status_line copied exactly on its own line)
(if the status is "ok": one or two sentences beginning "Factors that contributed to this
estimate:", naming the factor labels and whether each raised or lowered it)
(if the disease ALSO has a message: copy it on a new line AFTER the factor sentence. A message
never replaces the factor sentence.)

## Suggested checks
(one bullet per item in suggested_checks, each starting with its exact name; if the list is
empty write this sentence with no bullet: No specific follow-up checks are suggested.)

## Important note
(any notes, then the disclaimer copied exactly)
"""

STRICTER = """

Your previous answer broke a rule: {problems}.
Write it again. Copy wording from the JSON as closely as possible. Do not add any word that
states a number, a time period, a test, a medicine or a guideline unless it is in the JSON."""


class Generator(Protocol):
    def available(self) -> bool: ...

    def generate(self, system: str, user: str) -> str: ...


class OllamaGenerator:
    def __init__(self, model: str, url: str, timeout: float):
        self.model, self.url, self.timeout = model, url.rstrip("/"), timeout

    def available(self) -> bool:
        try:
            tags = httpx.get(f"{self.url}/api/tags", timeout=2).json().get("models", [])
        except (httpx.HTTPError, ValueError):
            return False
        return any(self.model in (t.get("name"), t.get("model")) for t in tags)

    def warm_up(self) -> None:
        """Load the model ahead of the first request. Failures are harmless."""
        try:
            httpx.post(
                f"{self.url}/api/generate", timeout=self.timeout,
                json={"model": self.model, "keep_alive": "15m"},
            )
        except httpx.HTTPError as error:
            log.info("report model warm-up skipped: %s", type(error).__name__)

    def generate(self, system: str, user: str) -> str:
        response = httpx.post(
            f"{self.url}/api/chat",
            timeout=self.timeout,
            json={
                "model": self.model,
                "stream": False,
                "think": False,
                "keep_alive": "15m",
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "options": {
                    "temperature": TEMPERATURE, "seed": SEED, "num_predict": MAX_NEW_TOKENS,
                },
            },
        )
        response.raise_for_status()
        return response.json()["message"]["content"]


class TransformersGenerator:
    """Optional backend. Needs `torch` and `transformers`, which are not in requirements.txt."""

    def __init__(self, model: str):
        self.model_name, self._loaded = model, None

    def available(self) -> bool:
        try:
            import torch  # noqa: F401
            import transformers  # noqa: F401
        except ImportError:
            return False
        return True

    def generate(self, system: str, user: str) -> str:
        import torch
        from transformers import AutoModelForCausalLM, AutoProcessor

        if self._loaded is None:
            processor = AutoProcessor.from_pretrained(self.model_name)
            model = AutoModelForCausalLM.from_pretrained(
                self.model_name, device_map="auto", torch_dtype="auto"
            )
            self._loaded = (processor, model)
        processor, model = self._loaded
        torch.manual_seed(SEED)
        inputs = processor.apply_chat_template(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            add_generation_prompt=True, tokenize=True, return_dict=True, return_tensors="pt",
            enable_thinking=False,
        ).to(model.device)
        output = model.generate(
            **inputs, max_new_tokens=MAX_NEW_TOKENS, do_sample=True, temperature=TEMPERATURE
        )
        return processor.decode(output[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)


def generator_from_env() -> Generator | None:
    default_backend = "none" if os.getenv("VERCEL") == "1" else "ollama"
    backend = os.getenv("GEMMA_BACKEND", default_backend).lower()
    if backend == "ollama":
        return OllamaGenerator(
            os.getenv("GEMMA_MODEL", "gemma4:e4b"),
            os.getenv("OLLAMA_URL", "http://127.0.0.1:11434"),
            float(os.getenv("GEMMA_TIMEOUT_SECONDS", "180")),
        )
    if backend == "transformers":
        return TransformersGenerator(
            os.getenv("GEMMA_TRANSFORMERS_MODEL", "google/gemma-4-E4B-it"))
    return None


def _prompt_data(data: dict) -> str:
    # Internal fields the writer has no use for are left out of the prompt.
    slim = json.loads(json.dumps(data))
    for disease in slim["diseases"]:
        disease.pop("scoring_path", None)
    return json.dumps(slim, indent=1, ensure_ascii=False)


def write_report(data: dict, generator: Generator | None) -> dict:
    """Returns {text, generator, attempts}. Never raises."""
    if generator is not None:
        system = SYSTEM_PROMPT
        for attempt in (1, 2):
            try:
                text = generator.generate(system, _prompt_data(data)).strip()
            except Exception as error:
                log.warning("report generator failed: %s", type(error).__name__)
                break
            if text.startswith("```"):
                text = text.strip("`").removeprefix("markdown").strip()
            problems = check_report(text, data)
            if not problems:
                return {"text": text + "\n", "generator": "gemma", "attempts": attempt}
            # Problem categories only; report text is health data and is never logged.
            log.info("report check failed on attempt %d with %d problems", attempt, len(problems))
            system = SYSTEM_PROMPT + STRICTER.format(problems="; ".join(problems[:6]))
    return {"text": template.render(data), "generator": "template", "attempts": 0}
