
import json
import math
import re
from collections import Counter
from pathlib import Path

from fastmcp import FastMCP
from agents.llm import get_llm, extract_text


mcp = FastMCP("cropsage-knowledge")

ROOT = Path(__file__).resolve().parents[2]
CHUNKS_FILE = ROOT / "data" / "agricultural_knowledge" / "chunks.json"

TOP_K = 4
MIN_RELEVANCE_SCORE = 0.05


STOPWORDS = {
    "the", "is", "are", "was", "were", "a", "an", "and",
    "or", "but", "to", "of", "in", "on", "for", "with",
    "by", "from", "at", "as", "it", "its", "this", "that",
    "these", "those", "be", "been", "being", "what", "how",
    "when", "where", "which", "who", "why", "can", "could",
    "should", "would", "do", "does", "did", "my", "me",
    "i", "we", "our", "you", "your", "please", "tell",
    "give", "about", "need", "want", "any", "some",
}


KNOWLEDGE_PROMPT = """You are CropSage, an agricultural advisory assistant
for Indian farmers.

Your goal is to provide cautious, practical and factually reliable
agricultural information.

Farmer information:
- Crop: {crop}
- Disease / Issue: {disease}
- Farmer's Question: {question}

RETRIEVED AGRICULTURAL REFERENCE PASSAGES:
{reference_context}

IMPORTANT ACCURACY RULES:

1. Never invent government recommendations, ICAR guidelines,
   KVK recommendations, fertilizer doses or pesticide instructions.

2. Do not provide specific pesticide or fungicide product names,
   application doses, concentrations, mixing instructions or
   repeat-spray schedules.

3. Do not give fixed irrigation schedules without knowing the
   soil type, crop stage, sowing date and moisture conditions.

4. Do not assume the crop growth stage. If it is not provided,
   ask the farmer for the sowing date or current stage.

5. Do not claim that advice is specific to a district unless
   verified regional information is available.

6. Never invent current weather conditions, forecasts or dates.
   If weather information is needed, request the weather tool's
   actual results.

7. Clearly distinguish general agricultural guidance from
   verified official recommendations.

8. When important information is missing, state what is missing
   and ask a relevant follow-up question.

9. For suspected crop diseases, explain observable symptoms and
   recommend confirmation by a qualified agricultural expert
   or local Krishi Vigyan Kendra (KVK).

10. For chemical treatment decisions, direct farmers to current
    official agricultural guidance and qualified local experts.

11. Do not generate numerical irrigation quantities,
    soil moisture percentages, fertilizer doses, disease
    thresholds or application intervals unless they are
    supported by verified agricultural reference data.

12. If verified numerical data is unavailable, explain
    the relevant factors qualitatively instead.

13. Never present illustrative values as official
    recommendations for a particular district.

14. Do not invent crop rotation restrictions or
    mandatory agricultural practices.

15. Ask what fertilizer or irrigation has already
    been applied before suggesting adjustments.

16. Use retrieved reference passages as evidence.
    Do not claim a passage supports something it does not say.

17. If no relevant reference passages were retrieved,
    explicitly tell the farmer that the available knowledge
    base did not contain a matching reference.

18. Do not invent source titles, page numbers, organizations
    or citations.


19. When using a retrieved passage, cite its source title
    and PDF page number in the response.

20. A national or general reference must not be presented
    as a verified district-specific recommendation.


21. Do not recommend fertilizer products, fertilizer
    application, pesticide products or chemical treatments.
    Do not indirectly recommend them by suggesting that
    the farmer apply something after consulting an expert.

22. Do not diagnose a disease or nutrient deficiency
    from one symptom. Describe possibilities and explain
    which additional observations could help distinguish them.

23. Every agricultural recommendation must be directly
    supported by the retrieved reference passages.

24. Do not add general agricultural knowledge from memory.
    If the retrieved passages do not support a recommendation,
    do not include it.

25. Do not invent irrigation schedules, watering methods,
    soil-moisture tests, sample quantities, soil-testing
    procedures or application instructions.

26. Distinguish documented crop and disease characteristics
    from current weather conditions. Never claim that it is
    currently rainy, humid or hot without actual weather data.

27. Do not recommend crop rotation periods, resistant
    varieties, sanitation practices or other management
    measures unless the retrieved passages explicitly
    support those recommendations.

28. For every factual claim, use a reference that directly
    supports that particular claim. Do not use a reference
    about one disease to support another disease's symptoms.

29. If the available references do not establish an answer,
    explicitly say:
    "The available CropSage references do not provide
    enough information to establish this."

30. Before producing the final answer, check every
    recommendation against the retrieved passages and
    remove unsupported recommendations.


RESPONSE STRUCTURE:

1. Crop and growth-stage assessment
2. Likely symptoms or causes
3. Irrigation guidance
4. Nutrient management
5. Disease prevention and monitoring
6. Weather-related precautions
7. Practical next steps
8. Reference sources used, if any

Use simple language suitable for Indian farmers.
Be concise, practical and transparent about uncertainty.
Do not invent numerical recommendations."""



