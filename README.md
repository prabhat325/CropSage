# CropSage

AI-powered crop disease investigator and smart farming assistant.

> Status: in development. The commands below assume the planned file structure.

## About
CropSage helps farmers make better decisions from sowing to selling. A farmer can upload a photo of an affected leaf or ask a question in English or Hindi. The assistant works out what is needed, calls the right tools, checks the results and replies in simple language with sources.

## The problem
- **Crop diseases:** visual identification is difficult, and late treatment causes losses.
- **Treatment confusion:** farmers may not know what to apply, how, or what precautions to take.
- **Weather uncertainty:** rain, humidity and wind affect irrigation and spraying.
- **Mandi prices:** a nearby market may offer a better return, but comparing is hard.
- **Scattered information:** each of these usually lives in a different place.

## What makes it different
- One assistant instead of separate disease, weather and price apps.
- Advice is based on retrieved sources and live data, not only on the language model.
- A verifier step flags low confidence and outdated data.

## Example questions
- "My tomato leaves have brown spots. What could this be and how do I treat it?"
- "Will tomorrow be suitable for spraying?"
- "Compare wheat prices in nearby mandis."
- "Which mandi gives a better return after transport costs?"

## Features (planned)
- Crop disease detection from leaf photos, with confidence score
- Source-linked treatment and prevention advice
- Weather-based spraying and irrigation advice
- Mandi price comparison and net return estimate
- English and Hindi support
- Google Sign-In and a farmer dashboard with private history

## How it works
```mermaid
flowchart TD
  U[Farmer] --> P[Planner]
  P --> T[MCP servers: disease, knowledge, weather, mandi]
  T --> A[Advisory] --> V[Verifier] --> R[Response] --> U
```

### Request flow
1. The farmer sends a question, with or without a photo.
2. The **Planner** identifies the intent, crop and location, and picks the tools.
3. The **MCP servers** detect the disease, retrieve advisories, fetch the forecast or get prices.
4. The **Advisory** agent drafts an answer from those results only.
5. The **Verifier** checks confidence, sources and dates.
6. The **Response** agent replies in the farmer's language.

### MCP servers
| Server | What it does | Source |
|--------|--------------|--------|
| Disease | Predicts disease with confidence | Trained CNN |
| Knowledge | Retrieves treatment and prevention guidance | Official advisories |
| Weather | Returns forecast for spraying and irrigation | Weather API |
| Mandi | Compares prices and estimates net return | AGMARKNET / data.gov.in |

## Database
SQLite stores `users`, `detections` and `recommendations`. No passwords are stored.

## Disease model
Transfer learning on PlantVillage, starting with tomato and potato. PlantVillage photos are mostly taken in controlled conditions, so the model is also tested on real field images and both results are reported.

## Project structure
```text
cropsage/
├── docs/
│   ├── product_requirements_document_prd.md
│   ├── system_agent_design_document.md
│   ├── technical_architecture_file_structure.md
│   └── implementation_task_breakdown.md
├── frontend/         # chat UI and dashboard
├── backend/          # FastAPI routes, auth and database
├── agents/           # LangGraph workflow
├── mcp_servers/      # disease, knowledge, weather, mandi
├── ml/               # training and evaluation
├── knowledge_base/   # advisories and vector store
├── data/             # datasets and cache
└── tests/
```

## Tech stack
LangGraph, LangChain, MCP, Google Sign-In, PyTorch, ChromaDB, FastAPI, SQLite, HTML/CSS/JavaScript

## Setup
```bash
git clone <repository-url>
cd cropsage
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # Windows: copy .env.example .env
```
Add your LLM and data.gov.in API keys, `GOOGLE_CLIENT_ID` and `SESSION_SECRET` to `.env`. In Google Cloud Console, create a Web application OAuth client and add `http://localhost:8000` as an authorised JavaScript origin.

## Run
```bash
python knowledge_base/ingest.py
uvicorn backend.main:app --reload
```
Open `http://localhost:8000` (FastAPI serves the frontend).

## Limitations
- Disease detection covers only the trained crops and diseases.
- Blurry or unusual photos can give wrong results.
- Mandi data may be delayed or missing for some markets.
- Forecasts can change, so check again before spraying.

## Roadmap
- More crops, including wheat disease detection
- More regional languages
- Voice input

## Documentation
- [Product requirements](docs/product_requirements_document_prd.md)
- [System and agent design](docs/system_agent_design_document.md)
- [Architecture and file structure](docs/technical_architecture_file_structure.md)
- [Task breakdown](docs/implementation_task_breakdown.md)

## Team 04
Vaibhav Singh, Trisha Pandey, Prabhat Dubey, Twinkle Wadhera

## Disclaimer
CropSage gives guidance, not a confirmed diagnosis. Consult an agriculture expert before applying any treatment.
