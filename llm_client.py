import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from groq import Groq

class LLMClient:
    # Default model; can be overridden via the GROQ_MODEL env var.
    DEFAULT_MODEL = "llama-3.3-70b-versatile"

    def __init__(self) -> None:
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError("GROQ_API_KEY environment variable not set")
        self.client = Groq(api_key=api_key)
        # Use env‑override if present, otherwise fall back to the default.
        self.model_name = os.getenv("GROQ_MODEL", self.DEFAULT_MODEL)

    def complete(self, system: str, user: str, max_tokens: int = 2048) -> str:
        """Send a system + user prompt to Groq and return the text reply."""
        response = self.client.chat.completions.create(
            model=self.model_name,
            messages=[
                {"role": "system", "content": system},
                {"role": "user",   "content": user},
            ],
            temperature=0.7,
            max_tokens=max_tokens,
        )
        # Groq returns a list of choices; we take the first message.
        return response.choices[0].message.content.strip()

def complete(system: str, user: str, max_tokens: int = 2048) -> str:
    """Convenient wrapper used by the orchestrator."""
    return LLMClient().complete(system, user, max_tokens)