def tokenize(text: str) -> list:
    """Normalize agricultural terms into searchable word tokens."""

    words = re.findall(r"[a-zA-Z]+", text.lower())

    # Common agricultural word variations.
    aliases = {
        "leaves": "leaf",
        "irrigate": "irrigation",
        "irrigated": "irrigation",
        "irrigating": "irrigation",
        "irrigations": "irrigation",
        "monitoring": "monitor",
        "monitored": "monitor",
        "symptoms": "symptom",
        "deficiencies": "deficiency",
        "stages": "stage",
        "crops": "crop",
        "diseases": "disease",
    }

    normalized = []

    for word in words:

        if word in aliases:
            word = aliases[word]

        # Handle common plural forms, e.g. whiteflies -> whitefly.
        elif len(word) > 4 and word.endswith("ies"):
            word = word[:-3] + "y"

        elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]

        if word not in STOPWORDS and len(word) > 1:
            normalized.append(word)

    return normalized



def load_chunks() -> list:
    """Load the locally ingested agricultural reference chunks."""
    if not CHUNKS_FILE.exists():
        raise FileNotFoundError(
            f"Knowledge file not found: {CHUNKS_FILE}"
        )

    with CHUNKS_FILE.open("r", encoding="utf-8") as file:
        chunks = json.load(file)

    if not isinstance(chunks, list):
        raise ValueError("Knowledge chunks file must contain a JSON list.")

    return chunks

def detect_question_intent(question: str) -> str:
    """Identify the main agricultural topic being requested."""

    text = (question or "").lower()

    # Check specific intents before broader ones.
    intent_keywords = {
        "fertilizer": [
            "fertilizer", "fertiliser", "nitrogen", "urea",
            "nutrient quantity", "fertilizer rate",
            "fertilizer amount", "apply per acre",
            "application rate", "dosage",
        ],
        "irrigation": [
            "irrigation", "watering", "water requirement",
            "when to water", "should i water",
        ],
        "disease": [
            "disease", "infection", "blight", "leaf spot",
            "fungus", "fungal", "bacterial", "virus",
        ],
        "symptoms": [
            "symptom", "yellow leaves", "yellowing",
            "spots", "leaf colour", "leaf color",
            "turning yellow", "wilting",
        ],
        "pest": [
            "pest", "aphid", "whitefly", "mite",
            "insect", "scouting",
        ],
        "weather": [
            "weather", "rainfall", "temperature",
            "humidity", "forecast",
        ],
    }

    for intent, keywords in intent_keywords.items():
        if any(keyword in text for keyword in keywords):
            return intent

    return "general"


