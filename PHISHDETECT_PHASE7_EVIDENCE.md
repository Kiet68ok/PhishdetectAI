# PHISHDETECT AI — Phase 7: Application Completion and System Validation

> **Mục đích.** Hồ sơ này là căn cứ kỹ thuật để viết Phase 7 của báo cáo tốt nghiệp. Mọi nhận định về phần mềm được đối chiếu với source code hiện có; mô hình nghiên cứu C3-Phish do nhóm ATTT bàn giao được phân biệt rõ với lớp tích hợp do nhóm KTPM xây dựng.
>
> **Ngày audit:** 02/12/2026 (Asia/Ho_Chi_Minh)
> **Repository state trước khi tạo tài liệu:** `main`, `HEAD = b9b4825` (`refactor UI`), `origin/main = b9b4825`, working tree sạch.
> **Phạm vi:** chỉ tạo tài liệu này. Không sửa application source, model artifact, database, Docker runtime hay secret.

## 0. Quy ước bằng chứng và giới hạn

| Nhãn | Ý nghĩa |
|---|---|
| **Verified (source)** | Có thể khẳng định từ source/migration/configuration đang có, với tham chiếu file:dòng. |
| **Verified (historical runtime)** | Có evidence runtime có ngày cụ thể trong `test-results/`; không được suy rộng thành kết quả của mọi commit/môi trường hiện tại. |
| **Partially Verified** | Có source hoặc evidence một phần nhưng còn thiếu điều kiện runtime, browser thật, credentials, artifact, hay môi trường. |
| **Not Verified** | Chưa chạy/không có đủ bằng chứng trong audit này. |
| **Not Implemented / Legacy** | Không có trong luồng application hiện tại, hoặc module còn lại không tham gia luồng được mô tả. |

### 0.1 Phương pháp

1. Đọc router, service, schema, ORM model, migration, frontend route, extension Manifest V3, wrapper C3, Docker Compose và các test/report hiện có.
2. Không dùng SRS cũ làm nguồn sự thật khi khác source.
3. Không in giá trị `.env`, API key, SMTP password, JWT secret, OAuth credential, token hay dữ liệu người dùng.
4. Không chạy POST scan, migration, test có thể ghi vào DB/Redis hoặc gửi email. Những test chỉ có mặt trong repository **không mặc nhiên là PASS**.

### 0.2 Ranh giới trách nhiệm

| Phần | Chủ sở hữu/nguồn | Trách nhiệm thực tế |
|---|---|---|
| C3-Phish `vendor/` | Nhóm ATTT / artifact bàn giao | Parser, feature extraction, email cascade, URL channel, artifact/threshold nghiên cứu và API webapp gốc. |
| `c3-service/api_server.py`, `predictor_service.py` | KTPM integration wrapper | Khởi tạo một `Engine`, bảo vệ API, timeout/concurrency URL, API URL-only, TreeSHAP mapping và fingerprint cache. |
| `phishdetect-backend/` | KTPM | FastAPI, account/session, persistence, C3 client, cache/rate-limit, authorization, result/UI contract. |
| `phishdetect-frontend/` | KTPM | React UI, routing, API client, result visualization and forms. |
| `phishdetect-extension/` | KTPM | Manifest V3, opt-in permission, browser/Gmail scan, overlay and backend calls. |

Không được mô tả feature/threshold/accuracy của C3 là kết quả do KTPM huấn luyện, cũng không mô tả UI/API của KTPM như một phần thuật toán C3 nguyên bản.

---

## 1. Application Requirements Finalization

### 1.1 Phạm vi ứng dụng và actors

