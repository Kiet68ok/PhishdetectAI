# PhishDetectAI - Backend, C3-Phish and Docker

This repository contains the backend, the C3-Phish runtime wrapper, and Docker configuration only. Frontend and Chrome Extension sources are intentionally not included in this contribution.

## Important prerequisites

- The root `Dockerfile` builds the React frontend from `phishdetect-frontend/`. That directory is intentionally absent, so the root image and `docker compose up --build` will not build until the frontend is added.
- C3 model weights, datasets, and vendor source are intentionally excluded. Prepare `c3-service/vendor/` from the approved C3 experiment archive using `c3-service/prepare_vendor.py` before starting the C3 service.
- Never commit `.env` files or real passwords/API keys. Start from `.env.example` and replace every placeholder locally.

## Files in this contribution

- `phishdetect-backend/`: FastAPI application, tests, dependency list, backend configuration example, and backend documentation.
- `c3-service/`: C3 API/runtime wrapper, tests, dependency list, and C3 Docker configuration.
- `Dockerfile`, `compose.yaml`, `.dockerignore`, `.gitignore`: root Docker build and full-stack Compose configuration.

See `phishdetect-backend/README.md` and `c3-service/README.md` for API and runtime details.

For the root Compose stack, copy `.env.example` to `.env` and set unique local `POSTGRES_PASSWORD` and `JWT_SECRET_KEY` values. The root stack expects all assigned application components, including the frontend, to be present.
