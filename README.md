# 🎬 LazyPlayer

**Self-hosted Netflix-style media server** for locally downloaded movies & series.

Drop a downloaded movie into the watch folder → LazyPlayer detects it, fetches the poster/overview/genres from **TMDB**, adds it to your catalog, and lets you stream it in the browser with resume support.

> Built to practice: clean architecture, async Python, Docker, and a modern React frontend.

## ✨ Features

- 📁 **Library scanner** — watches a folder, detects video files
- 🎞️ **TMDB enrichment** — poster, overview, genres, year, rating (filename → movie match)
- 📺 **Browser streaming** — HTTP Range support, resume playback ("Continue watching")
- 🗂️ **Catalog API** — FastAPI + PostgreSQL (clean architecture: api → services → repositories)

## 🧱 Stack

| Layer | Tech |
|-------|------|
| Backend | Python · FastAPI · SQLAlchemy · Alembic |
| DB | PostgreSQL (Docker) |
| Metadata | TMDB API |
| Frontend | React · TypeScript · Vite |
| Infra | Docker Compose |

## 🚀 Quick Start

```bash
# 1. Copy env template
cp .env.example .env
#    → set TMDB_API_KEY + MEDIA_PATH

# 2. Boot the stack
docker compose up --build

# 3. Open the UI
open http://localhost:3000
```

## 🗺️ Roadmap

- ✅ **Phase 1** — MVP: catalog + streaming (movies)
- 🔜 **Phase 2** — Series (episodes tracking), ffmpeg transcoding (MKV), search & filters
- 🔜 **Phase 3** — Automated downloads (radarr/sonarr), collections, profiles

## 🧠 Architecture

```
backend/            FastAPI, clean architecture
  app/
    api/            HTTP routers
    services/       business logic (scanner, metadata, progress)
    repositories/   data access (SQLAlchemy)
    models/         ORM models
    schemas/        Pydantic DTOs
    core/           config, db session, TMDB client
frontend/           React + TS (Netflix-style UI)
docker-compose.yml  postgres + backend + frontend
```

## 🔑 TMDB API Key

1. Create a free account at [themoviedb.org](https://www.themoviedb.org)
2. Go to *Settings → API* → request an API key (v3)
3. Put it in `.env` as `TMDB_API_KEY`
