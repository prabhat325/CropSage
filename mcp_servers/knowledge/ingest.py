
import json
import re
from datetime import date
from pathlib import Path

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parents[2]
DOCUMENTS_DIR = ROOT / "data" / "agricultural_knowledge" / "documents"
OUTPUT_FILE = ROOT / "data" / "agricultural_knowledge" / "chunks.json"

CHUNK_SIZE = 1200
CHUNK_OVERLAP = 150


# Exact 1-based PDF line ranges selected after inspecting the source.
WHEAT_SAFE_LINES = {
    3: [(4, 38)],
    4: [(4, 12), (20, 20), (29, 31), (35, 38), (46, 47)],
}


DOCUMENTS = [
    {
        "filename": "wheat_nfsm.pdf",
        "title": "Package of Practices (PoP) of Wheat",
        "organization": (
            "NFSM Cell, Crops Division, DAC&FW, "
            "Government of India"
        ),
        "crop": "wheat",
        "url": "https://nfsm.gov.in/ReadyReckoner/NFSM_Package.pdf",
        "pdf_metadata_year": 2017,
        "date_status": (
            "PDF metadata creation year; "
            "publication date not independently confirmed"
        ),
        "type": "wheat_selected_lines",
    },
    {
        "filename": "tomato_ppqs.pdf",
        "title": "AESA Based IPM Package for Tomato",
        "organization": "NIPHM / Government of India",
        "crop": "tomato",
        "pages": (
            list(range(13, 22))
            + list(range(23, 27))
            + [34, 35]
            + list(range(39, 55))
        ),
        "url": "https://ppqs.gov.in/sites/default/files/tomato.pdf",
        "pdf_metadata_year": 2015,
        "date_status": (
            "PDF metadata creation year; "
            "publication date not independently confirmed"
        ),
        "type": "tomato_filtered_pages",
    },
]


# Conservative page-level exclusion for tomato.
# A page containing chemical-control content is skipped entirely.
CHEMICAL_PATTERNS = [
    r"\bchemical control\b",
    r"\bpesticide\b",
    r"\binsecticide\b",
    r"\bfungicide\b",
    r"\bherbicide\b",
    r"\bcarboxin\b",
    r"\bcarbendazim\b",
    r"\btebuconazole\b",
    r"\bpropiconazole\b",
    r"\bchlorpyriphos\b",
    r"\bthiamethoxam\b",
    r"\bimidacloprid\b",
    r"\bcyantraniliprole\b",
    r"\b2,4-D\b",
]


def clean_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def contains_chemical_content(text: str) -> bool:
    return any(
        re.search(pattern, text, flags=re.IGNORECASE)
        for pattern in CHEMICAL_PATTERNS
    )


def sanitize_tomato_page(text: str, page_number: int) -> str:

    # Page 19: remove the unsafe insect-handling sentence.
    if page_number == 19:
        text = re.sub(
            r"If needed, kill the insects.*?\.",
            "",
            text,
            flags=re.IGNORECASE,
        )

        text = re.sub(
            r"choose 20 plants\s*/?\s*acre",
            "select representative plants",
            text,
            flags=re.IGNORECASE,
        )

    # Page 23: remove the chemical-pesticide sentence.
    if page_number == 23:
        text = re.sub(
            r"Not to apply broad spectrum chemical pesticides.*?\.",
            "",
            text,
            flags=re.IGNORECASE,
        )

    # Pages 34 and 35: retain deficiency symptoms,
    # but remove historical correction instructions.
    if page_number in (34, 35):
        next_nutrient = (
            r"(?=(?:Nitrogen|Phosphorus|Potassium|Sulfur|Magnesium|"
            r"Manganese|Molybdenum|Zinc|Boron|Calcium|Copper|Iron):|$)"
        )

        text = re.sub(
            r"Correction measure:.*?" + next_nutrient,
            "",
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )

    # Page 43: remove external image/reference URLs.
    if page_number == 43:
        text = re.sub(r"https?://\S+", "", text)

    return clean_text(text)


def select_lines(text: str, ranges: list) -> str:
    lines = text.splitlines()
    selected = []

    for start, end in ranges:
        selected.extend(lines[start - 1:end])

    return clean_text("\n".join(selected))


def split_into_chunks(text: str):
    """Split extracted text into smaller, readable passages."""

    import re

    # First split at likely section boundaries.
    sections = re.split(
        r"(?<=[.!?])\s+(?=[A-Z0-9])",
        text
    )

    chunks = []
    current = []

    for section in sections:
        section = section.strip()

        if not section:
            continue

        # Keep individual passages reasonably small.
        if current and len(" ".join(current)) + len(section) > 700:
            chunks.append(" ".join(current))
            current = []

        # Split exceptionally long sections into smaller pieces.
        if len(section) > 700:
            words = section.split()

            for i in range(0, len(words), 100):
                piece = " ".join(words[i:i + 100]).strip()

                if len(piece) >= 100:
                    chunks.append(piece)
        else:
            current.append(section)

    if current:
        chunks.append(" ".join(current))

    return chunks


def make_chunk(chunk_text: str, document: dict, page_number: int):
    return {
        "crop": document["crop"],
        "text": chunk_text,
        "source": document["title"],
        "organization": document["organization"],
        "url": document["url"],
        "pdf_page": page_number,
        "region": "India - national/general guidance",
        "pdf_metadata_year": document["pdf_metadata_year"],
        "date_status": document["date_status"],
        "retrieved_date": date.today().isoformat(),
    }


def extract_document(document: dict):
    path = DOCUMENTS_DIR / document["filename"]

    if not path.exists():
        raise FileNotFoundError(f"Missing PDF: {path}")

    reader = PdfReader(str(path))
    extracted_chunks = []

    if document["type"] == "wheat_selected_lines":
        page_ranges = WHEAT_SAFE_LINES
    else:
        page_ranges = {
            page: None for page in document["pages"]
        }

    for page_number, ranges in page_ranges.items():

        if page_number < 1 or page_number > len(reader.pages):
            print(f"Skipping invalid page {page_number}")
            continue

        page_text = (
            reader.pages[page_number - 1].extract_text() or ""
        )

        if not page_text.strip():
            print(f"Skipping empty page {page_number}")
            continue

        if ranges is not None:
            # Wheat: retain only explicitly reviewed lines.
            page_text = select_lines(page_text, ranges)

        else:
            # Tomato: skip pages containing chemical-control content.
            if contains_chemical_content(page_text):
                print(
                    f"Excluded tomato page {page_number}: "
                    "chemical-control content detected"
                )
                continue

            # Apply page-specific text cleaning.
            page_text = sanitize_tomato_page(
                page_text,
                page_number,
            )

        if not page_text:
            print(f"Skipping page {page_number}: no safe text remaining")
            continue

        for chunk in split_into_chunks(page_text):
            extracted_chunks.append(
                make_chunk(
                    chunk,
                    document,
                    page_number,
                )
            )

    return extracted_chunks


def main():
    all_chunks = []

    for document in DOCUMENTS:
        print(f"\nProcessing: {document['filename']}")

        chunks = extract_document(document)
        all_chunks.extend(chunks)

        print(f"Safe chunks extracted: {len(chunks)}")

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        json.dump(
            all_chunks,
            file,
            ensure_ascii=False,
            indent=2,
        )

    print("\nIngestion complete.")
    print(f"Total chunks: {len(all_chunks)}")
    print(f"Output: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()

