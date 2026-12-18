# CropSage: Implementation Task Breakdown

## Roles
- **M1:** ML model and disease server
- **M2:** Knowledge base and retrieval server
- **M3:** Agents, weather and mandi servers
- **M4:** Frontend, backend and database

## Week 1: Foundations
- [ ] All: repository setup, agree tool input and output formats
- [ ] M1: collect PlantVillage and field images, train a baseline
- [ ] M2: collect official advisories, build `ingest.py`
- [ ] M3: LangGraph skeleton with dummy tools, get data.gov.in key
- [ ] M4: chat page, upload, `/chat` and `/upload`
- [ ] M4: create Google OAuth client ID, build login page

**Done when:** a question travels from UI to graph and back.

## Week 2: Core flow
- [ ] M1: fine-tune, evaluate, build disease server
- [ ] M2: retrieval server with sources
- [ ] M3: planner, advisory, weather server, MCP client
- [ ] M4: database tables, token verification, sessions, history

**Done when:** photo to diagnosis to sourced advice works.

## Week 3: Full features
- [ ] M1: field-image testing, confidence threshold
- [ ] M2: Hindi retrieval testing
- [ ] M3: mandi server, verifier, response agent
- [ ] M4: dashboard

**Done when:** all Must and Should items in the PRD work.

## Week 4: Testing and demo
- [ ] All: run 20 end-to-end questions and fix failures
- [ ] M4: check that one user cannot see another user's history
- [ ] M1: accuracy report
- [ ] M2: check every treatment source
- [ ] M3: transport cost (if time), failure handling
- [ ] M4: UI polish, README, demo video
- [ ] All: slides and rehearsal

**Done when:** the demo runs reliably, including with cached data.
