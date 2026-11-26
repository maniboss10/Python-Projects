import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langsmith import tracing_context


PROMPT = (
    "Suggest exactly five distinct healthy breakfast ideas. Each idea should include "
    "a source of protein and a fiber-rich ingredient, such as fruit, vegetables, or "
    "whole grains. Favor ingredients with little or no added sugar. "
    "Number the ideas 1 through 5, with one idea per line. "
    "Use plain text with no preamble, headings, or closing remarks."
)


def main():
    load_dotenv(Path(__file__).with_name(".env"))
    if not os.getenv("OPENAI_API_KEY", "").strip():
        raise SystemExit("Set the OPENAI_API_KEY environment variable before running this script.")

    with tracing_context(enabled=False):
        model = ChatOpenAI(model="gpt-4o-mini", temperature=0)
        reply = model.invoke(PROMPT)
    print(reply.content)


if __name__ == "__main__":
    main()