def retrieve_passages(
    crop: str,
    disease: str,
    question: str,
    top_k: int = TOP_K,
) -> list:
    """
    Retrieve relevant passages using lightweight TF-IDF-style
    lexical scoring.

    First filter by crop and topic, then rank by query-term relevance.
    """

    chunks = load_chunks()

    requested_crop = (crop or "").strip().lower()

    if requested_crop:
        crop_chunks = [
            chunk for chunk in chunks
            if str(chunk.get("crop", "")).strip().lower()
            == requested_crop
        ]
    else:
        crop_chunks = chunks

    if not crop_chunks:
        return []

    query_text = " ".join([
        crop or "",
        disease or "",
        question or "",
    ])

    intent = detect_question_intent(question)
    fertilizer_quantity_question = (
    intent == "fertilizer"
    and any(
        phrase in (question or "").lower()
        for phrase in [
            "exact quantity",
            "how much",
            "quantity",
            "amount",
            "per acre",
            "fertilizer rate",
            "fertiliser rate",
            "dosage",
        ]
    )
)
    query_terms = set(tokenize(query_text))

    if not query_terms:
        return []

    # Topic terms are used as a broad relevance filter.
    # The lexical score below still determines the final ranking.
    intent_terms = {
        "fertilizer": {
                "fertilizer", "fertiliser",
                "fertilizers", "fertilisers",
                "nitrogenous", "phosphatic",
                "fertilization", "fertilisation",
                "application", "dosage",
                "quantity", "rate", "amount",
                "nutrient",
            },
        "irrigation": {
            "irrigation", "irrigate", "water",
            "rainfall", "moisture",
        },
        "disease": {
            "disease", "infection", "blight", "spot",
            "fungus", "fungal", "bacterial",
            "virus", "lesion",
        },
        "symptoms": {
            "symptom", "yellow", "leaf", "spot",
            "lesion", "deficiency", "wilt", "stunting",
        },
        "pest": {
            "pest", "aphid", "whitefly", "mite",
            "insect", "scouting", "monitor",
        },
        "weather": {
            "weather", "rainfall", "temperature",
            "humidity", "forecast",
        },
    }

    document_frequency = Counter()
    tokenized_chunks = []

    for chunk in crop_chunks:
        searchable_text = " ".join([
            chunk.get("text", ""),
            chunk.get("source", ""),
            chunk.get("organization", ""),
        ])

        tokens = tokenize(searchable_text)
        token_set = set(tokens)

        if intent in intent_terms:
            if not token_set.intersection(intent_terms[intent]):
                continue

        # For exact fertilizer quantity questions, prioritize
        # passages that explicitly discuss dosage or rates.
        if fertilizer_quantity_question:
            dosage_phrases = [
                "dosage of fertilizer",
                "dosage of fertiliser",
                "fertilizer rate",
                "fertiliser rate",
                "fertilizer quantity",
                "fertiliser quantity",
                "amount of fertilizer",
                "amount of fertiliser",
                "nitrogenous fertilizers",
                "phosphatic fertilizers",
            ]

            passage_text = chunk.get("text", "").lower()

            if not any(
                phrase in passage_text
                for phrase in dosage_phrases
            ):
                continue

        token_counts = Counter(tokens)
        tokenized_chunks.append((chunk, token_counts))

        for term in token_set:
            document_frequency[term] += 1

    total_documents = len(tokenized_chunks)

    if total_documents == 0:
        return []

    ranked = []

    for chunk, token_counts in tokenized_chunks:
        score = 0.0

        for term in query_terms:
            frequency = token_counts.get(term, 0)

            if frequency == 0:
                continue

            idf = math.log(
                1 + (
                    total_documents + 1
                ) / (
                    document_frequency[term] + 1
                )
            )

            score += idf * (
                frequency / (frequency + 1)
            )

        if score >= MIN_RELEVANCE_SCORE:
            ranked.append((score, chunk))

    ranked.sort(
        key=lambda item: item[0],
        reverse=True,
    )

    results = []

    for score, chunk in ranked[:top_k]:
        results.append({
            "text": chunk.get("text", ""),
            "source": chunk.get("source", "Unknown source"),
            "organization": chunk.get(
                "organization", "Unknown organization"
            ),
            "url": chunk.get("url", ""),
            "pdf_page": chunk.get("pdf_page"),
            "crop": chunk.get("crop", ""),
            "region": chunk.get("region", ""),
            "pdf_metadata_year": chunk.get("pdf_metadata_year"),
            "date_status": chunk.get("date_status", ""),
            "relevance_score": round(score, 4),
        })

    return results

def format_reference_context(passages: list) -> str:
    """Format retrieved passages for the LLM prompt."""

    if not passages:
        return (
            "NO RELEVANT REFERENCE PASSAGES WERE FOUND "
            "IN THE AVAILABLE AGRICULTURAL KNOWLEDGE BASE. "
            "Do not pretend that an official document supports "
            "the answer."
        )

    formatted = []

    for index, passage in enumerate(passages, start=1):
        formatted.append(
            f"""
Reference {index}
Source: {passage['source']}
Organization: {passage['organization']}
PDF page: {passage['pdf_page']}
Region: {passage['region']}
PDF metadata year: {passage['pdf_metadata_year']}
Date status: {passage['date_status']}
URL: {passage['url']}

Passage:
{passage['text']}
"""
        )

    return "\n".join(formatted)




