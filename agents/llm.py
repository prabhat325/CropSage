import os
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_mistralai import ChatMistralAI

load_dotenv()


def get_llm(provider: str = "gemini", temperature: float | None = None):
    """Return a configured LangChain chat model for gemini, groq, or mistral."""
    provider = provider.lower()

    if provider == "gemini":
        kwargs = {
            "model": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            "api_key": os.getenv("GOOGLE_API_KEY"),
        }
        if temperature is not None:
            kwargs["temperature"] = temperature
        return ChatGoogleGenerativeAI(**kwargs)

    if provider == "groq":
        return ChatGroq(
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
            api_key=os.getenv("GROQ_API_KEY"),
            temperature=0.2 if temperature is None else temperature,
        )

    if provider == "mistral":
        return ChatMistralAI(
            model=os.getenv("MISTRAL_MODEL", "mistral-small-latest"),
            api_key=os.getenv("MISTRAL_API_KEY"),
            temperature=0.2 if temperature is None else temperature,
        )

    raise ValueError(f"Unsupported LLM provider: {provider}")


def get_llm_with_fallback(
    primary: str = "gemini",
    fallback: str = "groq",
    temperature: float | None = None,
):
    """Return primary LLM with an automatic fallback provider."""
    primary_llm = get_llm(primary, temperature=temperature)
    fallback_llm = get_llm(fallback, temperature=temperature)
    return primary_llm.with_fallbacks([fallback_llm])

def extract_text(content) -> str:
    """Normalize LangChain AIMessage.content (str or list of blocks) into plain text."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in content
        ]
        return "\n".join(p for p in parts if p).strip()
    return str(content).strip()