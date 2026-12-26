"""Run `python3 test_ai.py` to check the Groq connection on its own."""
from pathlib import Path

from dotenv import load_dotenv

from engine.analysis import AIError, ask_ai

load_dotenv(Path(__file__).resolve().parent / ".env")

try:
    result = ask_ai("Does the Earth orbit the Sun?", [])
    print("AI is working.\nVerdict:", result["verdict"], "\nAnswer:", result["answer"])
except AIError as exc:
    print("AI is NOT working:", exc)
