"""Model calls: primary provider, then fallback, both through the OpenAI client."""
import json
import logging
from pathlib import Path

from openai import OpenAI, OpenAIError
from pydantic import BaseModel, ValidationError

from gsa.config import settings
from gsa.schemas import Claim
from gsa.tracing import error as trace_error

PROMPTS = Path(__file__).parents[2] / "prompts"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
log = logging.getLogger("gsa.llm")


class LLMUnavailable(Exception):
  pass


class Draft(BaseModel):
  """The only shape the model may reply in."""

  answerable: bool
  claims: list[Claim]


class Result(BaseModel):
  claims: list[Claim]
  model: str
  input_tokens: int
  output_tokens: int


def providers():
  """(model, key, base_url) for each provider that has a key, in order of preference."""
  for model, key, url in (
    (settings.primary_model, settings.openai_api_key, None),
    (settings.fallback_model, settings.gemini_api_key, GEMINI_URL),
  ):
    if key:
      yield model, key.get_secret_value(), url


def answer_from_policy(question: str, chunks: list[dict], account: dict | None) -> Result:
  """Empty claims means 'not covered', and the agent refuses."""
  policy = "\n\n".join(f'<policy id="{c["doc_id"]}">\n{c["text"]}\n</policy>' for c in chunks)
  messages = [
    {"role": "system", "content": (PROMPTS / f"{settings.prompt_version}.txt").read_text()},
    {"role": "user", "content": f"{policy}\n\nAccount: {json.dumps(account)}\n\nQuestion: {question}"},
  ]
  for model, key, url in providers():
    try:
      # no SDK retries: moving to the fallback is faster than waiting on a failing provider
      client = OpenAI(api_key=key, base_url=url, timeout=settings.llm_timeout, max_retries=0)
      reply = client.chat.completions.parse(model=model, messages=messages, response_format=Draft)
      draft = reply.choices[0].message.parsed
      if draft is None:  # the model declined to answer
        draft = Draft(answerable=False, claims=[])
      return Result(
        claims=draft.claims if draft.answerable else [],
        model=model,
        input_tokens=reply.usage.prompt_tokens,
        output_tokens=reply.usage.completion_tokens,
      )
    except (OpenAIError, ValidationError) as e:
      trace_error(f"{model}: {type(e).__name__}")
      log.warning("model %s failed: %s", model, type(e).__name__)
  raise LLMUnavailable
