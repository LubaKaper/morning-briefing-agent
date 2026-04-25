import os
import sys

from dotenv import load_dotenv
from strands import Agent
from strands.models import LiteLLMModel


def main() -> int:
    load_dotenv()

    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        print("OPENROUTER_API_KEY is not set.", file=sys.stderr)
        return 1

    model = LiteLLMModel(
        client_args={
            "api_base": "https://openrouter.ai/api/v1",
            "api_key": api_key,
        },
        model_id="openrouter/openrouter/free",
        params={"max_tokens": 256},
    )

    agent = Agent(
        model=model,
        tools=[],
        callback_handler=None,
    )

    response = agent("Say hello and tell me what model you are in one sentence.")
    print(str(response).strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
