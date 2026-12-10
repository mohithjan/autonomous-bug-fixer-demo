import os
from time import perf_counter

from langchain_openai import ChatOpenAI


def get_llm() -> ChatOpenAI:
    if not os.environ.get("GITHUB_TOKEN"):
        raise ValueError("Live mode requires GITHUB_TOKEN (Models: read).")
    return ChatOpenAI(
        base_url=os.getenv("GITHUB_MODELS_BASE_URL", "https://models.github.ai/inference"),
        api_key=os.environ.get("GITHUB_TOKEN"),
        model=os.getenv("MODEL_NAME", "openai/gpt-4o-mini"), temperature=0,
    )


def invoke_with_metrics(llm, messages) -> tuple[str, int, int, int]:
    start = perf_counter()
    response = llm.invoke(messages)
    usage = response.usage_metadata or response.response_metadata.get("token_usage", {})
    if not isinstance(response.content, str):
        raise ValueError("Expected a text response from GitHub Models.")
    return (response.content, usage.get("input_tokens", usage.get("prompt_tokens", 0)),
            usage.get("output_tokens", usage.get("completion_tokens", 0)),
            round((perf_counter() - start) * 1000))
