import json
from unittest.mock import AsyncMock

from google.genai import types
from google.genai.models import AsyncModels


def step(**part):
    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(role="model", parts=[types.Part(**part)]),
                finish_reason="STOP",
            )
        ],
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=10, candidates_token_count=5, thoughts_token_count=2
        ),
    )


def tool(name, **args):
    return step(function_call=types.FunctionCall(name=name, args=args))


def reply(kind, content="", citations=(), recommended_paths=()):
    return step(
        text=json.dumps(
            {
                "kind": kind,
                "content": content,
                "citations": citations,
                "recommended_paths": recommended_paths,
            }
        )
    )


def simulate(monkeypatch, *steps):
    generate = AsyncMock(side_effect=steps)
    monkeypatch.setattr(AsyncModels, "generate_content", generate)
    return generate
