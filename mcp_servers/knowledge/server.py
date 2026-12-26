from fastmcp import FastMCP
from agents.llm import extract_text, get_llm_with_fallback

mcp = FastMCP("cropsage-knowledge")

KNOWLEDGE_PROMPT = """You are an agricultural extension specialist for Indian farmers.
Provide accurate, practical guidance for the following query:
- Crop: {crop}
- Disease / Issue: {disease}
- Farmer's Question: {question}

Include:
1. Likely Symptoms / Cause
2. Organic & Cultural Prevention Steps
3. Recommended Treatment (only standard, widely approved agricultural practices; advise consulting a local Krishi Vigyan Kendra (KVK) or agri-expert before applying chemical pesticides)
4. Safety Precautions (protective gear, wind/rain warning, waiting period)

Keep it clear, concise, and factual.
Formatting rules: Output plain text ONLY. Do NOT use #, ##, ###, **, *, --, or ---. Put section headings on their own line ending with a colon (e.g. "Symptoms & Cause:") and list items with "• " bullet points, leaving a blank line between sections."""


def _generate_advisory(crop: str = "", disease: str = "", question: str = "") -> dict:
    try:
        llm = get_llm_with_fallback(primary="gemini", fallback="groq")
        prompt = KNOWLEDGE_PROMPT.format(
            crop=crop or "Not specified",
            disease=disease or "Not specified",
            question=question or "Provide treatment and prevention guidance.",
        )
        response = llm.invoke(prompt)
        return {
            "ok": True,
            "data": {
                "passages": [
                    {
                        "text": extract_text(response.content),
                        "source": "LLM Agricultural Knowledge (Verify with local KVK/agri-expert)",
                        "crop": crop or "general",
                        "disease": disease or "general",
                    }
                ]
            },
            "error": None,
        }
    except Exception as exc:
        return {"ok": False, "data": None, "error": str(exc)}


@mcp.tool()
def search_advisory(crop: str = "", disease: str = "", question: str = "") -> dict:
    """Provide treatment, prevention, and safety guidance for any crop or disease."""
    return _generate_advisory(crop=crop, disease=disease, question=question)


if __name__ == "__main__":
    mcp.run(transport="stdio")