PhishDetect AI là portal/browser extension để gửi URL hoặc email đến C3 service, lưu snapshot quyết định và hiển thị lời giải thích. Standalone URL scanner dùng **C3 XGBoost URL channel**; email scanner dùng **C3 cascade**. URL scanner không mở URL đích, không DNS lookup và không kiểm tra khả dụng website ([`c3-service/predictor_service.py:1-6`](c3-service/predictor_service.py#L1-L6), [`:34-67`](c3-service/predictor_service.py#L34-L67)).

| Actor | Quyền đã xác minh | Giới hạn |
|---|---|---|
| Guest | Quét URL/email, xem response trực tiếp; extension cũng gửi guest scan. | Không xem history/scan detail thường, không feedback; extension guest nhận token xem bản rút gọn. [`scan.py:101-161`](phishdetect-backend/app/api/routes/scan.py#L101-L161), [`:164-213`](phishdetect-backend/app/api/routes/scan.py#L164-L213). |
| Registered user | Quét, history/report/detail của chính mình, feedback, profile/change password, liên kết Google nếu có password. | Không có quyền admin; tài khoản `pending/locked/disabled` không được tạo session. [`auth.py:160-173`](phishdetect-backend/app/api/routes/auth.py#L160-L173). |
| Administrator | Quyền user và endpoint admin: statistics, global scan history/detail, audit logs, feedback review, C3 Research Lab. | Không có route huấn luyện/recalibrate C3 qua portal. [`admin.py`](phishdetect-backend/app/api/routes/admin.py), [`research.py:1-13`](phishdetect-backend/app/api/routes/research.py#L1-L13). |
| Google OAuth provider | Xác thực OpenID Connect bên ngoài, trả identity cho server. | Không cấp admin; source không auto-link chỉ vì email trùng. [`google_accounts.py`](phishdetect-backend/app/services/google_accounts.py). |
| C3 service | Suy luận email/URL, status và research endpoints. | Không là public browser API mặc định; backend gọi server-to-server với `X-API-Key`. [`c3_service.py:109-157`](phishdetect-backend/app/services/c3_service.py#L109-L157). |
| SMTP provider / Mailpit | Gửi verification/reset message. | Mailpit local là inbox kiểm thử, không chứng minh gửi email Internet. |
| Browser Extension | Người dùng bật opt-in Auto URL/Gmail; gửi payload giới hạn sang backend và hiển thị warning. | Không tự động chặn website; không thu thập cookie, password, attachment hay full HTML. [`phishdetect-extension/README.md:45-50`](phishdetect-extension/README.md#L45-L50). |

### 1.2 Functional requirements đã xác minh

| ID | Requirement đã triển khai | Bằng chứng source | Trạng thái |
|---|---|---|---|
| FR-01 | Guest quét URL HTTP(S), có validation, rate limit, snapshot kết quả. | [`schemas/scan.py:13-45`](phishdetect-backend/app/schemas/scan.py#L13-L45), [`scan.py:101-161`](phishdetect-backend/app/api/routes/scan.py#L101-L161) | Verified |
| FR-02 | Guest quét email form (sender/subject/body), chọn `c3-ft` hoặc `c3`. | [`schemas/scan.py:48-68`](phishdetect-backend/app/schemas/scan.py#L48-L68), [`scan.py:244-261`](phishdetect-backend/app/api/routes/scan.py#L244-L261) | Verified |
| FR-03 | Nhập email RAW và upload `.eml` tối đa 5 MB. | [`scan.py:244-261`](phishdetect-backend/app/api/routes/scan.py#L244-L261), [`:299-331`](phishdetect-backend/app/api/routes/scan.py#L299-L331), [`config.py:59-61`](phishdetect-backend/app/core/config.py#L59-L61) | Verified |
| FR-04 | Đăng ký tạo user `pending`, phát verification token hash, verification/resend. | [`auth.py:61-121`](phishdetect-backend/app/api/routes/auth.py#L61-L121), [`email_verification.py`](phishdetect-backend/app/services/email_verification.py) | Verified |
| FR-05 | Password login/logout/refresh/change password; session refresh hash/revocation. | [`auth.py:160-258`](phishdetect-backend/app/api/routes/auth.py#L160-L258), [`models/user.py:41-51`](phishdetect-backend/app/models/user.py#L41-L51) | Verified |
| FR-06 | Forgot/reset password dùng token one-time hash và revoke session khi reset. | [`auth.py:124-157`](phishdetect-backend/app/api/routes/auth.py#L124-L157), [`password_reset.py`](phishdetect-backend/app/services/password_reset.py) | Verified |
| FR-07 | Google Login Authorization Code/PKCE/state/nonce; Google-only account có `password_hash=NULL`. | [`google_auth.py:48-146`](phishdetect-backend/app/api/routes/google_auth.py#L48-L146), [`models/auth_identity.py:11-23`](phishdetect-backend/app/models/auth_identity.py#L11-L23) | Verified (source); real provider depends credentials |
| FR-08 | Link Google chỉ từ active session và re-auth current password; không tự link email trùng. | [`google_auth.py:73-85`](phishdetect-backend/app/api/routes/google_auth.py#L73-L85), [`google_accounts.py`](phishdetect-backend/app/services/google_accounts.py) | Verified |
| FR-09 | History, scan detail/explanation owner/admin; delete one/bulk. | [`history.py`](phishdetect-backend/app/api/routes/history.py), [`scan.py:333-380`](phishdetect-backend/app/api/routes/scan.py#L333-L380) | Verified |
| FR-10 | User feedback and admin feedback review. | [`feedback.py`](phishdetect-backend/app/api/routes/feedback.py), [`models/feedback.py:12-40`](phishdetect-backend/app/models/feedback.py#L12-L40) | Verified |
| FR-11 | Explainable URL result (TreeSHAP) and email cascade metadata/channel explanation snapshot. | [`predictor_service.py:120-158`](c3-service/predictor_service.py#L120-L158), [`scan.py:263-297`](phishdetect-backend/app/api/routes/scan.py#L263-L297) | Verified |
| FR-12 | Print/PDF export result in frontend. | Result pages/components are present; browser/print integration must be demonstrated in UI test. | Partially Verified |
| FR-13 | Admin dashboard/global scan history/audit logs. | [`admin.py`](phishdetect-backend/app/api/routes/admin.py), [`App.tsx:88-95`](phishdetect-frontend/src/App.tsx#L88-L95) | Verified |
| FR-14 | Research Lab reads/evaluates C3 experiment data; published assets are read-only and hash-checked. | [`research.py`](phishdetect-backend/app/api/routes/research.py), [`published_results.py:1-73`](phishdetect-backend/app/api/routes/published_results.py#L1-L73) | Verified |
| FR-15 | Chrome/Edge Manifest V3 popup, Auto URL Scan and opt-in Gmail Auto Email Scan. | [`manifest.json:2-12`](phishdetect-extension/manifest.json#L2-L12), [`service-worker.js`](phishdetect-extension/service-worker.js), [`gmail-content.js`](phishdetect-extension/gmail-content.js) | Verified (source) |
| FR-16 | Health monitoring for DB/Redis and model engine endpoints. | [`main.py:134-142`](phishdetect-backend/app/main.py#L134-L142), [`scan.py:35-40`](phishdetect-backend/app/api/routes/scan.py#L35-L40), [`api_server.py:176-185`](c3-service/api_server.py#L176-L185) | Verified |

### 1.3 Non-functional requirements and business rules

| ID | Requirement/rule | Implementation evidence | Status |
|---|---|---|---|
| NFR-01 | Input validation and bounded payload sizes. | URL 2,048 chars, email body 100,000 chars, raw/EML 5 MB. [`schemas/scan.py:13-68`](phishdetect-backend/app/schemas/scan.py#L13-L68), [`config.py:61`](phishdetect-backend/app/core/config.py#L61) | Verified |
| NFR-02 | Password complexity and bcrypt byte limit. | Minimum 8, uppercase, number, special, max 72 UTF-8 bytes. [`schemas/auth.py:40-55`](phishdetect-backend/app/schemas/auth.py#L40-L55) | Verified |
| NFR-03 | Case-insensitive unique user email/username. | Functional unique indexes. [`models/user.py:30-34`](phishdetect-backend/app/models/user.py#L30-L34) | Verified |
| NFR-04 | Scan rate limit is atomic and fails closed if Redis unavailable. | Redis Lua counter and 503 handling. [`cache_service.py:20-60`](phishdetect-backend/app/services/cache_service.py#L20-L60), [`rate_limit.py:8-19`](phishdetect-backend/app/api/rate_limit.py#L8-L19) | Verified |
| NFR-05 | URL cache only reusable for same inference configuration. | Cache stores/compares inference fingerprint; C3 fingerprint uses artifact/preprocess/revision/threshold. [`cache_service.py`](phishdetect-backend/app/services/cache_service.py), [`predictor_service.py:97-118`](c3-service/predictor_service.py#L97-L118) | Verified |
| NFR-06 | No raw verification/reset tokens stored in PostgreSQL. | `token_hash`, expiry and used/revoked timestamps. [`models/email_verification.py:12-25`](phishdetect-backend/app/models/email_verification.py#L12-L25), [`models/password_reset.py:12-25`](phishdetect-backend/app/models/password_reset.py#L12-L25) | Verified |
| NFR-07 | CORS configurable, credentials allowed for configured origins only. | [`main.py:116-122`](phishdetect-backend/app/main.py#L116-L122), [`config.py:79-93`](phishdetect-backend/app/core/config.py#L79-L93) | Verified (source); production origin needs deployment check |
| NFR-08 | Model timeout/error mapped explicitly; no silent heuristic fallback. | [`c3_service.py`](phishdetect-backend/app/services/c3_service.py), [`url_model_service.py`](phishdetect-backend/app/services/url_model_service.py), [`api_server.py:67-96`](c3-service/api_server.py#L67-L96) | Verified |
| NFR-09 | Accessible frontend forms/loading/error states. | React components and Playwright tests exist; full accessibility audit not present in evidence. | Partially Verified |
| NFR-10 | Persistent volumes and Docker health checks. | Compose service health/dependencies and volumes. [`compose.yaml:1-133`](compose.yaml#L1-L133) | Verified (configuration) |

### 1.4 Limitations that must be stated in the report

1. **Standalone URL score is not a calibrated phishing probability** and its application threshold `0.5` is not the email conformal threshold. It is a lexical signal from the C3 URL channel trained with email labels. [`predictor_service.py:21-27`](c3-service/predictor_service.py#L21-L27), [`api_server.py:108-110`](c3-service/api_server.py#L108-L110).
2. URL scan does not fetch, resolve DNS, follow redirects or test reachability. It must not be marketed as a website reputation/vulnerability scanner.
3. Gmail DOM scan lacks original MIME headers/attachments and can differ from RAW/`.eml` result. [`gmail-content.js`](phishdetect-extension/gmail-content.js), [`scan.py:244-331`](phishdetect-backend/app/api/routes/scan.py#L244-L331).
4. The official tracked extension README describes a localhost-only workflow; an untracked release package must be versioned/audited separately before claiming public-VPS support. [`phishdetect-extension/README.md:43-50`](phishdetect-extension/README.md#L43-L50).
5. Threat-feed sync exists as a separate subsystem, but the URL scan route calls C3 URL inference/cache—not a threat-feed verdict. [`scan.py:101-161`](phishdetect-backend/app/api/routes/scan.py#L101-L161), [`main.py:34-36`](phishdetect-backend/app/main.py#L34-L36).

---

## 2. Use-case model

### 2.1 Use case list

| UC | Actor | Use case | Preconditions | Main postcondition | Status |
|---|---|---|---|---|---|
| UC-01 | Guest/User | Scan URL | Valid HTTP(S) URL, rate-limit available | Snapshot and immediate result are returned | Verified |
| UC-02 | Guest/User | Scan email form/RAW | Non-empty body or raw; model ready | C3 decision snapshot persisted | Verified |
| UC-03 | Guest/User | Upload `.eml` | Non-empty ≤5 MB | Raw bytes delivered to C3; only envelope summary retained | Verified |
| UC-04 | Visitor | Register + verify email | Unique email/username; mail transport available for delivery | User becomes active after valid one-time token | Verified |
| UC-05 | User | Password login / logout / refresh | Active account/session | JWT/session established/revoked/restored | Verified |
| UC-06 | Visitor/User | Google sign-in | OAuth configured, allowed origin, provider success | Existing identity resolved or user identity created | Verified (source) |
| UC-07 | Password user | Link Google | Authenticated active session + correct current password | Identity bound only to this user | Verified |
| UC-08 | Password user | Password recovery | Request accepted, mail transport potentially available | Valid token resets password once and revokes relevant sessions | Verified |
| UC-09 | User | Read/delete own history and send feedback | Authentication and ownership | Authorized records changed/read | Verified |
| UC-10 | Admin | Review feedback/audit/global scans and Research Lab | Admin bearer token | Read/update only according to route | Verified |
| UC-11 | Extension user | Auto URL scan | User enables optional permissions | Sanitized URL sent; overlay warning only | Verified (source) |
| UC-12 | Extension user | Gmail scan | Explicit Gmail/API permission, readable Gmail message | Sender/subject/body payload scanned and overlay shown | Verified (source); real Gmail validation limited |

### 2.2 Main exception flows

| Use case | Exception / alternative | Expected implementation behavior |
|---|---|---|
| UC-01/02/03 | Invalid input | 422 from Pydantic/route; sensitive input is not echoed by validation handler. [`main.py:94-105`](phishdetect-backend/app/main.py#L94-L105) |
| UC-01/02/03 | Redis unavailable | Rate limiter returns 503, rather than unconstrained scan. [`rate_limit.py:8-19`](phishdetect-backend/app/api/rate_limit.py#L8-L19) |
| UC-01 | URL cache hit | Stored score/TreeSHAP reused and `DetectionMethod.cache`; model should not run again. [`scan.py:112-132`](phishdetect-backend/app/api/routes/scan.py#L112-L132) |
| UC-01/02 | C3 timeout/unavailable | Backend C3 client maps upstream errors to 503/504; no heuristic fallback. [`c3_service.py`](phishdetect-backend/app/services/c3_service.py) |
| UC-04 | resend/forgot unknown email | Same accepted response to reduce account enumeration. [`auth.py:112-121`](phishdetect-backend/app/api/routes/auth.py#L112-L121), [`:124-139`](phishdetect-backend/app/api/routes/auth.py#L124-L139) |
| UC-05 | Pending/locked/disabled or wrong password | No session; 401/403 according to route. [`auth.py:160-173`](phishdetect-backend/app/api/routes/auth.py#L160-L173) |
| UC-06/07 | OAuth replay/cancel/provider failure | One-time transaction/ticket and redirect to completion error; no provider token in URL to frontend. [`google_auth.py:96-123`](phishdetect-backend/app/api/routes/google_auth.py#L96-L123) |
| UC-11/12 | Optional permission denied/service worker unavailable | Feature remains off or error state shown; browser must reload extension to recover worker faults. [`popup.js`](phishdetect-extension/popup.js) |

### 2.3 PlantUML — Overall use case

```plantuml
@startuml
left to right direction
actor Guest
actor "Registered User" as User
actor Administrator as Admin
actor "Extension User" as ExtUser
actor "Google OAuth Provider" as Google
actor "C3-Phish service" as C3

rectangle "PhishDetect AI" {
  usecase "Scan URL" as UC1
  usecase "Scan Email / RAW / EML" as UC2
  usecase "Register & verify email" as UC3
  usecase "Password login, refresh, logout" as UC4
  usecase "Google sign-in / link" as UC5
  usecase "Password recovery" as UC6
  usecase "History, profile, feedback" as UC7
  usecase "Admin & Research Lab" as UC8
  usecase "Auto URL/Gmail scan\nand warning overlay" as UC9
}
Guest --> UC1
Guest --> UC2
Guest --> UC3
Guest --> UC4
Guest --> UC5
Guest --> UC6
User --> UC1
User --> UC2
User --> UC7
User --> UC5
User --> UC6
Admin --> UC8
ExtUser --> UC9
UC1 --> C3
UC2 --> C3
UC5 --> Google
@enduml
```
### 2.4 PlantUML — Authentication, analysis, administration and extension

```plantuml
@startuml
left to right direction
actor Visitor
actor User
actor Admin
actor Google
rectangle Authentication {
 usecase "Register" as R
 usecase "Verify / resend email" as V
 usecase "Password login" as L
 usecase "Refresh / logout" as O
 usecase "Forgot / reset password" as P
 usecase "Google sign-in" as G
 usecase "Link Google after re-auth" as LG
}
Visitor --> R
Visitor --> L
Visitor --> P
Visitor --> G
User --> O
User --> LG
R .> V : <<include>>
G --> Google
LG --> Google
@enduml
```

```plantuml
@startuml
left to right direction
actor Guest
actor User
actor "C3 service" as C3
rectangle "Analysis" {
 usecase "Standalone URL analysis" as U
 usecase "Email form / RAW analysis" as E
 usecase "EML upload analysis" as M
 usecase "View explainable result" as X
 usecase "Read owned history" as H
 usecase "Submit feedback" as F
}
Guest --> U
Guest --> E
Guest --> M
User --> U
User --> E
User --> M
User --> X
User --> H
User --> F
U --> C3
E --> C3
M --> C3
@enduml
```

```plantuml
@startuml
left to right direction
actor Administrator as Admin
rectangle Administration {
 usecase "View statistics" as S
 usecase "View global scan history/detail" as H
 usecase "Review feedback" as F
 usecase "Read audit logs" as A
 usecase "Read C3 info/results" as R
 usecase "Evaluate/reproduce C3 experiment" as E
}
Admin --> S
Admin --> H
Admin --> F
Admin --> A
Admin --> R
Admin --> E
@enduml
```

```plantuml
@startuml
left to right direction
actor "Browser user" as B
actor Gmail
rectangle "Manifest V3 Extension" {
 usecase "Enable optional permission" as P
 usecase "Auto URL Scan" as U
 usecase "Auto Gmail Scan" as E
 usecase "Show warning overlay" as O
}
B --> P
B --> U
B --> E
Gmail --> E
U .> O : <<include>>
E .> O : <<include>>
@enduml
```

---

## 3. Architecture and detailed design

### 3.1 High-level architecture (Mermaid)

```mermaid
flowchart LR
  Browser[React SPA / browser] -->|HTTPS JSON| API[FastAPI app]
  Extension[Manifest V3 Extension] -->|guest POST + X-Client-Source| API
  API -->|SQLAlchemy async| PG[(PostgreSQL)]
  API -->|atomic rate limit / URL cache| Redis[(Redis)]
  API -->|server-to-server HTTP + X-API-Key| C3[C3 wrapper service]
  C3 -->|loads once| Vendor[ATTT C3 vendor artifacts]
  API --> SMTP[SMTP / Mailpit]
  API --> Google[Google OAuth/OIDC]
  API --> Assets[Read-only C3 research assets]
```

**Communication and responsibility.** React calls `/api/*`; FastAPI owns authorization/persistence. FastAPI calls C3 rather than exposing C3 to normal browser flow. The C3 wrapper imports vendor `webapp.app`, initializes its `Engine` once and copies routes without registering the teacher startup handler twice ([`api_server.py:102-146`](c3-service/api_server.py#L102-L146)).

### 3.2 Component/data-flow design

```mermaid
flowchart TB
  UI[Frontend pages/components] --> Client[Axios/API client]
  Client --> Router[FastAPI routers]
  Router --> Auth[Auth + authorization deps]
  Router --> ScanSvc[Scan / result services]
  Router --> Audit[Audit service]
  ScanSvc --> Cache[Redis cache/rate limit]
  ScanSvc --> C3Client[C3 HTTP client]
  C3Client --> C3API[C3 wrapper]
  C3API --> Engine[ATTT Engine]
  Router --> ORM[SQLAlchemy ORM]
  ORM --> PG[(PostgreSQL)]
  Auth --> SMTP[SMTP]
  Auth --> Google[Google OAuth]
```

### 3.3 Data Flow Diagram — Level 0

```mermaid
flowchart LR
  U[Guest/User/Admin] -->|credentials or scan input| S((PhishDetect AI))
  S -->|result / error / UI data| U
  S <-->|identity authorization| G[Google OAuth]
  S -->|verification/reset email| M[SMTP provider]
  S <-->|inference request/result| C[C3-Phish service]
  S <-->|accounts, sessions, scans, explanations, audit| D[(PostgreSQL)]
  S <-->|cache/rate counters/OAuth tickets| R[(Redis)]
```

### 3.4 Data Flow Diagram — Level 1: URL and email scan

```mermaid
flowchart TB
  A[Input URL / email / .eml] --> V[FastAPI schema/size validation]
  V --> RL[Redis atomic rate limit]
  RL -->|URL| CK{Fingerprint-safe URL cache?}
  CK -->|hit| Result[Persist snapshot + return cached result]
  CK -->|miss| URLC3[C3 URL API /api/v1/scan]
  RL -->|email/raw/eml| EC3[C3 vendor /api/predict or /api/predict-eml]
  URLC3 --> Result
  EC3 --> Result
  Result --> DB[(scan_history + shap_explanations)]
  Result --> UI[Frontend / extension overlay]
```

### 3.5 Deployment diagram (configuration-level)

```plantuml
@startuml
node "Browser" { component "React SPA" }
node "Chrome/Edge" { component "PhishDetect MV3 Extension" }
node "Docker Compose host" {
  node "app" { component "FastAPI + built frontend" }
  node "c3" { component "C3 wrapper"; component "ATTT vendor mounted read-only" }
  database "postgres" as PG
  node "redis" as RD
  node "mailpit (local/test)" as MP
  node "pgweb (loopback)" as PW
}
cloud "Google OAuth" as GO
cloud "SMTP provider" as SMTP
Browser --> app : HTTPS/HTTP
"PhishDetect MV3 Extension" --> app : API requests
app --> PG
app --> RD
app --> c3
app --> SMTP
app --> GO
app --> MP : local/test configuration
@enduml
```

`compose.yaml` declares `postgres`, `pgweb`, `redis`, `mailpit`, `c3`, `app` and named local volumes ([`compose.yaml:1-133`](compose.yaml#L1-L133)). `compose.auth-test.yaml` declares distinct test PostgreSQL/Redis/Mailpit ports and volumes ([`compose.auth-test.yaml:3-34`](compose.auth-test.yaml#L3-L34)). This verifies configuration, not that any production VPS is healthy today.

### 3.6 Error handling boundary

| Boundary | Implemented behavior | Source |
|---|---|---|
| Invalid FastAPI body | 422 sanitized validation details; password/email body not echoed. | [`main.py:94-105`](phishdetect-backend/app/main.py#L94-L105) |
| DB errors | 503 `Database is temporarily unavailable`. | [`main.py:108-114`](phishdetect-backend/app/main.py#L108-L114) |
| Redis rate-limit unavailable | Fail closed with 503 and retry hint. | [`rate_limit.py:8-19`](phishdetect-backend/app/api/rate_limit.py#L8-L19) |
| C3 URL queue busy / timeout | 503 / 504, bounded one worker. | [`api_server.py:55-99`](c3-service/api_server.py#L55-L99) |
| C3 missing/invalid contract | C3 client raises upstream/service error; no mock/heuristic success result. | [`c3_service.py`](phishdetect-backend/app/services/c3_service.py) |
| OAuth provider failure | 303 to frontend completion page with error code; state/ticket consumed. | [`google_auth.py:96-123`](phishdetect-backend/app/api/routes/google_auth.py#L96-L123) |

---

## 4. Database design and finalization

### 4.1 Technology and migration chain

- **Technology:** PostgreSQL accessed by SQLAlchemy Async ORM/`asyncpg` ([`database.py:1-25`](phishdetect-backend/app/core/database.py#L1-L25)).
- **Versioned auth chain:** `20261103_01` → `20261103_02` → `20261105_03` ([`20261103_01_email_verification.py:10-26`](phishdetect-backend/alembic/versions/20261103_01_email_verification.py#L10-L26), [`20261103_02_google_identity.py:6-26`](phishdetect-backend/alembic/versions/20261103_02_google_identity.py#L6-L26), [`20261105_03_password_reset.py:7-24`](phishdetect-backend/alembic/versions/20261105_03_password_reset.py#L7-L24)).
- **Important technical debt:** startup `init_db()` still calls `Base.metadata.create_all()` and additive DDL ([`database.py:28-63`](phishdetect-backend/app/core/database.py#L28-L63)); production schema evolution should be controlled through reviewed Alembic upgrades, not assumed from `create_all()`.
- C3 training/test datasets and vendor model artifacts are **not** application database tables.

### 4.2 Data dictionary (actual ORM tables)

| Table | Primary key / columns | Relationships, constraints and lifecycle |
|---|---|---|
| `users` | `id UUID`; `email varchar(255)`; `username varchar(50)`; nullable `password_hash`; enum `role`, `status`; verification fields; timestamps. | Unique `lower(email)`/`lower(username)` indexes. A Google-only user may have null password hash. Parent of sessions/identities/tokens/scans. [`user.py:12-39`](phishdetect-backend/app/models/user.py#L12-L39) |
| `auth_sessions` | `id UUID`; `user_id UUID`; unique `refresh_token_hash varchar(64)`; expiry/revocation/timestamps. | FK → users, `CASCADE`; raw refresh token not stored. [`user.py:41-51`](phishdetect-backend/app/models/user.py#L41-L51) |
| `auth_identities` | `id UUID`; `user_id`; provider, provider subject/email snapshot, timestamps. | FK → users `CASCADE`; unique `(provider, provider_subject)` and `(user_id, provider)`. [`auth_identity.py:11-23`](phishdetect-backend/app/models/auth_identity.py#L11-L23) |
| `email_verification_tokens` | `id UUID`; `user_id`; unique SHA-256 `token_hash`; expiry/used/revoked/created. | FK → users `CASCADE`; index user; one-time credential. [`email_verification.py:12-25`](phishdetect-backend/app/models/email_verification.py#L12-L25) |
| `password_reset_tokens` | Same one-time credential pattern as verification token. | FK → users `CASCADE`, unique hash, user index. [`password_reset.py:12-25`](phishdetect-backend/app/models/password_reset.py#L12-L25) |
| `scan_history` | `id UUID`; nullable `user_id`; scan/source/result/risk/detection enums; input text/hash; score numeric; client IP; model version/latency/time. | User deletion sets `user_id` null, preserving operational scan evidence. Score and latency checks; history indexes. Input may be sensitive—model notes encryption at rest is a production consideration. [`scan.py:12-42`](phishdetect-backend/app/models/scan.py#L12-L42) |
| `shap_explanations` | `scan_id UUID` (PK); status, explainer, JSONB data/error/timestamps. | PK is also FK scan_history `CASCADE`; at most one snapshot per scan. [`shap.py:12-28`](phishdetect-backend/app/models/shap.py#L12-L28) |
| `user_feedbacks` | `id UUID`; scan/user/reviewer FKs; type/comment/status/resolution/timestamps. | scan/user `CASCADE`, reviewer `SET NULL`; status indexes. [`feedback.py:12-40`](phishdetect-backend/app/models/feedback.py#L12-L40) |
| `audit_logs` | BigInteger identity; nullable actor; action/resource/outcome/client IP/request id/JSONB metadata/time. | User FK `SET NULL`; created-at index. [`audit.py:11-32`](phishdetect-backend/app/models/audit.py#L11-L32) |
| `threat_feed_sync_runs` | UUID, source/status enums, counts, normalization version/error/times. | Tracks independent feed synchronization. [`threat.py:12-24`](phishdetect-backend/app/models/threat.py#L12-L24) |
| `threat_indicators` | UUID, sync-run/source/url/hash/version/external id/active and times. | FK run `CASCADE`; unique `(source,url_hash)` and active partial index. Not called by URL scan endpoint. [`threat.py:26-50`](phishdetect-backend/app/models/threat.py#L26-L50) |

### 4.3 Mermaid ERD

```mermaid
erDiagram
  USERS ||--o{ AUTH_SESSIONS : owns
  USERS ||--o{ AUTH_IDENTITIES : links
  USERS ||--o{ EMAIL_VERIFICATION_TOKENS : receives
  USERS ||--o{ PASSWORD_RESET_TOKENS : receives
  USERS o|--o{ SCAN_HISTORY : owns_or_guest
  SCAN_HISTORY ||--|| SHAP_EXPLANATIONS : snapshot
  USERS ||--o{ USER_FEEDBACKS : submits
  SCAN_HISTORY ||--o{ USER_FEEDBACKS : concerns
  USERS o|--o{ AUDIT_LOGS : acts
  THREAT_FEED_SYNC_RUNS ||--o{ THREAT_INDICATORS : imports

  USERS { uuid id PK; string email; string username; string password_hash_nullable; enum role; enum status }
  AUTH_SESSIONS { uuid id PK; uuid user_id FK; string refresh_token_hash; datetime expires_at; datetime revoked_at }
  AUTH_IDENTITIES { uuid id PK; uuid user_id FK; string provider; string provider_subject }
  EMAIL_VERIFICATION_TOKENS { uuid id PK; uuid user_id FK; string token_hash; datetime expires_at; datetime used_at }
  PASSWORD_RESET_TOKENS { uuid id PK; uuid user_id FK; string token_hash; datetime expires_at; datetime used_at }
  SCAN_HISTORY { uuid id PK; uuid user_id FK; enum scan_type; enum source; numeric confidence_score; enum result_label }
  SHAP_EXPLANATIONS { uuid scan_id PK_FK; enum status; json explanation_data }
  USER_FEEDBACKS { uuid id PK; uuid scan_id FK; uuid user_id FK; enum status }
  AUDIT_LOGS { bigint id PK; uuid actor_user_id FK; string action; string outcome }
  THREAT_FEED_SYNC_RUNS { uuid id PK; enum source; enum status }
  THREAT_INDICATORS { uuid id PK; uuid sync_run_id FK; string url_hash }
```

---

## 5. Backend and REST API implementation

### 5.1 Backend structure

| Layer | Main location | Role |
|---|---|---|
| Application/lifecycle | `app/main.py` | FastAPI, CORS, exception handlers, routers, DB initialization, feed scheduler, static SPA fallback. |
| Routing | `app/api/routes/*.py` | HTTP contract and authorization dependencies. |
| Dependency/auth | `app/api/deps.py`, `app/api/rate_limit.py` | Bearer parsing, optional/current user, admin guard, client IP and rate limit. |
| Service layer | `app/services/*.py` | C3 client, cache, sessions, token/email/OAuth/audit/feedback logic. |
| Data layer | `app/models/*.py`, `app/schemas/*.py`, `alembic/versions` | ORM, validation/response schemas and schema changes. |

### 5.2 Registered API inventory

All paths below are registered in source. Response field names should be taken from the cited Pydantic schema; requests requiring a bearer token use the API’s HTTP bearer dependency. `—` means no body beyond path/query/file documented by route.

| ID | Method/path | Auth/role | Purpose / request | Response / key statuses | Source |
|---|---|---|---|---|---|
| API-01 | GET `/health` | Public | DB `SELECT 1` + Redis ping health. | `{status:ok}` / 503 | [`main.py:134-142`](phishdetect-backend/app/main.py#L134-L142) |
| API-02 | POST `/api/auth/register` | Public + auth rate limits | `RegisterRequest`: email, username, password, confirm. | `RegistrationOut`; 201, 409, 422, 503 | [`auth.py:61-102`](phishdetect-backend/app/api/routes/auth.py#L61-L102) |
| API-03 | POST `/api/auth/verify-email` | Public | one-time token. | message; 200/4xx | [`auth.py:105-109`](phishdetect-backend/app/api/routes/auth.py#L105-L109) |
| API-04 | POST `/api/auth/resend-verification` | Public | normalized email. | generic message; 202 | [`auth.py:112-121`](phishdetect-backend/app/api/routes/auth.py#L112-L121) |
| API-05 | POST `/api/auth/forgot-password` | Public | normalized email. | enumeration-resistant message; 202 | [`auth.py:124-139`](phishdetect-backend/app/api/routes/auth.py#L124-L139) |
| API-06 | POST `/api/auth/reset-password` | Public | token, new/confirm password. | empty 204; validation/error otherwise | [`auth.py:142-157`](phishdetect-backend/app/api/routes/auth.py#L142-L157) |
| API-07 | POST `/api/auth/login` | Public | email/password. | `TokenResponse`; 401/403 on invalid/inactive | [`auth.py:160-173`](phishdetect-backend/app/api/routes/auth.py#L160-L173) |
| API-08 | POST `/api/auth/refresh` | Refresh token body | renew access token from active session. | `TokenResponse`; 401 | [`auth.py:176-201`](phishdetect-backend/app/api/routes/auth.py#L176-L201) |
| API-09 | POST `/api/auth/logout` | Authenticated | refresh token matching current user session. | 204 | [`auth.py:204-223`](phishdetect-backend/app/api/routes/auth.py#L204-L223) |
| API-10 | GET `/api/auth/me` | Authenticated | current user. | `UserOut`; 401 | [`auth.py:226-228`](phishdetect-backend/app/api/routes/auth.py#L226-L228) |
| API-11 | PUT `/api/auth/change-password` | Authenticated password user | current/new password and optional keep session token. | 204; revokes other sessions | [`auth.py:231-258`](phishdetect-backend/app/api/routes/auth.py#L231-L258) |
| API-12 | GET `/api/auth/google/status` | Public | OAuth availability only. | `{enabled}` | [`google_auth.py:48-50`](phishdetect-backend/app/api/routes/google_auth.py#L48-L50) |
| API-13 | POST `/api/auth/google/start` | allowed origin | next `"/"` or `"/profile"`. | authorization URL + HttpOnly flow cookie | [`google_auth.py:65-70`](phishdetect-backend/app/api/routes/google_auth.py#L65-L70) |
| API-14 | POST `/api/auth/google/link/start` | Authenticated password user | current password. | authorization URL; re-auth required | [`google_auth.py:73-85`](phishdetect-backend/app/api/routes/google_auth.py#L73-L85) |
| API-15 | GET `/api/auth/google/linked` | Authenticated | link status. | linked/has_password/enabled | [`google_auth.py:88-93`](phishdetect-backend/app/api/routes/google_auth.py#L88-L93) |
| API-16 | GET `/api/auth/google/callback` | Google callback | state/code/cookie transaction. | 303 completion redirect / error redirect | [`google_auth.py:96-123`](phishdetect-backend/app/api/routes/google_auth.py#L96-L123) |
| API-17 | POST `/api/auth/google/complete` | origin + temporary cookies | consume one-time completion ticket. | login token or link confirmation | [`google_auth.py:126-146`](phishdetect-backend/app/api/routes/google_auth.py#L126-L146) |
| API-18 | GET `/api/url-engine` | Public | URL model connection status. | provider/status metadata | [`scan.py:35-37`](phishdetect-backend/app/api/routes/scan.py#L35-L37) |
| API-19 | GET `/api/email-engine` | Public | email engine connection status. | provider/status metadata | [`scan.py:39-40`](phishdetect-backend/app/api/routes/scan.py#L39-L40) |
| API-20 | POST `/api/check-url` | Guest or user, rate limit | `URLScanRequest`. | `ScanResultOut`; 422/429/503/504 | [`scan.py:101-161`](phishdetect-backend/app/api/routes/scan.py#L101-L161) |
| API-21 | POST `/api/v1/scan` | Guest or user, rate limit | URL; extension-compatible compact contract. | url/is_phishing/risk_score/details; guest extension token | [`scan.py:164-213`](phishdetect-backend/app/api/routes/scan.py#L164-L213) |
| API-22 | POST `/api/guest-scan/view` | token + rate limit | guest share token. | redacted `GuestScanViewOut`; 404 expired/invalid | [`scan.py:215-242`](phishdetect-backend/app/api/routes/scan.py#L215-L242) |
| API-23 | POST `/api/check-email` | Guest/user, rate limit | form/RAW `EmailScanRequest`. | `ScanResultOut` | [`scan.py:244-297`](phishdetect-backend/app/api/routes/scan.py#L244-L297) |
| API-24 | POST `/api/check-email-eml` | Guest/user, rate limit | multipart `.eml`, optional model. | `ScanResultOut`; 413/422 | [`scan.py:299-331`](phishdetect-backend/app/api/routes/scan.py#L299-L331) |
| API-25 | GET `/api/scan/{scan_id}` | Owner/admin | persisted scan and result snapshot. | `ScanResultOut`; 403/404 | [`scan.py:333-361`](phishdetect-backend/app/api/routes/scan.py#L333-L361) |
| API-26 | GET `/api/explain/{scan_id}` | Owner/admin | persisted explanation. | `ShapExplanationOut`; 403/404 | [`scan.py:363-380`](phishdetect-backend/app/api/routes/scan.py#L363-L380) |
| API-27 | GET `/api/history` | User | pagination/filter history. | `ScanHistoryPage` | [`history.py:38-90`](phishdetect-backend/app/api/routes/history.py#L38-L90) |
| API-28 | DELETE `/api/history/{scan_id}` | Owner | delete a scan. | 204 | [`history.py:92-109`](phishdetect-backend/app/api/routes/history.py#L92-L109) |
| API-29 | POST `/api/history/bulk-delete` | User | 1–200 scan IDs. | 204 | [`history.py:111-...`](phishdetect-backend/app/api/routes/history.py#L111) |
| API-30 | POST `/api/feedback`; GET `/api/feedback/mine` | User | create/list own feedback. | `FeedbackOut` / list | [`feedback.py:20-72`](phishdetect-backend/app/api/routes/feedback.py#L20-L72) |
| API-31 | GET/PUT `/api/feedback/admin[/ {id}]` | Admin | list/review feedback. | list/`FeedbackOut` | [`feedback.py:74-...`](phishdetect-backend/app/api/routes/feedback.py#L74) |
| API-32 | GET `/api/admin/stats`, `/scan-history`, `/scan-history/{id}`, `/audit-logs` | Admin | administration read operations. | admin schemas/list | [`admin.py`](phishdetect-backend/app/api/routes/admin.py) |
| API-33 | GET `/api/admin/c3/info`; POST `/evaluate`; GET `/reproduce` | Admin | C3 research operations; evaluate accepts bounded CSV. | C3 schemas; rate limited where declared | [`research.py:1-78`](phishdetect-backend/app/api/routes/research.py#L1-L78) |
| API-34 | GET `/api/admin/c3/published-results`, `/published-files/{asset_id}` | Admin | verified, allowlisted research assets. | asset JSON/file; checksum failure 503 | [`published_results.py:47-73`](phishdetect-backend/app/api/routes/published_results.py#L47-L73) |

### 5.3 Security observations requiring final deployment review

- `Settings` supplies insecure development defaults for DB/JWT fields; production must inject strong values rather than rely on defaults ([`config.py:13-25`](phishdetect-backend/app/core/config.py#L13-L25)).
- Never commit a populated root `.env`. Examples may be committed only if secret-free.
- Production Compose/secret and reverse-proxy review is **Not Verified** in this audit. Any known credential previously embedded in source/compose must be rotated before release; this document intentionally does not reproduce it.

---

## 6. Frontend implementation

### 6.1 Technology, route protection and UI inventory

- React + TypeScript + Vite; React Router `BrowserRouter`, context authentication, lazy admin page. [`App.tsx:1-35`](phishdetect-frontend/src/App.tsx#L1-L35), [`phishdetect-frontend/package.json`](phishdetect-frontend/package.json).
- Public: login, register, email verification/pending, Google complete, forgot/reset password, shared guest scan.
- App layout allows guest dashboard/URL/email/extension pages; history/reports/profile/scan detail use `ProtectedRoute`; admin uses `AdminRoute`. [`App.tsx:37-100`](phishdetect-frontend/src/App.tsx#L37-L100).

| UI/page | Route / implementation | State |
|---|---|---|
| Dashboard/overview | `/`, `DashboardPage.tsx` | Verified (source) |
| URL scanner/result | `/url-scan`, `UrlScanPage.tsx`, shared result components | Verified (source) |
| Email scanner/form/raw/EML result | `/email-scan`, `EmailScanPage.tsx` | Verified (source) |
| Login/register | `/login`, `/register` | Verified (source) |
| Verification/pending | `/verify-email`, `/verification-pending` | Verified (source) |
| Google completion | `/auth/google/complete` | Verified (source) |
| Forgot/reset password | `/forgot-password`, `/reset-password` | Verified (source) |
| History/report/detail | `/history`, `/reports`, `/scan/:id`, `/shared-scan` | Verified (source) |
| Profile | `/profile` | Verified (source) |
| Extension landing/download instructions | `/extension`, `ExtensionPage.tsx` | Verified (source); Drive public access needs manual test |
| Admin + Model Lab | `/admin`, `AdminPage.tsx`, `ModelLab.tsx` | Verified (source) |

### 6.2 Result presentation rules

- The frontend must present URL score as model output—not proof that a destination is reachable/safe, and not calibrated phishing probability. This meaning originates from C3 wrapper note, not a frontend estimate.
- Email output can display zone, stage scores, channel explanations, header/URL availability and conformal flags when C3 returns them. Backend records the decision snapshot once; opening history does not rerun today’s model ([`scan.py:263-297`](phishdetect-backend/app/api/routes/scan.py#L263-L297)).
- UI screenshots in old reports are historical evidence. Any final thesis screenshot must be recaptured after final commit and labelled with environment/date.

---

## 7. C3-Phish inference integration

### 7.1 URL-only path

```plantuml
@startuml
actor User
participant "React/Extension" as UI
participant "FastAPI /api/check-url\nor /api/v1/scan" as API
participant Redis
participant "C3 wrapper" as C3
participant "ATTT Engine / XGBoost URL channel" as Engine
database PostgreSQL as DB
User -> UI : submit URL
UI -> API : validated JSON URL
API -> Redis : atomic rate limit
API -> Redis : cache lookup by URL/fingerprint
alt cache hit
  Redis --> API : stored score + TreeSHAP
else cache miss
  API -> C3 : POST /api/v1/scan + API key
  C3 -> Engine : records_to_data + predict_proba + TreeSHAP
  Engine --> C3 : score, factors
  C3 --> API : URL prediction + inference fingerprint
  API -> Redis : cache result scoped by fingerprint
end
API -> DB : scan_history + shap_explanations snapshot
API --> UI : result
@enduml
```

`PredictorService` obtains `engine.models["c3"]["m"].fU.m`, builds a synthetic record with `extra_urls`, calls vendor `records_to_data`, `predict_proba`, and XGBoost `pred_contribs` under the teacher lock ([`predictor_service.py:94-158`](c3-service/predictor_service.py#L94-L158)). It does **not** make an HTTP/DNS request to the scanned URL.

### 7.2 Email cascade path

```plantuml
@startuml
actor User
participant "Web/Extension" as UI
participant "FastAPI /api/check-email" as API
participant "C3 client" as Client
participant "ATTT webapp.app" as Webapp
participant "Engine.predict" as Engine
database PostgreSQL as DB
User -> UI : form, RAW or .eml
UI -> API : JSON/multipart
API -> Client : /api/predict or /api/predict-eml
Client -> Webapp : authenticated request
Webapp -> Engine : parse/feature extraction/cascade
Engine --> Webapp : zone, p1, p2, flags, explanation
Webapp --> Client : C3 result
Client --> API : checked response
API -> DB : decision/explanation snapshot
API --> UI : safe/suspicious/malicious
@enduml
```

The backend chooses `/api/predict-eml` for bytes and `/api/predict` for form/RAW ([`c3_service.py:142-157`](phishdetect-backend/app/services/c3_service.py#L142-L157)). The original vendor implementation is expected under `c3-service/vendor/webapp/` and `vendor/c3phish/`; its artifacts must remain read-only. C3 wrapper health explicitly names ATTT `webapp.engine.Engine` ([`api_server.py:176-185`](c3-service/api_server.py#L176-L185)).

### 7.3 Decision semantics — mandatory wording

| Item | Correct statement |
|---|---|
| Standalone URL | Application exposes C3’s URL/XGBoost **channel**, not a separately validated Internet website classifier. Score is uncalibrated model output; application threshold is `0.5`. |
| Email C3 cascade | C3 returns `zone` 0/1/2, stage 1/2 score and conformal flags where available. Backend maps zones to `safe/suspicious/malicious` and `low/medium/high` ([`scan.py:263-297`](phishdetect-backend/app/api/routes/scan.py#L263-L297)). |
| Tier 2 | Stage/tier 2 is run or skipped by vendor cascade decision; portal displays returned metadata and must not claim it independently recomputes conformal logic. |
| TreeSHAP | URL `top_factors` are contribution in URL learner log-odds; they are not causal proof or probability components. [`predictor_service.py:142-154`](c3-service/predictor_service.py#L142-L154). |
| Fallback | No evidence of production heuristic/mock prediction fallback in backend C3 client or URL wrapper. Failures return explicit error. |
| Cache | URL only has Redis inference cache; email is persisted as history snapshot but not inference cache in the shown route. Historical reports should not call scan-history a live model cache. |

### 7.4 C3 status/evidence

`test-results/c3-zip-recheck-2026-10-29/live-reference.json` and `test-results/e2e-2026-10-30-a2531bfb/REPORT.md` are **historical runtime evidence** that, on 30/10/2026, specific fixtures matched supplied C3 reference values and vendor hash checks. They are not a fresh runtime execution on `b9b4825`. Vendor artifact availability/hash should be rechecked before final demo with `c3-service/validate_runtime.py` in an isolated permitted environment.

---

## 8. Browser Extension integration

### 8.1 Implemented boundary

| Item | Evidence | Status |
|---|---|---|
| Manifest V3/version | `manifest_version:3`, version `1.2.3`; `activeTab`, `storage`, optional tabs/webNavigation/scripting and optional hosts. | Verified ([`manifest.json:2-12`](phishdetect-extension/manifest.json#L2-L12)) |
| Popup | `popup.html`, `popup.css`, `popup.js`; shows toggles, manual URL input and connection settings. | Verified (source) |
| Auto URL scan | `webNavigation` events → injected `page-guard.js` → service worker request. | Verified (source) |
| Auto Gmail scan | Explicit opt-in/injected `gmail-content.js`; MutationObserver debounces open-message extraction. | Verified (source) |
| Backend contract | URL POST `/api/v1/scan`, email POST `/api/check-email`, header `X-Client-Source: extension`. | Verified ([`lib.mjs:110-154`](phishdetect-extension/lib.mjs#L110-L154)) |
| Warning action | Overlays/badges warn; source has no browser blocking/navigation cancellation policy. | Verified (source) |
| Privacy | Automatic URL strips query/fragment; Gmail collects readable sender/subject/body, no original MIME headers/attachments. | Verified ([`README.md:45-50`](phishdetect-extension/README.md#L45-L50)) |
| Public VPS release | Tracked extension README says localhost-only. A separate release folder cannot be claimed equivalent without a separate version/hash/runtime audit. | Partially Verified |

### 8.2 Extension workflow activity diagram

```plantuml
@startuml
start
if (Auto feature + optional permission enabled?) then (yes)
  if (Gmail tab?) then (yes)
    :Content script extracts readable email fields;
    :Debounce DOM changes and identify open message;
    :Send message to service worker;
    :POST /api/check-email;
  else (no)
    :Navigation event;
    :Remove URL query/fragment for privacy;
    :POST /api/v1/scan;
  endif
  if (response current for tab/message?) then (yes)
    :Store redacted session state;
    :Render warning/result overlay;
  else (no)
    :Discard stale response;
  endif
else (no)
  :Do not scan;
endif
stop
@enduml
```

### 8.3 Evidence and limitations

- Historical isolated Chromium report: `test-results/extension-runtime-2026-10-30/REPORT.md` documents 14/14 checks with extension version 1.2.3, including fixture Gmail race states and URL privacy. **It explicitly says Gmail/API were fixture/loopback, not a real Gmail account or production C3 E2E test.**
- Later production release testing must be attached separately with the exact release zip/hash, Extension ID, Chrome version, API origin, and DevTools Network proof. Do not replace it by a mocked test claim.
- Badge scope is URL tab state in service worker; Gmail result is content overlay/session state. Thesis wording must not promise a Gmail badge unless verified for the exact release implementation.

---

## 9. Result visualization, administration and Research Lab

| Concern | Evidence / correct scope |
|---|---|
| Risk/score/result display | `ScanResultOut` persists label, score, risk, method, model version and processing time ([`schemas/scan.py:71-90`](phishdetect-backend/app/schemas/scan.py#L71-L90)). |
| URL explanation | TreeSHAP factors/base values are captured on miss and preserved/reused on cache hit ([`scan.py:112-149`](phishdetect-backend/app/api/routes/scan.py#L112-L149)). |
| Email explanation | C3 result/summary stored JSONB; extension receives only selected explanation fields for guest source ([`scan.py:263-297`](phishdetect-backend/app/api/routes/scan.py#L263-L297)). |
| History | Reopening a stored scan reads snapshot, rather than re-running C3 ([`scan.py:333-380`](phishdetect-backend/app/api/routes/scan.py#L333-L380)). |
| Feedback/audit | User feedback, admin review and audit logs are persisted ORM entities/routes. |
| Research Lab | Admin-only `/api/admin/c3`. Published results verify allowlisted supplied files against a manifest and explicitly return `rerun_on_this_machine: false`; they are not live model evaluations. [`published_results.py:1-73`](phishdetect-backend/app/api/routes/published_results.py#L1-L73). |

---

## 10. Sequence diagrams

### 10.1 Registration and verification

```plantuml
@startuml
actor Visitor
participant Frontend
participant "POST /api/auth/register" as API
database PostgreSQL as DB
participant SMTP
Visitor -> Frontend : enter registration form
Frontend -> API : email, username, password, confirm
API -> DB : unique checks + user pending + hashed token
API -> SMTP : send verification link (background/service)
API --> Frontend : 201 RegistrationOut (delivery status/cooldown)
Visitor -> Frontend : open verification page, submit fragment token
Frontend -> API : POST verify-email
API -> DB : atomically consume valid token, activate user
API --> Frontend : success message
@enduml
```

### 10.2 Password login and Google login

```plantuml
@startuml
actor User
participant Frontend
participant "FastAPI auth" as API
database PostgreSQL as DB
User -> Frontend : email/password
Frontend -> API : POST /api/auth/login
API -> DB : user + bcrypt validation + active status
API --> Frontend : access/refresh token response
== Google ==
Frontend -> API : POST /api/auth/google/start
API --> Frontend : authorization_url + HttpOnly transaction cookie
Frontend -> "Google" : redirect
"Google" -> API : callback state/code
API -> DB : resolve identity / create allowed user
API --> Frontend : 303 /auth/google/complete + ticket cookie
Frontend -> API : POST complete
API --> Frontend : token response or link confirmation
@enduml
```

### 10.3 Password recovery

```plantuml
@startuml
actor Visitor
participant Frontend
participant API
database DB
participant SMTP
Visitor -> Frontend : request recovery
Frontend -> API : POST forgot-password
API --> Frontend : generic 202 response
API -> DB : if password user, issue hashed one-time token
API -> SMTP : send reset link
Visitor -> Frontend : submit fragment token + new password
Frontend -> API : POST reset-password
API -> DB : consume token, change bcrypt hash, revoke sessions
API --> Frontend : 204
@enduml
```

### 10.4 Email/EML and AI failure handling

```plantuml
@startuml
actor User
participant API
participant C3
database DB
User -> API : POST check-email or check-email-eml
API -> API : validate body/RAW/file size + rate limit
API -> C3 : predict / predict-eml
alt C3 responds valid decision
 C3 --> API : score, zone, stage/flags/explanation
 API -> DB : result and explanation snapshot
 API --> User : 200 ScanResultOut
else timeout/unavailable/contract error
 C3 --> API : failure
 API --> User : explicit 503/504/502; no heuristic verdict
end
@enduml
```

### 10.5 Feedback and extension sequences

```plantuml
@startuml
actor User
participant Frontend
participant API
database DB
User -> Frontend : submit correction feedback
Frontend -> API : POST /api/feedback (bearer)
API -> DB : verify ownership, persist feedback
API --> Frontend : 201 FeedbackOut
actor Admin
Admin -> API : PUT /api/feedback/admin/{id}
API -> DB : persist reviewed status/note + audit
API --> Admin : updated FeedbackOut
@enduml
```

```plantuml
@startuml
actor "Extension user" as U
participant "Content script" as CS
participant "Service worker" as SW
participant API
U -> CS : open Gmail message / navigate page
CS -> SW : scan payload/message
SW -> API : POST extension scan
alt current response
 API --> SW : result
 SW -> CS : current state/result
 CS -> U : overlay warning
else stale/failed response
 SW -> CS : error/current-state only
 CS -> U : no false safe conclusion
end
@enduml
```

---

## 11. Testing and quality assurance evidence

### 11.1 Test assets discovered

| Category | Location | What it demonstrates | Runtime status in this audit |
|---|---|---|---|
| C3 wrapper unit | `c3-service/tests/test_api_server.py`, `test_predictor_service.py` | API shape, validation, fingerprint/URL wrapper behavior without necessarily loading large artifact. | Not Executed today |
| Backend unit/regression | `phishdetect-backend/tests/test_*.py` | auth, OAuth, verification, reset, cache/C3 contracts, history/feed/audit. | Not Executed today; some may need DB/Redis/mock configuration |
| Backend integration/audit | `audit_*.py`, `integration_*.py` | some explicitly need DB/Redis/model/Mailpit or mutate isolated test data. | Not Executed today |
| Frontend Playwright | `phishdetect-frontend/tests/*.spec.ts` | UI mock/regression/auth/scan/result route tests. Config starts isolated Vite mock server unless external base URL is set. [`playwright.config.ts:5-22`](phishdetect-frontend/playwright.config.ts#L5-L22) | Not Executed today |
| Extension node/browser | `phishdetect-extension/tests/*` | utility/worker tests and Chromium fixture smoke tests. Commands documented in README. [`README.md:52-69`](phishdetect-extension/README.md#L52-L69) | Not Executed today |

### 11.2 Historical runtime evidence (do not claim as current execution)

| Evidence | Date / environment stated in report | Actual result recorded | Limitation |
|---|---|---|---|
| `test-results/e2e-2026-10-30-a2531bfb/REPORT.md` | 30/10/2026, Chrome headless, local `18000`, six website scans + C3 comparison | Six HTTP 200 flows; selected URL cache MISS/HIT, email form/RAW/EML results matched recorded reference. | Historical local stack/build only; not an accuracy evaluation of phishing websites and not a current-commit test. |
| `test-results/extension-runtime-2026-10-30/REPORT.md` | 30/10/2026 Chromium 153, extension 1.2.3, fixture Gmail/API | 14/14 fixture checks recorded. | Not real Gmail account or production backend/C3 E2E. |
| `test-results/c3-zip-recheck-2026-10-29/live-reference.json` | 29/10/2026 model/reference verification | C3 vendor/artifact/reference and selected explanation comparisons recorded. | Requires fresh artifact hash/runtime validation before final defense. |
| `test-results/git-publish-preflight-2026-11-01/` | 01/11/2026 pre-publish | Stores preflight summary/backend test output. | Not evidence for code committed after that date. |

### 11.3 Test case matrix for Phase 7

| TC ID | FR | Category | Preconditions / steps | Expected result | Actual evidence / status |
|---|---|---|---|---|---|
| TC-01 | FR-01 | Integration | Submit valid URL twice in isolated stack. | First model/cache miss, later compatible cache hit, same stored decision. | Historical PASS in E2E report; Not Executed today. |
| TC-02 | FR-01 | Negative | Invalid URL, malformed port/credentials/backslash. | 422 and no URL fetch. | Unit source exists; Not Executed today. |
| TC-03 | FR-02 | E2E | Submit fixture email form through web. | C3 result/zone/explanation snapshot shown. | Historical PASS for selected fixture only. |
| TC-04 | FR-03 | Integration | Same fixture RAW and `.eml`. | File bytes preserve MIME; differences explained by input forms. | Historical PASS for selected fixture only. |
| TC-05 | FR-04 | Integration | Register → Mailpit link → verify → login on isolated auth DB. | Pending becomes active; one-time token consumed. | Implemented tests exist; current execution Not Executed. |
| TC-06 | FR-05 | Security | Password login, refresh, logout across two tabs. | Valid session only; logout revokes intended session. | Tests exist; current execution Not Executed. |
| TC-07 | FR-06 | Security | Forgot/reset with Mailpit isolated fixture. | Generic request response; expired/used token rejected; sessions revoked. | Tests exist; current execution Not Executed. |
| TC-08 | FR-07/08 | OAuth | Mock and then real local provider flow. | No auto-link on email; link requires password re-auth. | Source and mock tests exist; real provider only partially evidenced historically. |
| TC-09 | FR-09/10 | Authorization | Request another user’s scan/history/feedback. | 403/404 as route contract; admin allowed where defined. | Tests exist; current execution Not Executed. |
| TC-10 | FR-11 | Consistency | Compare C3 reference, C3 API, backend and web exact fixture. | Score/zone/metadata match except documented normalization. | Historical PASS selected fixtures. |
| TC-11 | FR-14 | Integrity | Request published C3 asset after hash alteration in isolated copy. | Asset unavailable/503; no arbitrary file path. | Source check; Not Executed today. |
| TC-12 | FR-15 | Browser extension | Gmail A→B→A, idle page, permission deny, API outage/recovery. | No stale result/error overwrite, no unwanted loop, warning only. | Fixture historical evidence; real Chrome/Gmail release must be executed/recorded separately. |

### 11.4 Test commands (only when approved for an isolated environment)

```powershell
# C3 wrapper unit tests (does not intend to change model/data)
Set-Location c3-service
python -m unittest discover -s tests -q

# Frontend build and isolated Playwright mock/regression
Set-Location ..\phishdetect-frontend
npm ci
npm run build
npm run test:e2e

# Extension source tests
Set-Location ..
node --test phishdetect-extension/tests/lib.test.mjs phishdetect-extension/tests/service-worker.test.mjs
node phishdetect-extension/tests/page-guard.browser.mjs
```

Backend/integration audit scripts may create test records, cache keys, Mailpit messages or require a real C3 artifact. Run only against `compose.auth-test.yaml`/isolated DB after an operator confirms target volumes and environment. Never point them at production simply to obtain a green report.

### 11.5 Audit execution on 02/12/2026

The following commands were executed after the source-only audit. None sent a scan request, migrated a database, restarted Docker, called a public C3 endpoint, or sent email.

| Command | Environment | Result | Interpretation |
|---|---|---|---|
| `git diff --check` | root worktree | **PASS** | No whitespace error in the newly created evidence document. |
| `python -m unittest discover -s tests -q` | `c3-service/` | **PASS: 16 tests, 1.130s** | Wrapper unit tests passed. This does not prove a full model artifact inference run. |
| `node --test phishdetect-extension/tests/lib.test.mjs phishdetect-extension/tests/service-worker.test.mjs` | root worktree | **PASS: 27 tests, 0 fail, 0 skipped, 3.50s** | Extension pure/worker contract regression tests passed. Node emitted a non-fatal `MODULE_TYPELESS_PACKAGE_JSON` warning because extension JS is parsed as ESM without a nearest `package.json` declaring module type. |
| `npm run build` | `phishdetect-frontend/` | **PASS: TypeScript + Vite build, 13.96s** | Bundle built successfully, but see dependency-runtime discrepancy below. |
| Playwright/frontend auth/backend integration tests | — | **NOT EXECUTED** | Avoided because the present task did not authorize an isolated dependency refresh or any DB/Redis/Mailpit-writing test target. |

**Dependency-runtime discrepancy (P1 release evidence issue).** `package.json` and `package-lock.json` specify/lock Vite `7.3.7` and esbuild `0.28.2`, but the build command printed `vite v5.4.21`. This shows the current `node_modules` installation is stale relative to the lockfile. The source build passes, but it is **not** proof that Vite 7 runs successfully. Before a final release claim, use an isolated worktree/CI job with `npm ci`, then repeat build and Playwright tests. No dependency installation was performed in this audit.

---

## 12. End-to-end validation conclusion

| Flow | Source implementation | Runtime evidence | Current conclusion |
|---|---|---|---|
| Register → verify → login | Present | Local/test reports and tests exist; not re-run now | Partially Verified |
| URL → backend → C3 → result/history | Present | Selected historical fixture match/cache hit | Verified (historical runtime), not re-run today |
| Email → C3 → result/history | Present | Selected form/RAW/EML historical fixture match | Verified (historical runtime), not re-run today |
| Feedback → admin review | Present | Test files exist | Partially Verified |
| Extension → backend → overlay | Present | Isolated fixture extension report; later release runtime evidence must be captured independently | Partially Verified |
| Unauthorized access denied | Source/test cases exist | No current execution in audit | Partially Verified |
| C3 unavailable error mapping | Source/test cases exist | No current execution in audit | Partially Verified |

---

## 13. Deployment and configuration

| Area | Evidence | Status / required caution |
|---|---|---|
| Root Compose | `compose.yaml`, `compose.production.yaml` | Configuration discovered; actual deployed host not audited here. |
| Auth test Compose | `compose.auth-test.yaml` provides isolated ports/volumes. | Use only when target project/volume confirmed. |
| C3 Compose | `c3-service/compose.yml` with vendor read-only mount. | Do not put vendor/model/data into Git or rebuild it without ATTT artifact checks. |
| Health checks | Postgres/Redis/C3/app checks in Compose; FastAPI `/health`. | Verified configuration only. |
| Persistent data | PostgreSQL and Mailpit named volumes. | Never use `docker compose down -v` if data must remain. |
| Migration | Alembic auth revisions exist. | `alembic upgrade head` must be backed up and run once per intended DB; not validated on a production database in this audit. |
| CI/CD | `.github/` must be separately inspected before claiming CI coverage. | Not Verified in this audit. |
| Reverse proxy/HTTPS | No runtime VPS inspection performed. | Not Verified; document actual Nginx/Caddy/SSL evidence separately. |

---

## 14. Documentation consistency audit

| Finding | Evidence | Required SRS/thesis wording change | Priority |
|---|---|---|---|
| URL model scope can be overstated | URL wrapper says email-trained URL channel, uncalibrated, no fetch. | Do not call it a verified live-website classifier or probability. | P1 |
| Extension deployment scope differs | Tracked README is localhost-only while an untracked release may target VPS. | Name exact extension package/version/origin per evidence; do not generalize. | P1 |
| Gmail DOM vs RAW/EML differs | Gmail source extracts readable fields only; RAW/EML parser receives more. | State result may differ; prefer `.eml` for complete header/MIME evidence. | P1 |
| Threat feed is not scan verdict | URL route has C3/cache path; feed scheduler separate. | Describe threat feeds as separate operational subsystem, not current URL decision stage. | P1 |
| Model Lab meaning | Published asset route says `rerun_on_this_machine: false`. | Call published charts supplied research artifacts, not local retraining/reproduction proof. | P1 |
| Current UI/screenshots | UI was refactored at `b9b4825`; old captures predate it. | Recapture final screenshots with commit/environment/date. | P2 |
| Tests may be overclaimed | Existing reports are dated snapshots, and current audit did not rerun. | Table must distinguish implemented, historical PASS, today’s PASS, and Not Executed. | P1 |

---

## 15. Limitations, known issues and technical debt

| Severity | Item | Evidence / impact | Recommended resolution |
|---|---|---|---|
| P0 before public production | Secret management/review must be proven; never retain real credential defaults in tracked configuration. | Source configuration supports environment injection; actual secret hygiene/deployed values were not audited. | Rotate any exposed values, use deployment secret store, remove secrets from version control, validate with a secret scan. |
| P1 | Production migration state unknown. | Models and migrations coexist with startup `create_all`. | Backup and inspect target DB, run only reviewed `alembic upgrade head`, record revision. |
| P1 | Standalone URL false positive/negative interpretation. | URL channel is lexical and not calibrated. | Use careful UI/copy and demo wording; do not modify teacher threshold without ATTT approval. |
| P1 | Extension production status cannot be inferred from tracked source. | README limits tracked package to local hosts; release folder is outside normal tracked source. | Audit/package/release the exact public extension with real Chrome evidence. |
| P1 | Sensitive scan input is persisted. | `scan_history.input_data` text stores submitted input; code comments note encryption-at-rest concern. | Define retention, access control, encryption/backups and privacy notice before public rollout. |
| P2 | C3/portal test evidence aged relative to current commit. | Historical reports dated Oct/Nov 2026, current HEAD Dec 2026. | Re-run permitted isolated regression matrix and preserve immutable evidence. |
| P2 | UI print/PDF and real accessibility/real Google OAuth have limited current evidence. | Pages/source exist; no current browser/provider run in this audit. | Perform manual acceptance checklist and record screenshot/video/version. |
| Legacy/not in scan path | Threat-feed subsystem. | Sync models/services/scheduler present but scan route does not call it. | Retain only if operationally required; otherwise clearly label it non-decision-support or remove in separately approved change. |

---

## 16. Requirements traceability matrix (condensed)

| Requirement | Use case | Component | Implementation | API / data | Evidence | Status |
|---|---|---|---|---|---|---|
| FR-01 | UC-01 | URL scanner/C3/cache | `scan.py`, `url_model_service.py`, `predictor_service.py` | `/api/check-url`, `/api/v1/scan`, cache | TC-01/02, historical E2E | Partial/current; historical verified |
| FR-02/03 | UC-02/03 | Email scanner/C3 client | `scan.py`, `c3_service.py` | `/api/check-email`, `/check-email-eml` | TC-03/04, historical E2E | Partial/current; historical verified |
| FR-04 | UC-04 | Auth/email transport | `auth.py`, `email_verification.py` | register/verify/resend; token table | TC-05 | Source verified |
| FR-05 | UC-05 | JWT/session | `auth.py`, `auth_session.py`, `user.py` | login/refresh/logout/change | TC-06 | Source verified |
| FR-06 | UC-08 | Reset service | `password_reset.py`, migration 03 | forgot/reset | TC-07 | Source verified |
| FR-07/08 | UC-06/07 | OAuth | `google_auth.py`, `google_oauth.py`, `google_accounts.py` | Google route group / identity | TC-08 | Source verified; provider runtime partial |
| FR-09/10 | UC-09 | History/feedback | routes + ORM | history/feedback | TC-09 | Source verified |
| FR-11 | UC-01/02 | Explanation | C3 wrapper + `ShapExplanation` | scan/explain | TC-10 | Source/historical verified |
| FR-13/14 | UC-10 | Admin/Research | `admin.py`, `research.py`, `published_results.py` | admin routes | TC-11 | Source verified |
| FR-15 | UC-11/12 | MV3 extension | manifest, worker, content scripts | extension scan paths | TC-12 | Source + fixture historical evidence |

---

## 17. Phase 7 report mapping and evidence checklist

| Report section | Ready evidence | Diagrams/tables to reuse | Missing evidence before final submission |
|---|---|---|---|
| Application Requirements | Sections 1–2 | FR/NFR, actor matrix, use case diagram | Product owner confirms scope/language. |
| System Architecture/UML | Section 3 | architecture, component, DFD, deployment diagrams | Actual production proxy/host proof. |
| Database Design | Section 4 | dictionary + ERD + migration chain | Export current schema/revision only from approved target. |
| Authentication/Authorization | Sections 1, 5, 10 | auth sequences/API rows | Real Google OAuth and SMTP evidence with secrets redacted. |
| Backend/API | Section 5 | complete API inventory | HTTP collection/OpenAPI snapshot for final commit. |
| Frontend | Section 6 | route/page inventory | Fresh UI screenshots at final resolution. |
| C3 integration | Section 7 | URL/email sequence diagrams | Fresh vendor hash/reference runtime validation. |
| Extension | Section 8 | extension activity/sequence | Exact public release E2E on Chrome/Gmail, permissions and idle/race test. |
| Visualization/admin | Section 9 | result semantics table | Screenshots from authorized role accounts, sanitized. |
| Testing/E2E | Sections 11–12 | test matrix + dated reports | Execute approved isolated regression suite and attach raw output. |
| Deployment | Section 13 | compose/deployment diagram | VPS/reverse proxy/HTTPS/migration/log review. |

## 18. Final conclusion for Phase 7 drafting

The repository contains a substantial implemented PhishDetect AI portal: authentication (including email verification, reset and Google identity), persisted scan/result explanation, C3 server-to-server integration, URL cache/rate limiting, user/admin flows, React UI and a Manifest V3 extension. The source supports describing these as implemented features with the limitations above.

It is **not evidence-based** to claim in a final report that all real browsers, all Gmail accounts, all production deployments, every model input, or all tests have passed. The defensible claim is narrower: selected local fixtures had historical end-to-end consistency evidence; source-backed behavior is documented here; production/public-release and final-commit validation remain explicit checklist items.

---

## Appendix A — Detailed sequence/activity diagrams requested for Phase 7

The diagrams below intentionally split the combined flows in Section 10 into evidence-sized diagrams. They do not add a feature beyond the source.

### SD-01 — User Registration and Email Verification

```plantuml
@startuml
actor Visitor
participant RegisterPage
participant "/api/auth/register" as API
database PostgreSQL as DB
participant SMTP
Visitor -> RegisterPage : submit valid form
RegisterPage -> API : RegisterRequest
API -> DB : unique checks; insert pending User
API -> DB : store hash of one-time verification token
API -> SMTP : issue verification mail
API --> RegisterPage : 201 RegistrationOut
Visitor -> RegisterPage : submit token from URL fragment
RegisterPage -> API : POST /api/auth/verify-email
API -> DB : validate expiry, unused/revoked state; consume token
API --> RegisterPage : verified message
@enduml
```

### SD-02 — User Login

```plantuml
@startuml
actor User
participant LoginPage
participant "/api/auth/login" as API
database PostgreSQL as DB
User -> LoginPage : email/password
LoginPage -> API : POST login
API -> DB : case-insensitive user lookup
API -> API : bcrypt verify; require active status
API -> DB : hash/store refresh session
API --> LoginPage : access + refresh token response
@enduml
```

### SD-03 — Google Authentication

```plantuml
@startuml
actor User
participant Frontend
participant FastAPI
participant "Google OAuth/OIDC" as Google
database PostgreSQL as DB
Frontend -> FastAPI : POST /google/start (same-origin)
FastAPI -> FastAPI : create state/nonce/PKCE transaction
FastAPI --> Frontend : authorization_url + HttpOnly browser cookie
Frontend -> Google : browser redirect
Google -> FastAPI : callback code/state
FastAPI -> FastAPI : consume state, exchange/validate identity
FastAPI -> DB : resolve existing identity or create permitted user/identity
FastAPI --> Frontend : 303 completion page + one-time ticket cookie
Frontend -> FastAPI : POST /google/complete
FastAPI --> Frontend : TokenResponse or linked confirmation
@enduml
```

### SD-04 — Password Recovery

```plantuml
@startuml
actor Visitor
participant Frontend
participant FastAPI
database PostgreSQL as DB
participant SMTP
Visitor -> Frontend : request reset
Frontend -> FastAPI : POST /forgot-password
FastAPI --> Frontend : generic 202 (anti-enumeration)
FastAPI -> DB : eligible password account -> hash/store one-time token
FastAPI -> SMTP : email reset link
Visitor -> Frontend : token + new password
Frontend -> FastAPI : POST /reset-password
FastAPI -> DB : consume token; bcrypt hash password; revoke sessions
FastAPI --> Frontend : 204
@enduml
```

### SD-05 — Standalone URL Analysis

```plantuml
@startuml
actor User
participant Frontend
participant FastAPI
participant Redis
participant C3
database PostgreSQL as DB
User -> Frontend : URL
Frontend -> FastAPI : POST /api/check-url
FastAPI -> Redis : rate-limit then cache lookup
FastAPI -> C3 : only if compatible cache miss
C3 --> FastAPI : score, threshold metadata, TreeSHAP
FastAPI -> DB : scan/explanation snapshot
FastAPI --> Frontend : ScanResultOut
@enduml
```

### SD-06 — URL Analysis with Redis Cache Hit

```plantuml
@startuml
participant Client
participant FastAPI
participant Redis
database PostgreSQL
Client -> FastAPI : POST /api/check-url
FastAPI -> Redis : get compatible key/fingerprint
Redis --> FastAPI : stored score + explanation
note right of FastAPI : C3 is not called
FastAPI -> PostgreSQL : persist scan snapshot as cache method
FastAPI --> Client : result with cached decision
@enduml
```

### SD-07 — URL Analysis with Redis Cache Miss

```plantuml
@startuml
participant Client
participant FastAPI
participant Redis
participant "C3 /api/v1/scan" as C3
database PostgreSQL
Client -> FastAPI : POST /api/check-url
FastAPI -> Redis : cache miss
FastAPI -> C3 : URL + server API key
C3 --> FastAPI : prediction + inference fingerprint
FastAPI -> Redis : save only configuration-compatible result
FastAPI -> PostgreSQL : persist result/explanation
FastAPI --> Client : ML result
@enduml
```

### SD-08 — Email Analysis

```plantuml
@startuml
actor User
participant Frontend
participant FastAPI
participant "C3 /api/predict" as C3
database PostgreSQL
User -> Frontend : sender + subject + body or RAW
Frontend -> FastAPI : POST /api/check-email
FastAPI -> FastAPI : validate / rate limit
FastAPI -> C3 : form/RAW request, selected model
C3 --> FastAPI : cascade result
FastAPI -> PostgreSQL : result + C3 explanation snapshot
FastAPI --> Frontend : ScanResultOut
@enduml
```

### SD-09 — EML upload and analysis

```plantuml
@startuml
actor User
participant Frontend
participant FastAPI
participant "C3 /api/predict-eml" as C3
database PostgreSQL
User -> Frontend : choose .eml
Frontend -> FastAPI : multipart file + optional model
FastAPI -> FastAPI : read <= 5 MB; parse headers only for retained summary
FastAPI -> C3 : original bytes
C3 --> FastAPI : cascade result
FastAPI -> PostgreSQL : envelope summary + result snapshot
FastAPI --> Frontend : ScanResultOut
@enduml
```

### SD-10 — C3-Phish Cascade Inference

```plantuml
@startuml
participant FastAPI
participant "C3 wrapper" as Wrapper
participant "ATTT webapp/app" as App
participant "ATTT Engine" as Engine
participant "ATTT parser/features" as Features
FastAPI -> Wrapper : /api/predict or /api/predict-eml
Wrapper -> App : copied original route
App -> Engine : Engine.predict()
Engine -> Features : parse/records_to_data/features
Features --> Engine : feature matrices/channels
Engine -> Engine : tier 1; tier 2 only when vendor cascade decides
Engine --> App : zone, stages, conformal flags, explanation
App --> Wrapper : response
Wrapper --> FastAPI : response (no algorithm rewrite)
@enduml
```

### SD-11 — User Feedback Submission

```plantuml
@startuml
actor User
participant Frontend
participant FastAPI
database PostgreSQL
User -> Frontend : choose feedback/comment
Frontend -> FastAPI : POST /api/feedback + bearer
FastAPI -> PostgreSQL : confirm ownership, insert UserFeedback/audit
FastAPI --> Frontend : 201 FeedbackOut
@enduml
```

### SD-12 — Admin Feedback Review

```plantuml
@startuml
actor Admin
participant AdminPage
participant FastAPI
database PostgreSQL
Admin -> AdminPage : review feedback
AdminPage -> FastAPI : GET /api/feedback/admin
FastAPI -> PostgreSQL : query feedback
FastAPI --> AdminPage : feedback list
Admin -> AdminPage : status/note
AdminPage -> FastAPI : PUT /api/feedback/admin/{id}
FastAPI -> PostgreSQL : persist review/audit record
FastAPI --> AdminPage : updated feedback
@enduml
```

### SD-13 — Browser Extension URL scan

```plantuml
@startuml
actor BrowserUser
participant page_guard
participant ServiceWorker
participant FastAPI
BrowserUser -> page_guard : navigation after opt-in
page_guard -> ServiceWorker : sanitized URL message
ServiceWorker -> FastAPI : POST /api/v1/scan, X-Client-Source: extension
FastAPI --> ServiceWorker : compact URL result
ServiceWorker -> page_guard : current tab state
page_guard -> BrowserUser : non-blocking overlay/badge
@enduml
```

### SD-14 — Gmail Email scan

```plantuml
@startuml
actor BrowserUser
participant GmailContent
participant ServiceWorker
participant FastAPI
BrowserUser -> GmailContent : open Gmail message after explicit opt-in
GmailContent -> GmailContent : extract readable sender/subject/body; debounce
GmailContent -> ServiceWorker : email payload / current message key
ServiceWorker -> FastAPI : POST /api/check-email, X-Client-Source: extension
FastAPI --> ServiceWorker : redacted guest result
ServiceWorker -> GmailContent : only latest request state
GmailContent -> BrowserUser : non-blocking overlay
@enduml
```

### SD-15 — AI service failure handling

```plantuml
@startuml
participant Client
participant FastAPI
participant C3
Client -> FastAPI : scan request
FastAPI -> C3 : inference request
alt C3 busy/unreachable
 C3 --> FastAPI : transport/503
 FastAPI --> Client : 503 explicit service error
else inference timeout
 C3 --> FastAPI : timeout
 FastAPI --> Client : 504 explicit timeout
else malformed C3 response
 C3 --> FastAPI : invalid contract
 FastAPI --> Client : 502 explicit upstream-contract error
end
note over FastAPI : No heuristic/mock verdict is substituted
@enduml
```

### AD-01 — URL Analysis Workflow

```plantuml
@startuml
start
:Validate URL;
if (valid?) then (yes)
 :Enforce Redis rate limit;
 if (rate service available?) then (yes)
  if (compatible cache hit?) then (yes)
   :Reuse stored model result/explanation;
  else (no)
   :Call C3 URL channel;
   if (C3 result valid?) then (yes)
    :Save cache scoped by fingerprint;
   else (no)
    :Return explicit upstream error;
    stop
   endif
  endif
  :Persist scan/explanation snapshot;
  :Return result;
 else (no)
  :Return 503;
 endif
else (no)
 :Return 422;
endif
stop
@enduml
```

### AD-02 — Authentication Workflow

```plantuml
@startuml
start
if (password registration?) then (yes)
 :Create pending user;
 :Send verification token;
 :Consume valid token to activate;
elseif (password login?) then (yes)
 :Verify bcrypt hash and active status;
 :Issue session tokens;
elseif (Google login?) then (yes)
 :Validate OAuth state/nonce/PKCE;
 :Resolve provider identity;
 :Issue session or complete link;
else (recovery)
 :Respond generically;
 :Consume valid one-time reset token;
 :Revoke sessions and set new password;
endif
stop
@enduml
```

### AD-03 — Browser Extension Workflow

```plantuml
@startuml
start
if (User enabled relevant feature and permission?) then (yes)
 :Observe navigation/open Gmail message;
 :Debounce and identify current target;
 :Abort/discard obsolete request;
 :Call backend;
 if (latest response succeeds?) then (yes)
  :Store redacted tab/session state;
  :Render non-blocking overlay;
 else (no)
  :Show explicit error; do not label safe;
 endif
else (no)
 :Do not collect/send scan payload;
endif
stop
@enduml
```
