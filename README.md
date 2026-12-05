# Tara Jewellery: AI-Powered Jewellery Recommendation Assistant

## Overview

**Tara Jewellery** is a multimodal jewellery recommendation platform that transforms traditional jewellery shopping into an intelligent conversational experience. Instead of relying on static filters and keyword searches, Tara Jewellery acts as a virtual jewellery consultant that understands customer preferences through natural language and image inputs.

Using **LLMs, computer vision embeddings, and vector search**, the system delivers personalized recommendations based on budget, occasion, metal type, gemstones, design style, and visual similarity.

---

## Problem Statement

Traditional jewellery shopping platforms often face challenges such as:

* Limited personalization
* Ineffective keyword-based searches
* Difficulty expressing design preferences
* Lack of visual similarity search
* Non-conversational customer assistance

As a result, customers spend significant time browsing large catalogs before finding suitable products.

---

## Solution

Tara Jewellery enables customers to:

* Discover jewellery through natural conversations
* Upload reference images for similar product search
* Receive personalized recommendations
* Combine text and image inputs for hybrid search
* Maintain preference memory throughout a session

The platform functions as a digital jewellery consultant, guiding users toward products that match their needs and preferences.

---

## Core Features

### Conversational Product Discovery

Users can describe their requirements naturally:

> "I need an anniversary gift for my wife under ₹50,000."

The system extracts preferences such as:

* Budget
* Occasion
* Recipient
* Product type
* Style preferences

---

### Personalized Recommendations

Recommendations are generated using:

* Budget compatibility
* Metal preference
* Gemstone preference
* Occasion suitability
* Design style
* Product similarity

Each recommendation is ranked and tailored to the user's preferences.

---

### Image-Based Similarity Search

Users can upload jewellery images to find visually similar products.

Example:

> "Show me something similar to this necklace in rose gold under ₹75,000."

The system uses image embeddings to retrieve matching designs from the catalog.

---

### Multimodal Hybrid Search

Supports combined image and text queries.

Example:

> "Find similar earrings with a minimalist design."

This combines visual similarity with textual preferences for more accurate recommendations.

---

### Conversational Memory

The assistant remembers user preferences during a session, including:

* Budget range
* Preferred metal
* Style preferences
* Occasion

Future recommendations automatically adapt to this context.

---

### Explainable Recommendations

Every recommendation includes a clear explanation.

Example:

✅ Matches your preferred gold jewellery style
✅ Suitable for anniversary gifting
✅ Within your budget
✅ Similar to your uploaded reference image

---

## Tech Stack

### Frontend

* Next.js
* React
* Tailwind CSS

### Backend

* FastAPI
* Python

### AI Models

* **Qwen 3** (via Ollama) – Conversational AI
* **SigLIP** – Image Embeddings & Visual Search

### Data Layer

* **ChromaDB** – Vector Database
* **SQLite** (Prototype)
* **PostgreSQL** (Production)

## Run the local Qwen 3 assistant

The API uses the Ollama Python client to call `qwen3:4b`. Docker Compose starts an
Ollama server, downloads the model into the persistent `ollama_data` volume, and only
then starts the API. The first startup needs an internet connection and downloads about
2.5 GB of model data. [Ollama's model library lists the `qwen3:4b` tag and its size.](https://ollama.com/library/qwen3%3A4b)

Create the `.env` file expected by the API service (it can be empty if no additional
settings are needed), then run:

```bash
docker compose up --build
```

The API is available at `http://localhost:8000`; Ollama is available at
`http://localhost:11434`. To choose a different Ollama model tag, set `OLLAMA_MODEL`
in `.env` before starting Compose. The default is `qwen3:4b`.

For running the API outside Compose, install `backend/requirements.txt` and set
`OLLAMA_BASE_URL` (default `http://localhost:11434`) and `OLLAMA_MODEL` in the
environment. Start Ollama separately and pull the model with `ollama pull qwen3:4b`.

---

## Recommendation Pipeline

```text
User Query
    ↓
Intent Extraction
    ↓
Preference Memory Update
    ↓
Text/Image Embedding Generation
    ↓
Vector Similarity Retrieval
    ↓
Business Rule Filtering
    ↓
Product Ranking
    ↓
LLM-Based Explanation
    ↓
Final Recommendation
```

---

## Key Highlights

* Conversational jewellery discovery
* Personalized recommendations
* Image-based similarity search
* Multimodal (text + image) retrieval
* Context-aware preference memory
* Explainable AI recommendations

---

## Expected Outcome

Tara Jewellery aims to simplify jewellery discovery, improve recommendation relevance, and provide a personalized shopping experience similar to interacting with an in-store jewellery consultant. By combining conversational AI with multimodal search, customers can find products faster and more naturally.

