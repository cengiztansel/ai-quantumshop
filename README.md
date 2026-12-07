<!-- AI-README-START -->
# QuantumShop AI: an AI shopping assistant on Kubernetes

QuantumShop now includes an **AI shopping assistant**: a Python **FastAPI** microservice (`ai-service`) that answers customer questions in natural language and grounds every answer in **live catalog data** from the Spring Boot `product-service`. It combines **tool calling** (exact facts: prices, stock, "cheapest") with **semantic search / RAG** (meaning-based lookup with **pgvector**) and runs on the same Kubernetes cluster as the rest of the shop.

> The chat and embedding models are hosted by NVIDIA NIM (free tier, OpenAI-compatible API), so nothing heavy runs locally; the two new pods fit the same small laptop cluster. See [AI challenges and lessons learned](#ai-challenges-and-lessons-learned) for what went wrong and how it was measured and fixed.

## Screenshots (AI)

|  |  |
| --- | --- |
| ![AI service API (Swagger)](docs/screenshots/ai-swagger.png) | ![Chat answer with live catalog data](docs/screenshots/ai-chat.png) |
| ![Evaluation run](docs/screenshots/ai-eval.png) | ![ai-service and ai-db on Kubernetes](docs/screenshots/ai-cluster.png) |

## What it does

- **Chat assistant** (`POST /api/v1/ai/chat`): multi-turn conversations with a session id (history in Redis); answers in the customer's language.
- **Live catalog tools**: the model can call three read-only tools: `search_products` (keyword, price range, stock, sorting), `semantic_search_products` (by meaning) and `get_product`. Prices and stock always come from `product-service`, never from the model's memory or from stored vectors.
- **Semantic search (RAG)**: product names and descriptions are embedded and stored in pgvector, so "noise cancelling headphones" finds the *Sony WH-1000XM5* even though those words are not in its name.
- **Product copy generator** (`POST /api/v1/ai/describe-product`): returns validated JSON (title, short and long description, tags); identical requests are served from a cache.
- **Guard rails**: per-user rate limit, input limits, validated tool arguments, read-only tools only, and no prompts, answers or secrets in the logs.

Example (real output):

```bash
curl -s -X POST localhost:8100/api/v1/ai/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"Gürültü engelleyen bir kulaklık arıyorum"}'
```

```json
{
  "message": "Gürültü engelleyen bir kulaklık arıyorum",
  "response": "Sony WH 1000XM5 gürültü engelleyen kulaklık (AUD SON 001), 11 999 TRY fiyatı ve envanterinde 35 adet bulunmaktadır. Başka bir model mi arıyorsunuz?",
  "session_id": "..."
}
```

## AI architecture

```mermaid
flowchart LR
    C([Client]) -->|"POST /api/v1/ai/chat"| AI
    GW["API Gateway :8090<br/>AI route planned"] -.-> AI

    subgraph K8S["Kubernetes - namespace quantumshop"]
        AI["ai-service :8000<br/>FastAPI"]
        PS["product-service :8081"]
        PDB[("product-db")]
        RD[("Redis basket-cache<br/>db 1: chat history, rate limits, cache<br/>db 0: product cache")]
        VDB[("ai-db<br/>PostgreSQL + pgvector")]
    end

    NIM["NVIDIA NIM (hosted)<br/>chat model + embedding model"]

    AI -->|"live prices, stock, details"| PS
    PS --> PDB
    PS --> RD
    AI --> RD
    AI -->|"similarity search"| VDB
    AI -->|"chat, tool calls, embeddings"| NIM
```

### How a question is answered

```mermaid
sequenceDiagram
    participant C as Client
    participant A as ai-service
    participant R as Redis
    participant L as NVIDIA chat model
    participant E as NVIDIA embedding model
    participant V as ai-db (pgvector)
    participant P as product-service

    C->>A: POST /chat (message, optional session_id)
    A->>R: rate limit check, load history
    A->>L: messages + tool definitions (a tool call is required first)
    L-->>A: call semantic_search_products("noise cancelling headphones")
    A->>E: embed the query
    A->>V: nearest products
    A->>P: live price and stock for the matches
    A->>L: tool results
    L-->>A: final answer
    A->>R: save the turn
    A-->>C: response + session_id
```

1. **Rate limit and history** live in Redis. If Redis is down the service keeps answering (fail-open) and logs a warning.
2. **The first model call must use a tool**, so the model cannot answer product questions from memory. At most 4 tool rounds and 3 calls per round.
3. **Tool arguments are validated** (Pydantic) before anything is executed; tool results are treated as data, not instructions.
4. **Semantic matches are filtered** by a relevance floor and a margin to the best match, then enriched with live price and stock. Inactive products are dropped.
5. **Only successful turns are saved** to the history, so a failed call never pollutes the conversation.

### Indexing the catalog

```mermaid
flowchart LR
    P["product-service<br/>active products"] --> T["document text<br/>name + description"]
    T --> H{"content hash<br/>changed?"}
    H -->|"no"| S["skip"]
    H -->|"yes"| E["embedding model<br/>(passage)"]
    E --> V[("ai-db<br/>pgvector")]
    P --> D["delete vectors of<br/>removed products"]
    D --> V
```

The hash includes the embedding model name, so changing the model re-indexes everything and unchanged products cost no API calls. Vectors contain no price or stock (they would go stale). An empty product list never wipes the index.

## Components

| Component | Details |
| --- | --- |
| `ai-service` | Python 3.12, FastAPI, Pydantic, async OpenAI-compatible client, port 8000. Requests 128Mi, limit 512Mi |
| `ai-db` | PostgreSQL 16 + pgvector (`pgvector/pgvector:pg16`), holds vectors only, no volume (derived data, rebuilt by the indexing job). Limit 256Mi |
| Redis | Reuses `basket-cache`: logical db 1 with the `ai:` key prefix; db 0 (product cache) is untouched |
| NVIDIA NIM | Chat: `nvidia/nemotron-3.5-lightning-30b-a3b`. Embeddings: `nvidia/nemotron-3.5-embed-8b` (4096 dimensions) |
| Secrets | `nvidia-api-secret`, `ai-db-secret` (created with `kubectl`, never committed); settings in the `ai-config` ConfigMap |

### API

| Endpoint | Description |
| --- | --- |
| `POST /api/v1/ai/chat` | `{"message", "session_id"?}` returns `{"message", "response", "session_id"}` |
| `POST /api/v1/ai/describe-product` | `{"name", "category", "features", "language", "tone"}` returns validated JSON copy |
| `GET /health` | Liveness and readiness (does not depend on Redis, so a cache outage never restarts the pod) |

Identity for rate limits and chat sessions comes from the `X-User-Id` header (set by the gateway once the route exists), otherwise the client IP.

| Situation | Response |
| --- | --- |
| Client exceeded the per-user limit | `429` with `Retry-After` |
| Provider authentication failed, empty or malformed model output | `502` |
| Provider rate limited or unreachable | `503` |
| Provider timeout | `504` |

## Project layout

```
ai-service/
├── app/
│   ├── api/            # routers and dependencies (identity, rate limit)
│   ├── core/           # settings, prompts, exceptions, Redis client
│   ├── models/         # request and response models
│   └── services/       # LLM client, assistant loop, tools, product client,
│                       # vector store, indexing, history, rate limiter
├── scripts/            # index_products.py, eval_assistant.py, search_probe.py, dev-forward.sh
├── tests/              # 135 unit tests (model, Redis, database and product-service mocked)
└── Dockerfile
k8s/ai/                 # ConfigMap, Deployments and Services for ai-service and ai-db
```

## Run it

Prerequisites: the shop is running on Kubernetes (`product-service`, `basket-cache`) and you have an NVIDIA API key (free tier, build.nvidia.com).

```bash
# Secrets (never committed)
kubectl create secret generic nvidia-api-secret -n quantumshop --from-literal=NVIDIA_API_KEY="<your key>"
kubectl create secret generic ai-db-secret -n quantumshop --from-literal=AI_DB_PASSWORD="$(openssl rand -hex 16)"

kubectl apply -f k8s/ai/
kubectl rollout status deploy/ai-service -n quantumshop
```

Local development and indexing (the script keeps four port-forwards alive and restarts them when they drop):

```bash
cd ai-service
./scripts/dev-forward.sh                 # terminal 1: 8081 product-service, 6379 redis, 5433 ai-db, 8100 ai-service in the cluster

python -m venv .venv && source .venv/bin/activate    # terminal 2
pip install -r requirements-dev.txt
cp .env.example .env                     # fill in NVIDIA_API_KEY and AI_DB_PASSWORD

python -m pytest -q                      # unit tests
PYTHONPATH=. python scripts/index_products.py        # build the vector index (rerun after catalog changes)
uvicorn app.main:app --reload            # local server on :8000 (cluster instance on :8100)
```

## Evaluation

`scripts/eval_assistant.py` runs a question set against the **real model and the real catalog**, several times, and checks the answers (expected products or prices present, forbidden ones absent, a tool was actually called). It separates infrastructure failures from wrong answers and paces requests for the free-tier rate limits.

```bash
PYTHONPATH=. python scripts/eval_assistant.py 3 4    # 3 repetitions, 4 s pause
AI_SEMANTIC_SEARCH_ENABLED=false PYTHONPATH=. python scripts/eval_assistant.py 3 4    # keyword search only
```

| 14 questions x 3 runs (42 runs) | Keyword search only | With semantic search |
| --- | --- | --- |
| Meaning-based questions (noise cancelling headphones, a mouse for my computer, something for gaming, music, laptop, wireless mouse price) | 1 / 18 | **18 / 18** |
| Exact-data questions (prices, stock, cheapest, availability, items that do not exist) | 22 / 24 | 22 / 24 |
| **Total** | **23 / 42 (54%)** | **40 / 42 (95%)** |

This is a small, project-specific check (14 products, answers matched by expected text), not a benchmark. The two remaining failures: the model once claimed there were no TVs although the tool returned three, and once answered a question in English.

## Design decisions

- **The model decides, the code enforces.** Tool arguments are validated, only read-only tools exist, the first round must call a tool, loops and calls are capped.
- **Tool results explain themselves.** A partial, unsorted list says "this is NOT the complete list; use sort=price_asc"; an empty keyword result says to retry with one short word. This fixed wrong "cheapest product" answers.
- **Model output is untrusted.** JSON from the model is parsed and validated before it is used or cached; bad output becomes a clean `502`.
- **Vectors answer "which product", the product service answers "what price".** No price or stock is stored in the vector database.
- **Derived data needs no volume.** The vector index can be rebuilt from `product-service`, so `ai-db` runs without persistent storage.
- **One error model.** Provider failures become typed exceptions mapped to HTTP codes in a single handler; clients can tell "you sent too much" (429) from "the provider is busy" (503).
- **Safe logging.** Logs hold latency, token counts and tool status; never prompts, answers, tool arguments or secrets.
- **Secrets stay out of git.** `.env` is ignored, the image contains no credentials, Kubernetes Secrets are created with `kubectl`.

## AI challenges and lessons learned

- **The assistant invented products.** The first tool-calling version answered "what is your cheapest product?" with items that do not exist. A prompt rule ("never invent products") was not enough. Fix: tool results that state their own limits, and a forced tool call in the first round. That question went from 1/5 to 5/5.
- **The model claimed it had checked the catalog without calling any tool.** So the evaluation records tool calls, and a run with none counts as a failure.
- **A "91%" result that was not real.** The first evaluation after adding semantic search silently skipped 19 of 42 runs because the harness classified a semantic-search failure as an infrastructure error. Failures of the feature under test must count as failures; the harness now reports skipped runs and warns when too many are skipped.
- **Literal search cannot understand meaning.** "mouse" does not match "Logitech MX Master 3S". Semantic search fixed this; the relevance thresholds were calibrated by looking at real scores of matching and non-matching queries (unrelated products still scored about 0.15 to 0.24, so a single absolute threshold was not enough).
- **The integration exposed a bug in the existing Java service.** `GET /api/v1/products/{id}` returned `500` for every existing product. Raising the log level through Actuator showed the cause: Redis cache serialization failed on `LocalDateTime` (no `JavaTimeModule`). Fixed with a configured serializer, restricted polymorphic types and a regression test. A workaround (listing products instead of fetching by id) kept the assistant working in the meantime.
- **Free-tier rate limits hit the evaluation.** Requests are now paced, and rate-limit errors are reported separately from wrong answers.
- **Which server am I talking to?** Two processes answered on port 8000 (local server and a `kubectl port-forward`), and a stale tunnel looked like a bug. The cluster is now on its own port (8100) behind a self-healing script, image tags are immutable and `imagePullPolicy` is `IfNotPresent` (a failing registry mirror had blocked a restart).
- **The new OpenAI SDK moved its HTTP layer to `httpx2`.** Tests mock the SDK client instead of the transport.

## Known limitations (AI)

- `ai-service` is not routed through the API gateway yet. It is a `ClusterIP` service reached with `kubectl port-forward`; `X-User-Id` is trusted as sent, so the service must not be exposed directly.
- Indexing is a manual job. `ai-db` has no persistent volume, so after a restart the index must be rebuilt (seconds for 14 products), and new products appear in semantic search only after re-indexing.
- Relevance thresholds (`AI_SEMANTIC_MIN_SCORE`, `AI_SEMANTIC_RELATIVE_MARGIN`) were calibrated on a 14-product catalog and need re-tuning for a larger one. There is no approximate-nearest-neighbour index (exact scan).
- Answers can still be wrong or in the wrong language (95% on the evaluation set, not 100%); there is no final verification of the answer against the tool results yet.
- Free-tier hosted models: rate limits and variable latency (seconds per answer). Turkish output quality varies.
- Rate limiting is a fixed-window counter; chat history is stored as plain text in Redis for one hour.
- No streaming responses and no chat widget in the storefront yet.

## AI roadmap

- Gateway route with JWT (`X-User-Id` set by the gateway) and a chat widget in `web/`
- Automatic re-indexing from product events over RabbitMQ
- Streaming responses (SSE)
- Verify final answers against tool results
- Metrics (latency, tokens, tool usage) in the monitoring stack, and `ai-service` tests in CI

---
<!-- AI-README-END -->

# QuantumShop: Cloud-Native E-Commerce on Kubernetes

A full-stack e-commerce demo: a **React + TypeScript** storefront served by **Nginx**, in front of a
**Spring Boot microservices** backend (API gateway, service discovery, JWT security with roles,
RabbitMQ events), all running on **Kubernetes**.

> Built to practice cloud-native architecture end to end. The [Challenges](#challenges-and-lessons-learned)
> section documents real problems hit on a small local cluster and how they were fixed.

## Screenshots

| | |
|---|---|
| ![Home](docs/screenshots/home.jpg) | ![Shop](docs/screenshots/shop.jpg) |
| ![Product](docs/screenshots/product.jpg) | ![Cart](docs/screenshots/cart.jpg) |
| ![Orders](docs/screenshots/orders.jpg) | ![Admin](docs/screenshots/admin.jpg) |

## Features

**Storefront**
- Home page, catalog with search, sorting and category filters, product details with images
- Shopping cart (kept in the browser), checkout that places orders, order tracking with a status stepper
- Sign in and registration, responsive layout (desktop, tablet, mobile)
- Admin area (ADMIN role): create, edit and delete products

**Backend**
- API gateway with JWT validation and role-based access control
- Service discovery with Eureka, client-side load balancing (`lb://`)
- Order lifecycle enforced by a state machine, RabbitMQ consumer for basket events
- Health probes, resource limits and manifests for every workload

## Architecture

```mermaid
flowchart LR
    User([Browser]) --> WEB

    subgraph K8S["Kubernetes - namespace quantumshop"]
        WEB["web (Nginx)<br/>React + TypeScript SPA"]
        GW["API Gateway :8090<br/>JWT validation + RBAC"]
        EU["Eureka<br/>discovery-service :9090"]
        US["user-service :8085"]
        PS["product-service :8081"]
        BS["basket-service :8083"]
        OS["order-service :8084"]
        UDB[("user-db")]
        PDB[("product-db")]
        RD[("Redis")]
        MQ{{"RabbitMQ"}}
    end

    WEB -->|"/api"| GW
    GW -->|"lb://USER-SERVICE"| US
    GW -->|"lb://PRODUCT-SERVICE"| PS
    GW -->|"lb://BASKET-SERVICE"| BS
    GW -->|"lb://ORDER-SERVICE"| OS

    US -. register .-> EU
    PS -. register .-> EU
    BS -. register .-> EU
    OS -. register .-> EU
    GW -. discover .-> EU

    US --> UDB
    PS --> PDB
    OS --> PDB
    BS --> RD
    BS -->|"basket events"| MQ
    MQ -->|"order.queue"| OS
```

## Services

| Service | Port | Responsibility | Storage |
|---|---|---|---|
| `web` | 8080 (Service 80) | Nginx serving the SPA, proxies `/api` to the gateway (same origin, no CORS needed) | - |
| `gateway-service` | 8090 | Single entry point, routing through Eureka, JWT validation, role checks | - |
| `discovery-service` | 9090 | Eureka service registry | - |
| `user-service` | 8085 | Users, registration and login, JWT issuing (BCrypt) | PostgreSQL (`user-db`) |
| `product-service` | 8081 | Product catalog CRUD, search and pagination (`/api/v1/products`) | PostgreSQL (`product-db`) |
| `basket-service` | 8083 | Shopping basket, publishes basket events | Redis, RabbitMQ |
| `order-service` | 8084 | Orders with a status workflow, consumes basket events | PostgreSQL (`product-db`)* |

Infrastructure: PostgreSQL, Redis, RabbitMQ (5672, management 15672), Adminer.
\* See [Known limitations](#known-limitations).

### Gateway routes and access rules

| Path | Target | Access |
|---|---|---|
| `/api/auth/**` | user-service | public |
| `GET /api/products/**` | product-service (rewritten to `/api/v1/products/**`) | public |
| `POST, PUT, PATCH, DELETE /api/products/**` | product-service | ADMIN |
| `/api/users/**` | user-service | authenticated |
| `/api/basket/**` | basket-service | authenticated |
| `/api/orders/**` | order-service | authenticated |
| `/api/admin/**` | user-service | ADMIN |

## Security

- `user-service` issues HMAC-signed JWTs (`sub` = username, `role` claim) after BCrypt password verification.
- The gateway verifies the signature on every request and applies the rules above. Invalid or missing tokens get `401`, insufficient role gets `403`.
- Enforcement can be switched off for debugging with `JWT_ENABLED=false` on the gateway.
- The signing key is **not** in the repository. It is created as a Kubernetes Secret shared by gateway and user-service (see Quick start).

```mermaid
sequenceDiagram
    participant C as Browser
    participant G as Gateway
    participant U as user-service
    participant S as order / product service

    C->>G: POST /api/auth/login
    G->>U: forward (public route)
    U-->>C: JWT (sub, role, exp)
    C->>G: POST /api/orders + Bearer JWT
    G->>G: verify signature, check role
    G->>S: forward via Eureka (lb://)
    S-->>C: response
```

## Order lifecycle

Invalid transitions return `409 Conflict`. An order can only be edited while `CREATED`, and only
`CREATED` or `CANCELLED` orders can be deleted.

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> PAID
    CREATED --> CANCELLED
    PAID --> SHIPPED
    PAID --> CANCELLED
    SHIPPED --> DELIVERED
    DELIVERED --> [*]
    CANCELLED --> [*]
```

`order-service` also consumes basket events from RabbitMQ (`basket.exchange` -> `order.queue`) and creates orders from them.

## Tech stack

- **Backend:** Java 21, Spring Boot 3.5, Spring Cloud (Gateway Server WebMVC, Netflix Eureka, LoadBalancer), Spring Data JPA, Spring Security (BCrypt), JJWT
- **Data and messaging:** PostgreSQL, Redis, RabbitMQ
- **Frontend:** React, TypeScript, Vite, React Router, plain CSS
- **Platform:** Docker, Kubernetes (Docker Desktop), Nginx, GitHub Actions, Maven

## Quick start (Kubernetes)

Prerequisites: Docker Desktop with Kubernetes enabled, `kubectl`, `openssl`, and about 8 GB of RAM.
JDK 21, Maven and Node are only needed to rebuild images. On a small machine the Java services need 2-5 minutes
to become ready; the probes are tuned for that.

```bash
# 1. Namespace and the JWT signing key (never committed)
kubectl apply -f k8s/namespace.yaml
kubectl create secret generic gateway-jwt-secret -n quantumshop \
  --from-literal=JWT_SECRET="$(openssl rand -base64 48)"

# 2. Infrastructure
kubectl apply -f k8s/config/ -f k8s/postgres/ -f k8s/redis/ -f k8s/rabbitmq/

# 3. Discovery first, then the backend services
kubectl apply -f k8s/discovery/
kubectl apply -f k8s/user/ -f k8s/product/ -f k8s/basket/ -f k8s/order/

# 4. Gateway and storefront
kubectl apply -f k8s/gateway/ -f k8s/web/

kubectl get pods -n quantumshop -w
```

When everything is `1/1 Running`, open the shop:

```bash
kubectl port-forward svc/web 3000:80 -n quantumshop
# http://localhost:3000
```

Database passwords in the manifests (`password123`) are **demo credentials** for a local cluster. Change them for any real deployment.

### Admin access

Registration always creates a `USER`. To get an admin, register in the UI, then:

```bash
./scripts/make-admin.sh <username>
```

Log out and back in (the role is part of the token). The **Admin** menu then appears.

## Try the API

```bash
TOKEN=$(curl -s -X POST localhost:3000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username":"demo","email":"demo@example.com","password":"Demo12345"}' \
  | sed -E 's/.*"token":"([^"]+)".*/\1/')

curl -s localhost:3000/api/products                       # public catalog

curl -s -X POST localhost:3000/api/orders \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"productName":"Wireless Headphones","quantity":2}'

curl -s -X PATCH localhost:3000/api/orders/1/status \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"status":"PAID"}'
```

## Frontend development

```bash
kubectl port-forward svc/gateway-service 8090:8090 -n quantumshop &
cd web && npm install && npm run dev      # open the URL Vite prints
```

The dev server proxies `/api` to the gateway, the same idea as the Nginx proxy in production.
Product images are optional static files named `web/public/products/<SKU>.jpg`; products without
one get a colored placeholder.

## Testing

`scripts/smoke-test.sh` is an end-to-end test that runs against the running system: registration and login,
the product catalog, the full order lifecycle including the rejected transitions, and (with `RBAC=1`) the
role rules, including an admin creating and deleting a product.

```bash
./scripts/smoke-test.sh http://localhost:3000
RBAC=1 ADMIN_USER=<admin> ADMIN_PASS=<password> ./scripts/smoke-test.sh http://localhost:3000
```

Each run registers a throwaway `smoke<timestamp>` user. GitHub Actions builds the web image on every change to `web/`.

## Challenges and lessons learned

Running ten JVM services on an 8 GB laptop surfaced real operational problems:

- **Slow cold starts killed healthy pods.** Spring Boot, Eureka and JPA took minutes to start under CPU limits, so the `startupProbe` budget ran out. Fixed with a generous `failureThreshold` and higher CPU limits.
- **Wrong probe port.** A copy-pasted probe pointed at another service's port, so every restart failed.
- **ConfigMaps and Secrets are read only at pod start.** Fixing a value did nothing until the pod was restarted.
- **Live objects drifted from manifests.** `kubectl set image/patch` changes were silently overwritten by the next `kubectl apply`. The manifests are now the single source of truth.
- **`Deployment.spec.selector` is immutable**, so changing it means deleting and recreating the Deployment.
- **`kubectl port-forward svc/...` pins to one pod**, so tunnels silently broke after rollouts.
- **A hard-coded property beat the environment variable**: the gateway registered with Eureka on the wrong port because a profile file hard-coded the URL.
- **A catch-all exception handler hid real errors.** It returned `500` without logging; handlers now log and map specific exceptions to 400/404/409.
- **Reactive vs servlet classpath.** A security config written for WebFlux crashed the servlet-based gateway with `NoClassDefFoundError`.
- **Database-per-service.** `user-service` was writing into the product database because of a copy-pasted JDBC URL; fixed.
- **A gateway filter turned downstream errors into 401.** The `try/catch` around the filter chain also caught exceptions from the services; only token parsing is inside it now.
- **SPA routing vs static images in Nginx.** `/products/14` (a UI route) and `/products/SKU.jpg` (an image) share a prefix; the Nginx rule matches image extensions only, so page reloads work and missing images return 404.
- **Laptop sleep and Docker restarts** leave JVM services in `CrashLoopBackOff` for several minutes until dependencies recover; the probes and restart behavior are tuned for it.

## Known limitations

- Orders are not linked to user accounts in the backend yet. The UI's "My orders" tab shows the orders placed from the current browser.
- `order-service` and `product-service` share one PostgreSQL instance (separate tables); a dedicated `order-db` is planned.
- Stock is checked in the UI only; `order-service` does not reserve or decrement stock.
- Each cart line becomes a separate order (the order model stores one product per order).
- The cart lives in the browser (`localStorage`); product images are static files in the web image.
- Authentication runs inside `user-service`; there is no standalone auth service.
- Test coverage is limited to the end-to-end smoke test; unit and integration tests are planned.
- Local single-node setup; no Ingress, TLS or autoscaling.

## Roadmap

- Link orders to users (gateway forwards the authenticated username, order-service stores and filters by it)
- Payment service communicating asynchronously over RabbitMQ
- Dedicated `order-db`, stock reservation
- Unit and integration tests in CI, probes for `order-service`
- Ingress with TLS

## Author

Cengiz Tansel - [github.com/cengiztansel](https://github.com/cengiztansel)

Portfolio project.
