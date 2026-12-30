<div align="center">

<img src="frontend/public/logo.png" alt="" width="72">

# Memora

**A chat assistant with long-term memory.** Tell it something once and it still knows in the next conversation.

[**Live site**](https://memora-smoky.vercel.app) · [**Watch the video**](https://memora-smoky.vercel.app/memora-video.mp4) · [**Project brief (PDF)**](docs/memora-brief.pdf)

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-black?logo=next.js)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-336791?logo=postgresql&logoColor=white)
![Neo4j](https://img.shields.io/badge/Neo4j-018bff?logo=neo4j&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-DC244C)

<a href="https://memora-smoky.vercel.app/memora-video.mp4"><img src="docs/assets/video-preview.gif" alt="Memora answering a question from saved memories, then the knowledge graph" width="820"></a>

</div>

## What it does

- **Remembers.** Facts are pulled out of your messages and saved. A new chat can use all of them.
- **Shows its sources.** Beside every reply you see which memories it used and how closely each one matched.
- **Connects.** People, tools and projects become a graph you can explore.
- **Stays yours.** You can read, search and delete every memory.

## Measured results

| | Before | Now |
| :--- | ---: | ---: |
| Questions where the right memory reaches the model | 29% | **96%** |
| Time to the first word of a reply | 4.2 s | **2.0 s** |
| Memory text sent to the model, compared with sending everything | | **92% less** |
| Memory list request | 293 ms | **82 ms** |
| Installed backend packages | 1021 MB | **299 MB** |
| API starts with Redis, Qdrant and Neo4j all down | No | **Yes** |

Speeds come from a controlled test with fixed AI response times, not from the live site. [Method, limits and scripts](benchmarks/README.md).

## How it works

```mermaid
flowchart LR
    A[Your message] --> B[Embed it and<br/>work out what is asked]
    B --> C{Search at the same time}
    C --> D[(PostgreSQL<br/>vectors)]
    C --> E[(Qdrant<br/>vectors)]
    C --> F[(Neo4j<br/>graph)]
    D --> G[Rank and keep<br/>the best 8]
    E --> G
    F --> G
    G --> H[Reply, streamed]
    H --> I[Save new facts and<br/>update the graph]
```

Memories are ranked by `0.5 × similarity + 0.2 × importance + 0.2 × recency + 0.1 × decay`.

PostgreSQL holds the original data, and the other stores can be rebuilt from it. If Redis, Qdrant or Neo4j goes down, chat keeps working.

More detail: [architecture](docs/architecture.md) · [memory system](docs/memory-system.md) · [deployment](docs/deployment.md)

## Screenshots

| | |
| :---: | :---: |
| ![Chat](docs/assets/chat.png)<br/>**Chat**, with the memories behind the answer | ![Knowledge graph](docs/assets/graph.png)<br/>**Knowledge graph** |
| ![Fact Explorer](docs/assets/facts.png)<br/>**Fact Explorer** | ![Entity Explorer](docs/assets/explorer.png)<br/>**Entity Explorer** |

## Built with

| Part | Tools |
| :--- | :--- |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS, Zustand, SWR |
| Backend | FastAPI, SQLAlchemy, server-sent events, Celery (optional) |
| AI | Google Gemini for chat, embeddings and entity extraction, or Hugging Face models |
| Data | PostgreSQL with pgvector, Qdrant, Neo4j, Redis |
| Hosting | Vercel, Railway, Supabase |

## Run it

You need Docker and a free [Gemini API key](https://aistudio.google.com/apikey).

```bash
git clone https://github.com/Parul2007/Memora.git
cd Memora
cp .env.example .env                  # set GEMINI_API_KEY
cp .env.example frontend/.env.local   # set the NEXT_PUBLIC_ values
cd docker && docker compose up --build
```

Open http://localhost:3000. The API documentation is at http://localhost:8000/docs.

Run the tests with:

```bash
pip install -r requirements.txt
CI=true PYTHONPATH=. pytest tests
```

## Known limits

- Decay and retention code exists but isn't scheduled yet, so old memories are never removed automatically.
- The retrieval test has 100 memories from one invented person. Results on larger or messier data may differ.
- Free AI plans are sometimes overloaded, which slows replies.

## License

All rights reserved. You're welcome to read the code for learning or evaluation. Please ask before reusing it.
