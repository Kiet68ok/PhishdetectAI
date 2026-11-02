# PhishDetect demo

Latest review and fixes: [10/10/2026 project review](PROJECT_REVIEW_2026-10-10.md). Start the root Docker stack below and open **http://127.0.0.1:18000**.

Current C3 integration (09/10/2026): [C3_INTEGRATION.md](C3_INTEGRATION.md). The full C3 archive is present under `c3-service/vendor`, verified against its SHA-256 manifest, and the local model service has passed real-inference tests. For the complete Docker demo, use the root Compose stack below. For separate-service development, start C3 with `docker compose -f c3-service\compose.yml up --build -d` and configure `C3_BASE_URL=http://127.0.0.1:8001` in the backend `.env`.

Previous local audit and SRS traceability: [Demo readiness — 06/10/2026](DEMO_READINESS_2026-10-06.md). This distinguishes tested demo flows from unfinished SRS requirements and documents the ML handoff boundary.

This is a local/staging product demo. Every uncached URL scan runs through the C3 XGBoost URL channel and receives its TreeSHAP explanation; Redis reuses the saved model output and explanation for repeats. URL scanning does not consult threat feeds. The backend feed synchronization subsystem remains available but is separate from URL inference. The URL score is uncalibrated and is not the email cascade's conformal guarantee. Email uses the configured C3 service. If either model service is unavailable, the application reports that state instead of fabricating a prediction. PostgreSQL history, accounts, feedback, Redis caching and the API calls are real.

## Run the complete demo with Docker

The root Compose stack builds the web/API container and C3 image, then starts PostgreSQL and Redis with health-gated startup. It is isolated from the separate development Compose projects and serves the built React app and API together at `http://127.0.0.1:18000`.

```powershell
docker compose up --build -d
docker compose ps
```

Mở ứng dụng tại **http://127.0.0.1:18000** và trang xem PostgreSQL của stack chính tại **http://127.0.0.1:8082**. Trang xem kết nối đúng database trong volume `phishdetect_demo_data`. Môi trường dev riêng dùng cổng 8081 và database khác. Trang xem có quyền sửa dữ liệu, vì vậy không mở cổng này ra mạng.

The first build downloads the pinned runtime packages. C3 model artifacts are mounted read-only from `c3-service\vendor`; they are not copied into either image. Check startup or inference logs with:

```powershell
docker compose logs --tail 100 app c3
```

Compose keeps the demo database in the named volume `phishdetect_demo_data`. `docker compose down` stops the services without deleting that data. **Do not use `docker compose down -v` unless you intend to erase the demo database.**

This stack binds the web app to loopback only and uses development defaults for its local database and JWT secret. Do not expose it to a network as-is. Before sharing it beyond your machine, create a root `.env` file (ignored by Git) and set at least a unique `JWT_SECRET_KEY`; optionally set `ADMIN_EMAIL` and a strong `ADMIN_PASSWORD` to create a local admin, and `C3_API_KEY` if C3 authentication is enabled. Use a production deployment configuration and secret management before any public deployment. Never put C3 keys in frontend variables.

## Run services separately for development

1. From `phishdetect-backend`, start PostgreSQL, Redis, and the local database viewer:

   ```powershell
   docker compose up -d
   ```

2. Create `phishdetect-backend\.env` from `.env.example` if needed. Set `C3_BASE_URL=http://127.0.0.1:8001` and `C3_MODEL_REVISION=seed0-v2`.
3. From the repository root, start C3:

   ```powershell
   docker compose -f c3-service\compose.yml up --build -d
   ```

4. In separate terminals, run the backend and frontend:

   ```powershell
   cd phishdetect-backend
   python -m uvicorn app.main:app --reload
   ```

   ```powershell
   cd phishdetect-frontend
   npm install
   npm run dev
   ```

5. Open `http://localhost:5173`. Leave `VITE_API_BASE_URL` empty; Vite proxies `/api` and `/health` to `http://127.0.0.1:8000` by default. Set `VITE_API_PROXY_TARGET` only if the backend uses another address.

