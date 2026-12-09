<div align="center">

# 💎 Tara Jewellery

**An AI jewellery concierge. Describe what you want, or show it a photo.**

Conversational search, photo search and "complete the set" over a 3,500-piece fine-jewellery catalogue. Runs entirely on your own machine: a local LLM, local embedding models and no paid APIs.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165-009688?logo=fastapi&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-8-47A248?logo=mongodb&logoColor=white)
![ChromaDB](https://img.shields.io/badge/ChromaDB-1.5-FF6F61)
![Ollama](https://img.shields.io/badge/Ollama-Qwen3_4B-000000?logo=ollama&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-ready-2496ED?logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/tests-416_passing-brightgreen)
![License](https://img.shields.io/badge/license-Apache_2.0-blue)

## ▶ See it in action

*Describe a piece or upload a photo and get matches in seconds. All of it runs locally.*

https://github.com/user-attachments/assets/a884fb54-c38a-463b-b808-daa6294d5799

<sub>Prefer a quick loop? Here is the same demo as a GIF:</sub>

<img src="docs/tara-jewellery-ai-demo.gif" alt="Tara Jewellery demo: conversational search, photo search and matching sets" width="900">

</div>

---

## Contents

- [What it does](#what-it-does)
- [At a glance](#at-a-glance)
- [Screenshots](#screenshots)
- [Architecture](#architecture)
- [How a chat message is answered](#how-a-chat-message-is-answered)
- [How photo search works](#how-photo-search-works)
- [Data pipeline](#data-pipeline)
- [Evaluation](#evaluation)
- [Quick start](#quick-start)
- [API](#api)
- [Configuration](#configuration)
- [Project layout](#project-layout)
- [Testing](#testing)
- [Limitations and next steps](#limitations-and-next-steps)

---

## What it does

| | Feature | What the shopper does | What happens |
|---|---|---|---|
| 💬 | **Conversational search** | *"Diamond earrings under 50k for my wife's anniversary"* | Budget, category, stones, gold colour, purity, occasion and who it's for are pulled from the sentence, then matched semantically. The reply streams in word by word. |
| 🔁 | **Follow-ups** | *"Show me cheaper ones"*, *"compare the first and the third"*, *"what's the weight of the second?"* | The chat remembers what is on screen, so it can refine, compare or answer questions about a specific piece. |
| 📷 | **Search by photo** | Uploads a phone photo | The background is removed, and the piece is classified and matched visually, then re-ranked by gold colour, stone colour and look. |
| 💍 | **Matching set** | Taps *Matching set* on a piece or uploads a photo | Earrings, bangles or necklaces in the same metal and style, one row per category. |
| 🔍 | **Similar pieces** | Taps *Similar* | Visually closest pieces in the same category. |
| ♡ | **Saved pieces** | Taps the heart | A shortlist kept in the browser, viewable in a side panel. |

It also answers general jewellery questions (karats, hallmarking, care, ring sizes) and store-policy questions, politely declines off-topic requests, and says so when the catalogue doesn't carry something (*"We don't carry anklets"*).

## At a glance

<table>
<tr>
<td valign="top">

**Catalogue**

| Category | Pieces | Price range (₹) |
|---|---:|---|
| Earrings | 1,270 | 17,591 – 10,18,231 |
| Rings | 1,042 | 10,107 – 13,17,822 |
| Pendants | 706 | 5,728 – 3,31,585 |
| Bangles | 228 | 35,879 – 14,74,611 |
| Necklaces | 129 | 16,247 – 10,70,642 |
| Bracelets | 125 | 6,162 – 6,02,694 |
| **Total** | **3,500** | |

</td>
<td valign="top">

**Project**

| | |
|---|---:|
| Backend source | 5.5k lines of Python |
| Tests | 416 (3.1k lines) |
| Labelled chat-routing cases | 140 |
| Photo-search R@10 (phone photos) | **0.93** |
| Text-search nDCG@10 | **0.93** |
| Photo search latency | 3.4 s |
| Chat: cards on screen | 0.1 s |

</td>
</tr>
</table>

## Screenshots

<p align="center"><img src="docs/images/welcome.jpg" alt="Tara Jewellery welcome screen" width="900"></p>

<table>
<tr>
<td width="50%" valign="top"><b>Conversational search</b><br><img src="docs/images/chat-search.jpg" alt="A typed request and the matching earrings"></td>
<td width="50%" valign="top"><b>Questions and answers</b><br><img src="docs/images/chat-qa.jpg" alt="Answers on karats, hallmarking, care and an item not stocked"></td>
</tr>
<tr>
<td width="50%" valign="top"><b>1. Search by photo (a phone photo of a necklace set)</b><br><img src="docs/images/photo-search.jpg" alt="Photo search results"></td>
<td width="50%" valign="top"><b>2. Matching set for the same photo</b><br><img src="docs/images/matching-set.jpg" alt="Earrings matching the uploaded necklace"></td>
</tr>
</table>

<p align="center"><b>Follow-up on the results</b><br><img src="docs/images/follow-up.jpg" alt="Comparing two of the pieces shown" width="900"></p>

<p align="center"><b>Piece details</b><br><img src="docs/images/piece-details.jpg" alt="Piece details side panel" width="900"></p>

<p align="center"><b>Mobile</b><br><img src="docs/images/mobile.jpg" alt="Mobile layout" width="260"></p>

## Architecture

A **modular monolith** with ports and adapters: one FastAPI app, four containers, and dependencies that point inward.

```mermaid
flowchart LR
    subgraph Browser
        UI["Vanilla JS ES modules<br/>(no build step)"]
    end

    subgraph API["FastAPI · tara-jewellery-api"]
        direction TB
        R["api/<br/>routers, schemas, Depends"]
        S["services/<br/>Chat · Search · ImageSearch · Product"]
        D["domain/<br/>routing, intent rules, refine,<br/>rerank, attributes (pure, no I/O)"]
        A["agents/ + llm/<br/>embedding models, Ollama client"]
        R --> S --> D
        S --> A
    end

    UI -- "SSE /api/chat<br/>REST /api/search, /api/products" --> R
    S --> M[("MongoDB 8<br/>source of truth")]
    S --> C[("ChromaDB 1.5<br/>product_texts · product_images")]
    A --> O["Ollama<br/>Qwen3 4B instruct"]
    A --> E["bge-small-en-v1.5 (text)<br/>Marqo-FashionSigLIP (image)<br/>rembg (cut-outs)"]
```

| Layer | Responsibility | Examples |
|---|---|---|
| `api/` | HTTP only: routing, validation, dependency injection, error mapping | `deps.py` gives each endpoint its service through `Depends` |
| `services/` | Use cases that combine the stores and the models | `ChatService`, `SearchService`, `ImageSearchService` |
| `domain/` | Pure logic with no I/O, so it's fast to test | message routing, rule-based intent, refine maths, re-ranking |
| `db/`, `agents/`, `llm/` | Adapters for MongoDB, Chroma, the image store, embedding models and Ollama | `JewelleryProductsCollection`, `ImageEmbeddingAgent` |
| `core/` | Settings, and the container that builds every service once at startup | `container.py`, `config.py` |

MongoDB holds the products; ChromaDB holds two derived indexes, one of text embeddings and one of image embeddings, each with filterable metadata.

## How a chat message is answered

Routing is rule-based and deterministic. The LLM only writes the reply, so a turn costs at most one model call and the cards appear before the model starts.

```mermaid
flowchart TD
    M([Customer message + what is on screen]) --> SM{Small talk,<br/>policy or FAQ?}
    SM -- yes --> CANNED[Canned answer]
    SM -- no --> REF{Points at a shown piece?<br/>'the second one', 'compare 1 and 3'}
    REF -- yes --> PIECE[detail · compare · similar ·<br/>matching set · refine]
    REF -- no --> META{Off-topic, creative,<br/>unavailable item?}
    META -- yes --> DECLINE[Polite decline /<br/>'we don't carry that']
    META -- no --> Q{A general question<br/>with no filters?}
    Q -- yes --> ASK[LLM answers from<br/>jewellery knowledge]
    Q -- no --> INTENT[Extract filters:<br/>category, budget, purity, stones,<br/>gold colour, look, gender, sort]
    INTENT --> MERGE[Merge with the filters<br/>already on screen]
    MERGE --> RET[Chroma vector search<br/>with metadata filters]
    RET --> RELAX{Anything found?}
    RELAX -- no --> DROP[Relax: style → stone → gold colour<br/>budget and category are never dropped]
    DROP --> RET
    RELAX -- yes --> CARDS[[SSE: recommendations]]
    CARDS --> LLM[[SSE: Qwen3 streams the reply]]
```

The page sends `{message, history, context}` and gets back a stream of server-sent events: `recommendations`, `focus`, `status`, `token` and `done`.

| Route | Triggered by | Example |
|---|---|---|
| `search` | Anything shoppable | *"rose gold pendant under 30k"* |
| `more` | Asking for more | *"show me more"* |
| `refine` | Changing what is shown | *"cheaper"*, *"lighter"*, *"bolder"* |
| `detail` | A question about a shown piece | *"what's the purity of the first one?"* |
| `compare` | Two shown pieces | *"compare the first and the third"* |
| `similar` / `matching_set` | A visual follow-up | *"what goes with the first one?"* |
| `overview` | Asking what's on offer | *"what do you sell?"* |
| `ask` | A general jewellery question | *"is 18k good for daily wear?"* |
| `unavailable` | Something not stocked | *"silver anklets"* |
| `canned` | Greetings, policies, FAQs, off-topic | *"what's your return policy?"* |

## How photo search works

```mermaid
flowchart LR
    P([Photo upload]) --> CUT[rembg cut-out<br/>studio shots: colour mask]
    CUT --> SPLIT[Split into pieces<br/>e.g. necklace + earrings]
    SPLIT --> EMB[Marqo-FashionSigLIP<br/>768-d embeddings]
    EMB --> J{Is it jewellery?<br/>zero-shot ≥ 0.5}
    J -- no --> NO[Sorry, that's not jewellery]
    J -- yes --> CAT[Detect category<br/>≥ 0.6 → filter to it]
    CUT --> COL[Pixel colours:<br/>gold colour, stone colour]
    EMB --> LOOK[Zero-shot look:<br/>traditional / modern]
    CAT --> KNN[Chroma kNN<br/>60 candidates, similarity ≥ 0.65]
    KNN --> RR[Re-rank<br/>+0.04 metal · +0.03 stone · +0.03 look]
    COL --> RR
    LOOK --> RR
    RR --> OUT[[Results + 'Show only' chips<br/>+ a group per extra piece]]
```

In the screenshot above, one photo of a necklace set gives: *"a traditional yellow-gold necklace with red stones"*, 12 matching necklaces, and a separate earrings group for the earrings in the same photo.

## Data pipeline

```mermaid
flowchart LR
    S[Scraped catalogue<br/>3,567 products] --> CL[Clean<br/>dedupe by name, description<br/>and image hash]
    CL -->|3,496| EN[Enrich<br/>text rules first,<br/>then image pixels + zero-shot]
    EN --> MG[(MongoDB)]
    EN --> CT[(Chroma<br/>product_texts)]
    IMG[Product images] --> CI[(Chroma<br/>product_images)]
```

The source data only says `metal: Gold` and `gemstones: Diamond | Stone`. Enrichment adds the attributes customers actually ask about:

| Field | Filled from text | From the image | Still missing |
|---|---:|---:|---:|
| Gold colour (yellow / rose / white) | 3,419 | 38 | 39 |
| Stone type | 2,058 | – | 1,438 (plain gold) |
| Stone colour | 2,042 | 2 | 1,452 (plain gold) |
| Look (traditional / modern) | 2,917 | 448 | 131 |

Image values are only used where they agreed with the text at least 90% of the time on labelled products. See [`evaluations/attribute-extraction`](evaluations/attribute-extraction/report.md).

## Evaluation

Every model choice was measured on this catalogue, and the notebooks and scripts are in [`evaluations/`](evaluations).

### Image encoder: 7 models on 1,800 simulated customer photos

| Model | Photo R@10 | Phone-photo R@10 | nDCG@10 | Non-jewellery rejected | CPU ms / photo |
|---|---:|---:|---:|---:|---:|
| DINOv2-base | **0.992** | **0.970** | 0.707 | n/a | 441 |
| DINOv2-small | 0.990 | 0.953 | 0.686 | n/a | **40** |
| **Marqo-FashionSigLIP** ✅ | 0.986 | 0.937 | **0.773** | 0.99 | 99 |
| SigLIP2-base | 0.967 | 0.870 | 0.764 | 1.00 | 143 |
| CLIP ViT-L/14 | 0.961 | 0.810 | 0.728 | 0.96 | 434 |
| CLIP ViT-B/16 | 0.933 | 0.737 | 0.729 | 0.99 | 159 |
| CLIP ViT-B/32 (previous) | 0.907 | 0.657 | 0.707 | 0.97 | 85 |

Marqo-FashionSigLIP is within 0.01 of the best exact-match recall, and has the best visual relevance plus a text side for the "is this jewellery?" check. Compared with the previous CLIP model, earrings phone-photo R@10 went from **0.30 to 0.94**.

<p align="center">
<img src="evaluations/image-embedding-model/results/retrieval_quality_metric.png" alt="Image retrieval quality by model" width="48%">
<img src="evaluations/image-embedding-model/results/robustness_metric.png" alt="Robustness by photo distortion" width="48%">
</p>

### Text encoder: 5 models

I wrote up the methodology and what I learned in [Beyond the Leaderboard: Evaluating Embedding Models for RAG](https://medium.com/@gilakarahul/beyond-the-leaderboard-evaluating-embedding-models-for-rag-04b0f4d6f944).

| Model | nDCG@10 | Query ms | Docs / s |
|---|---:|---:|---:|
| **BGE-small-en-v1.5** ✅ | **0.931** | **2.0** | **112** |
| E5-base-v2 | 0.930 | 5.2 | 38 |
| E5-small-v2 | 0.912 | 2.1 | 111 |
| Qwen3-Embedding-0.6B | 0.901 | 44.5 | 5 |
| BGE-base-en-v1.5 | 0.890 | 4.6 | 39 |

<p align="center">
<img src="evaluations/text-embedding-model/results/quality_vs_latency.png" alt="Text embedding models: nDCG@10 and CPU query latency" width="90%">
</p>

BGE-small matches the best quality (E5-base is within 0.001) at less than half the query latency, and is about 20x faster than Qwen3-Embedding-0.6B, which scored lower on this catalogue.

### Background removal and re-ranking (leave-one-out, 500 products)

| Setup | Category P@10 | Gold colour P@10 | Look P@10 | Same-shoot rate ↓ |
|---|---:|---:|---:|---:|
| Raw photo | 0.924 | 0.740 | 0.710 | 0.941 |
| + rembg cut-out | **0.927** | 0.761 | 0.708 | 0.847 |
| + attribute re-rank | 0.908 | **0.825** | **0.757** | **0.844** |

"Same-shoot rate" measures how often results share the query's photo style (studio vs lifestyle). Chance is 0.751, so the cut-out removes most of the background bias.

### Latency

Medians over 5 runs on an Apple M1 (16 GB) running the whole stack in Docker, CPU only:

| Path | Median |
|---|---:|
| Text search, no LLM | 43 ms |
| Photo search (cut-out + embed + rerank) | 3.4 s |
| Similar pieces | 16 ms |
| Matching set (2 categories) | 25 ms |
| Chat: cards on screen | 0.1 s |
| Chat: first word of the reply | 8.8 s |
| Chat: full reply | 17.6 s |

The cards come from vector search and appear almost at once; the reply time is the 4B model on CPU. Docker on macOS can't use the GPU, and running Ollama natively on Apple Silicon is several times faster.

## Quick start

**Requirements:** Docker with Compose, about 8 GB of free RAM for Docker, and about 6 GB of disk for models.

```bash
git clone https://github.com/Rahul040202/tara-jewellery-ai.git
cd tara-jewellery-ai
cp .env.example .env
docker compose up --build -d
```

The first start downloads Qwen3 4B (about 2.5 GB) into the `ollama_data` volume, and the embedding models into `hf_cache`. Later starts reuse them.

Load the catalogue into MongoDB and both Chroma indexes (once):

```bash
DATA=data/enriched/all_jewellery_products_enriched.json
docker compose exec api python -m app.scripts.import_products $DATA --db mongo
docker compose exec api python -m app.scripts.import_products $DATA --db chroma
docker compose exec api python -m app.scripts.import_products $DATA --db images
```

| Open | URL |
|---|---|
| Shop | http://localhost:8000 |
| API docs (Swagger) | http://localhost:8000/docs |

## API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/chat` | Chat turn, streamed as server-sent events |
| `POST` | `/api/search/image` | Search by photo (multipart, ≤ 8 MB, HEIC supported) |
| `GET` | `/api/search/similar/{id}` | Pieces that look like a catalogue piece |
| `GET` | `/api/search/matching-set/{id}` | Complementary pieces (`?categories=Earrings,Bangles`) |
| `POST` | `/api/search/matching-set/from-image` | Complementary pieces for a photo |
| `POST` | `/api/search/products` | Next page of a chat search |
| `GET` | `/api/products` | List with filters (category, metal, purity, price, …) |
| `GET` | `/api/products/{id}` | One product |
| `POST` | `/api/products/add` | Add a product with its image |
| `POST` | `/api/products/import` | Bulk import: Excel workbook + ZIP of images |
| `PUT` | `/api/products/{id}` | Update fields |
| `DELETE` | `/api/products` | Delete by ids |

<details>
<summary>Example: a chat turn as server-sent events</summary>

```bash
curl -N http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message": "rose gold rings under 40k", "history": [], "context": null}'
```

```text
data: {"type": "status", "message": "Finding matching products"}
data: {"type": "recommendations", "products": [...], "filters": {"category": "Rings", "metal_colours": ["rose"], "max_price": 40000}, "mode": "new"}
data: {"type": "status", "message": "Writing response"}
data: {"type": "token", "content": "Here are"}
data: {"type": "token", "content": " some rose gold rings"}
...
data: {"type": "done"}
```

</details>

## Configuration

Settings come from environment variables or `.env` (see [`backend/app/core/config.py`](backend/app/core/config.py)).

| Variable | Default | What it does |
|---|---|---|
| `OLLAMA_MODEL` | `qwen3:4b-instruct-2507-q4_K_M` | Chat model; use an instruct (non-thinking) build for speed |
| `CHAT_REPLY_MAX_TOKENS` | `320` | Length cap for replies |
| `LLM_INTENT_EXTRACTION` | `false` | Adds an LLM pass for styles and occasions (one extra call per message) |
| `IMAGE_MIN_SIMILARITY` | `0.65` | Floor for photo-search results |
| `IMAGE_CATEGORY_CONFIDENCE` | `0.6` | Confidence needed to filter photo search to the detected category |
| `IMAGE_RERANK_METAL` / `_STONE` / `_LOOK` | `0.04` / `0.03` / `0.03` | Re-rank bonus per matching attribute |
| `CHAT_RELEVANCE_MAX_DISTANCE` | `0.85` | Above this, an unfiltered query is treated as off-catalogue |
| `STORE_CONTACT` | – | How customers reach the store, quoted in policy answers |

## Project layout

```text
tara-jewellery-ai/
├── backend/
│   ├── app/
│   │   ├── api/            # routers, dependency injection
│   │   ├── services/       # chat, search, image search, products, import
│   │   ├── domain/         # pure logic: routing, intent rules, refine, rerank
│   │   ├── constants/      # shopper vocabulary as word lists, FAQ, policies
│   │   ├── agents/         # text + image embedding models, sales agent
│   │   ├── llm/            # Ollama client, prompt loading
│   │   ├── db/             # MongoDB, ChromaDB, image store
│   │   ├── prompts/        # system prompts as plain text
│   │   ├── scripts/        # import, enrich, migrations
│   │   └── static/         # the shop: index.html, styles.css, js/*.js
│   └── tests/              # mirrors app/, plus labelled chat cases
├── Data/                   # scraping, cleaning and the enriched dataset
├── evaluations/            # model comparisons, reports, charts
├── docs/images/            # screenshots for this README
└── docker-compose.yml      # api · mongodb · chromadb · ollama
```

## Testing

```bash
docker compose exec api python -m pytest -q      # inside the container
cd backend && pytest -q                          # or locally, in a venv
```

- **416 tests** cover routing, intent extraction, search relaxation, re-ranking, the endpoints, both databases and the import pipeline.
- **140 labelled chat messages** in [`tests/data/chat_queries.json`](backend/tests/data/chat_queries.json) check that each one reaches the right route.

## Limitations and next steps

- **No authentication on catalogue writes.** Add an admin token before exposing the API.
- **Rings are the hardest photo-search category** (R@1 0.48): a ring photo has nothing that shows its scale.
- **Gold colour from photos is weak** for lifestyle shots, so rose and white come from text only.
- **Matching set from a photo** currently processes the photo twice; returning the default groups in the first response would halve the time.
- **One LLM** serves all chats, so replies queue under load; the cards still arrive first.

## License

[Apache 2.0](LICENSE)