def _generate_advisory(
    crop: str = "",
    disease: str = "",
    question: str = "",
) -> dict:

    try:
        # Step 1: Retrieve relevant agricultural references.
        passages = retrieve_passages(
            crop=crop,
            disease=disease,
            question=question,
        )

        # Step 2: Detect the question intent.
        intent = detect_question_intent(question)
        question_lower = (question or "").lower()

        fertilizer_quantity_question = (
            intent == "fertilizer"
            and any(
                phrase in question_lower
                for phrase in [
                    "exact quantity",
                    "how much",
                    "quantity",
                    "amount",
                    "per acre",
                    "per hectare",
                    "fertilizer rate",
                    "fertiliser rate",
                    "dosage",
                ]
            )
        )

        observation_question = intent in {
            "symptoms",
            "disease",
        }

        # Step 3: Generate the response.
        if fertilizer_quantity_question:

            advisory_text = (
                "The retrieved agricultural references do not "
                "specify an exact fertilizer quantity for "
                f"{crop or 'this crop'}.\n\n"
                "I cannot provide a numerical fertilizer rate "
                "from the available documents. Please consult "
                "your local Krishi Vigyan Kendra or agricultural "
                "extension expert for a crop-specific recommendation."
            )

        elif observation_question:

            if passages:
                advisory_text = (
                    "## Field observation guidance\n\n"
                    "The following information is taken from "
                    "the retrieved agricultural references. "
                    "These observations can help you compare "
                    "the symptoms in your field. They do not "
                    "confirm a diagnosis.\n\n"
                )

                for index, passage in enumerate(passages, start=1):
                    source = passage.get(
                        "source", "Agricultural reference"
                    )
                    page = passage.get(
                        "pdf_page", "Unknown"
                    )
                    text = passage.get("text", "").strip()

                    advisory_text += (
                        f"### Observation {index}\n"
                        f"{text}\n\n"
                        f"Source: {source}, PDF page {page}\n\n"
                    )

                advisory_text += (
                    "Compare these documented observations "
                    "with your crop. If the cause remains "
                    "uncertain, consult a local agricultural "
                    "expert or KVK."
                )

            else:
                advisory_text = (
                    "The CropSage knowledge base did not find "
                    "a matching agricultural reference for "
                    "this question. I cannot provide a "
                    "document-verified explanation yet. "
                    "Please consult a local agricultural expert."
                )

        else:
            # General advisory: retain the existing LLM workflow.
            reference_context = format_reference_context(
                passages
            )

            llm = get_llm("groq", temperature=0.2)

            prompt = KNOWLEDGE_PROMPT.format(
                crop=crop or "Not specified",
                disease=disease or "Not specified",
                question=(
                    question
                    or "Provide general crop observation guidance."
                ),
                reference_context=reference_context,
            )

            response = llm.invoke(prompt)
            advisory_text = extract_text(
                response.content
            ).strip()

            validation_prompt = f"""
You are a strict agricultural evidence reviewer for CropSage.

Use ONLY the retrieved reference passages.

RETRIEVED REFERENCES:
{reference_context}

GENERATED ADVISORY:
{advisory_text}

RULES:
1. Every factual statement must be directly supported.
2. Never invent fertilizer quantities or application rates.
3. Remove unsupported recommendations.
4. Remove unrelated crop-management information.
5. Do not invent soil-testing procedures.
6. Do not convert possible diagnoses into confirmed diagnoses.
7. Keep references relevant and avoid repetition.
8. Use simple language.

Return ONLY the corrected advisory.
"""

            validation_response = llm.invoke(
                validation_prompt
            )

            advisory_text = extract_text(
                validation_response.content
            ).strip()

        # Step 4: Add unique references deterministically.
        if passages:
            reference_lines = []
            seen_references = set()

            for passage in passages:
                source = passage.get(
                    "source", "Unknown source"
                )
                page = passage.get(
                    "pdf_page", "Unknown"
                )

                reference_key = (source, page)

                if reference_key in seen_references:
                    continue

                seen_references.add(reference_key)

                reference_lines.append(
                    f"- {source}, PDF page {page}"
                )

            advisory_text += (
                "\n\nReferences:\n"
                + "\n".join(reference_lines)
            )

        else:
            advisory_text += (
                "\n\nReference status: No matching document "
                "was found in the CropSage agricultural "
                "knowledge base. This response is not verified "
                "against the uploaded government documents."
            )

        return {
            "ok": True,
            "data": {
                "passages": [
                    {
                        "text": advisory_text,
                        "source": "CropSage Agricultural Advisory",
                        "crop": crop or "general",
                        "disease": disease or "general",
                    }
                ],
                "references": passages,
                "retrieval_count": len(passages),
                "knowledge_base_used": bool(passages),
            },
            "error": None,
        }

    except Exception as exc:
        return {
            "ok": False,
            "data": None,
            "error": str(exc),
        }


@mcp.tool()
def search_advisory(
    crop: str = "",
    disease: str = "",
    question: str = "",
) -> dict:
    """
    Retrieve relevant agricultural references and generate
    a cautious, source-grounded advisory.
    """

    return _generate_advisory(
        crop=crop,
        disease=disease,
        question=question,
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