On startup the API checks feed schedules every minute, synchronizes successful feeds every 12 hours, and retries failures after one hour. PhishTank uses a descriptive User-Agent and can use the limited public JSON feed; configuring `PHISHTANK_API_KEY` enables its documented compressed feed. Disable it with `PHISHTANK_ENABLED=false` if that feed is not needed.

For demo registration, `ENV=development` or `ENV=demo` returns a demo activation token in the registration response. The web shows an **Activate demo account** link. Other environments do not expose that response field. Actual email delivery is still a stub; activation credentials are not logged. Production email verification still needs a delivery provider.

## Demonstration flow

1. Overview → URL Scan → choose an example → Analyze URL. Choosing an example does not submit it.
2. Create account → Activate demo account → Sign in. Reload to demonstrate session restoration.
3. Run a URL scan while signed in. Repeat it to show the cached result: the method changes to *Served from cache* and the explanation reuses the XGBoost score and TreeSHAP factors recorded by the first scan.
4. Analyze compose/raw/EML inputs and inspect the cascade decision. No mailbox integration is provided. See C3_INTEGRATION.md for retention and scientific limits.
5. Open Scan History → scan details → review scanned input and explanation → submit feedback.
6. Open My Feedback to review its status.
7. Use an administrator account for system statistics, global history, feedback review and audit events. Admin tabs retain their address on reload and when returning from scan details.
8. Delete a personal scan after confirmation. Its explanation and associated feedback are deleted with it.

Guest scans are logged by the backend but are not linked to a later account. Sign in **before** scanning to use personal history and explanations. Expired authenticated requests must not silently become guest scans.

The web app's Extension page does not install or pair an extension. A separate manual URL-scanning Chrome/Edge extension is included in `phishdetect-extension`; follow its README to load it unpacked. It does not monitor or block browsing automatically. The integrated Docker stack is a local demo setup, not a public production deployment.

## Model integration boundary and limits

- Web and Chromium clients continue calling `POST /api/check-url` and `POST /api/check-email`; backend adapters call the separate C3 service.
- The URL scan path does not query threat feeds. Redis hits reuse the saved XGBoost analysis and TreeSHAP; cache misses call the C3 URL model.
- Email inference uses the supplied C3 cascade through `app/services/c3_service.py`. URL inference uses the C3 XGBoost URL channel through `app/services/url_model_service.py`.
- URL-channel scores and threshold are not calibrated phishing probabilities or conformal guarantees. Do not present them as equivalent to the email cascade's operating points.
- No heuristic prediction fallback is available; if a model is unavailable, the scan reports the service error.
- Version models and cache namespaces together when deploying a new model.
- C3 performs heavy inference in its isolated service; real quality and production latency still require separate validation on representative data and deployment hardware.

## Checks

The interface follows the supplied dark security-console reference: a full-width header, navy sidebar, blue accents, a dashboard quick-scan form and a two-column scanner on wide screens. Dashboard Analyze calls the same URL API as the full scanner. Status and demo labels describe actual functionality rather than simulated live threat alerts. All theme colors live as CSS variables in `:root` at the top of `src/index.css`. Restart `npm run dev` after changing `tailwind.config.js`; an already-running dev server keeps the old configuration.

Frontend-only layout checks: start Vite, then run `npm run test:ui`. These nine browser scenarios use mocked API responses, do not require a backend and do not create database records. They cover the actual computed theme colors, desktop/mobile overflow, scanner results, account forms, signed-in/admin pages and error recovery. Set `UI_BASE_URL` if Vite uses a port other than 5173. Screenshots are saved under `phishdetect-frontend/test-results`.

Backend regression checks: `python -m unittest discover -s tests -v` from the backend directory.

Frontend build: `npm run build` from the frontend directory.

Browser checks: start the API and Vite first, then run `npm run test:e2e`. The Playwright configuration uses installed Microsoft Edge. The real integration test creates a unique demo account and scan records in the configured local database; use a disposable demo database if those records are unwanted. The admin error-recovery test uses mocked responses and is not an end-to-end validation of administrator APIs.
