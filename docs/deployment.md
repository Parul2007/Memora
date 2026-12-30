# Deployment

## With Docker

```bash
cp .env.example .env                  # add an AI key
cp .env.example frontend/.env.local   # add the NEXT_PUBLIC_ values
cd docker
docker compose up --build
```

This starts PostgreSQL, Redis, Qdrant, Neo4j, the API on port 8000 and the frontend on port 3000.

## Hosted, on free plans

| Part | Service |
| :--- | :--- |
| Frontend | Vercel, root folder `frontend` |
| Backend | Railway, using `railway.toml` |
| PostgreSQL and sign-in | Supabase, session pooler on port 5432 |
| Vectors | Qdrant Cloud |
| Graph | Neo4j Aura |
| Redis | Upstash |
| AI | Google Gemini |

Every push to `main` redeploys both sides.

### Settings the backend needs

`POSTGRES_URL`, `GEMINI_API_KEY`, `SUPABASE_URL`, `QDRANT_URL`, `QDRANT_API_KEY`, `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `REDIS_URL`

The frontend needs `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY`. [`.env.example`](../.env.example) lists the rest.

## Checking it works

- `GET /health/live`: the process is up.
- `GET /health/ready`: the state of each database and the AI provider.

## Things to know

- **Free databases pause.** Supabase and Qdrant pause when unused, and Neo4j Aura deletes idle free databases. An empty Neo4j or Qdrant is refilled from PostgreSQL when its address or the embedding model changes.
- **Changing the embedding model** embeds every memory again on the next start.
- **Supabase's port 6543 doesn't work**, because asyncpg uses prepared statements. The app refuses to start with it.
