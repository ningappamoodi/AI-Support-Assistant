# AI Support Assistant

A full-stack Retrieval-Augmented Generation (RAG) support assistant with a **React + TypeScript + Vite** frontend and a **Python + FastAPI** backend.

## Project Structure

```text
ai-support-assistant/
│
├── frontend/                 # React + TypeScript + Vite
│   ├── src/
│   │   ├── components/
│   │   ├── services/
│   │   ├── hooks/
│   │   ├── types/
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── package.json
│   └── vite.config.ts
│
├── backend/                  # Python + FastAPI
│   ├── app/
│   │   ├── api/
│   │   ├── services/
│   │   ├── schemas/
│   │   ├── models/
│   │   └── main.py
│   ├── evaluation/
│   ├── tests/
│   └── requirements.txt
│
├── data/
│   └── sample_docs/
│
├── docker-compose.yml
├── .gitignore
├── README.md
└── .env.example
```

## Quick Start

### 1. Environment Setup

```bash
cp .env.example .env
```

### 2. Backend (FastAPI)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt

cd backend
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

The frontend runs at `http://localhost:5173` and proxies `/api`, `/documents`, and `/health` requests to `http://localhost:8000`.

## Running Tests & Evaluation

```bash
cd backend
pytest
python evaluation/evaluate.py
```

## Docker

```bash
docker compose up --build
```
