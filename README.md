<div align="center">

# 🚀 LLM Gateway with Fallback Routing

### A resilient, multi-provider LLM gateway built for reliability, controlled usage, and observability

**FastAPI · OpenAI · Anthropic · Ollama · Redis · PostgreSQL · Prometheus · Grafana · Docker**

[![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Async-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Redis](https://img.shields.io/badge/Redis-Rate_Limiting-DC382D?logo=redis&logoColor=white)](https://redis.io/)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![CI](https://github.com/AdarshGzz/llm-gateway-fallback-routing/actions/workflows/ci.yml/badge.svg)](https://github.com/AdarshGzz/llm-gateway-fallback-routing/actions/workflows/ci.yml)

[**Architecture**](#-architecture) · [**Features**](#-key-features) · [**Quick Start**](#-quick-start) · [**API**](#-api-reference) · [**Observability**](#-observability) · [**Testing**](#-testing--continuous-integration)

</div>

---

## ✨ Overview

**LLM Gateway with Fallback Routing** is an asynchronous API layer that routes chat requests across multiple language-model providers while managing failure, concurrency, team-level usage, and operational visibility.

Instead of binding an application to one provider, the gateway offers a consistent API and handles retries, provider fallback, circuit-breaker admission, Redis-backed rate limiting, PostgreSQL budget reservations, and usage reconciliation behind the scenes.

> **Design principle:** Keep provider execution, budget accounting, and observability separate. Preserve a simple deployment model without adding unnecessary microservices.

### At a glance

| Capability | Implementation |
|:--|:--|
| Unified chat API | FastAPI with Pydantic request/response models |
| Multi-provider routing | OpenAI, Anthropic, Ollama, and a deterministic mock adapter |
| Resilience | Bounded retries, exponential backoff, fallback routing, and circuit breakers |
| Deadline protection | Overall gateway timeout and provider-level timeout handling |
| Authentication | Team API keys |
| Rate limiting | Redis token bucket with atomic Lua-based updates |
| Usage accounting | PostgreSQL records with provider/model and token usage |
| Budget control | Transactional monthly reservations, finalization, and release |
| Monitoring | Structured JSON logs, request IDs, Prometheus, and Grafana |
| Delivery | Docker Compose and GitHub Actions CI |

## 🏗️ Architecture

```mermaid
flowchart TD
    Client[Client / Application] --> API[FastAPI Chat Endpoint]
    API --> Auth[Team API Key Authentication]
    Auth --> RL[Redis Token-Bucket Rate Limit]
    RL --> Calc[Reservation Calculator]
    Calc --> Reserve[(PostgreSQL: Reserve Budget)]
    Reserve --> Router[Provider Router]
    Router --> CB[Per-Provider Circuit Breaker]
    CB --> Primary[Primary Provider]
    Primary -->|Retryable failure| Retry[Bounded Retry + Backoff]
    Retry --> Primary
    Primary -->|Exhausted / unavailable| Fallback[Fallback Provider]
    Primary -->|Success| Result[Normalized ChatResponse]
    Fallback -->|Success| Result
    Result --> Cost[Actual Token & Cost Calculation]
    Cost --> Finalize[(PostgreSQL: Finalize Usage + Spending)]
    Finalize --> Client
    Router -->|Uncertain failure| Retain[Retain Reservation for Reconciliation]
    API -. metrics .-> Prom[Prometheus]
    Router -. metrics .-> Prom
    Finalize -. metrics .-> Prom
    Prom --> Grafana[Grafana Dashboards]
```

**Transaction boundaries:** The budget reservation is committed *before* provider execution. Usage and spending are finalized in a separate transaction *after* the provider responds. No PostgreSQL transaction is held open while waiting for an LLM call.

## 🔑 Key Features

### 1. Multi-provider routing and fallback

- Resolves logical model names to an ordered list of registered provider/model pairs.
- Supports **OpenAI**, **Anthropic**, **Ollama**, and **Mock** adapters.
- Retries retryable provider failures with configurable exponential backoff.
- Moves to a configured fallback after the primary provider exhausts its retries.
- Stops on non-retryable errors rather than masking invalid requests with fallback attempts.
- Normalizes successful responses to a common shape: `provider`, `model`, `content`, and `usage`.

**Configured development routes** (see `app/core/routing_config.py`):

| Logical model | Primary | Fallback order |
|:--|:--|:--|
| `general-chat` | Mock (`mock-model`) | OpenAI (`gpt-4o-mini`) → Anthropic (configured placeholder) → Ollama (`llama3.2`) |
| `local-chat` | Ollama (`llama3.2`) | Mock (`mock-model`) |

Only registered providers are considered. **The Anthropic route currently contains a placeholder model identifier and must be configured with a valid model and pricing before that route can pass budget admission.**

### 2. Circuit breakers and deadline enforcement

Each provider has an independently tracked circuit breaker:

- **CLOSED:** requests are admitted normally.
- **OPEN:** calls are skipped after the configured failure threshold.
- **HALF_OPEN:** a single concurrent recovery probe is admitted after the recovery timeout.

Admission tokens protect concurrent probe completion and cancellation. The gateway also enforces an overall deadline, including retries and backoff.

### 3. Team authentication and Redis rate limiting

- Team API keys identify the caller.
- Each team has an independent token bucket in Redis.
- A Lua script performs atomic token consumption under concurrent load.
- Rate-limit exhaustion returns **HTTP 429**; Redis unavailability is handled with a **fail-closed HTTP 503** path.
- Rejected requests do not proceed to provider execution.

### 4. PostgreSQL usage tracking and monthly budgets

Three tables keep accounting focused:

| Table | Purpose |
|:--|:--|
| `teams` | Team identity and configured monthly budget |
| `budget_periods` | Monthly budget, spent amount, and outstanding reservations |
| `usage_records` | Request ID, original budget period, provider/model, token usage, cost, reservation amount, and status |

**Reservation lifecycle:**

```mermaid
stateDiagram-v2
    [*] --> reserved: Admit request + commit reservation
    reserved --> finalized: Confirm usage + reconcile actual cost
    reserved --> released: Confirm no billable usage
    finalized --> [*]
    released --> [*]
```

- Uses PostgreSQL row-level locks (`SELECT ... FOR UPDATE`) to prevent concurrent overspending at admission.
- Enforces unique request IDs and idempotent finalization/release.
- Keeps usage and budget updates in one reconciliation transaction.
- Preserves the original monthly period even if execution crosses a month boundary.
- Uses `Decimal` and `NUMERIC(18,8)` for estimated USD amounts.
- Records actual known costs even when they exceed a reservation; uncertain provider charges retain their reservation pending reconciliation.
- Supports zero-external-API-cost development requests without deducting funds.

> **Accounting caveat:** The development pricing table is synthetic, and the character-based input-token estimate is not a guaranteed billing upper bound. This is a development budget-control implementation, **not production-grade billing**.

### 5. Operational observability

- Structured JSON events include request IDs, provider names, retries, errors, and latency.
- Prometheus metrics cover request rate and latency, provider attempts/errors, retries/fallbacks, circuit states, token counts, and estimated costs.
- Grafana provides a consolidated reliability and cost dashboard.
- Provider health checks are informational; circuit breakers independently control routing admission.

## 🧰 Technology Stack

| Layer | Technology |
|:--|:--|
| API and validation | Python 3.14, FastAPI, Pydantic |
| Provider clients | OpenAI SDK, Anthropic SDK, Ollama adapter, mock provider |
| Reliability | `asyncio`, retry/backoff policy, circuit breakers |
| Authentication and throttling | Team API keys, Redis, Lua |
| Persistence | PostgreSQL 17, SQLAlchemy async, asyncpg |
| Monitoring | Prometheus Python client, Prometheus, Grafana, JSON logging |
| Containers and CI | Docker, Docker Compose, GitHub Actions |

## ⚡ Quick Start

### Prerequisites

- Docker with Docker Compose
- Python **3.14** for local development
- Optional provider credentials for real API integrations

### 1. Clone the repository

```bash
git clone https://github.com/AdarshGzz/llm-gateway-fallback-routing.git
cd llm-gateway-fallback-routing
```

### 2. Configure environment variables

Create `.env` from `.env.example` if available, or configure the variables used by your deployment. **Never commit `.env` or real API keys.**

```dotenv
# Example values only. Replace with your own private credentials.
POSTGRES_PASSWORD=replace_with_a_strong_password
TEAM_ALPHA_API_KEY=replace_with_team_alpha_key
TEAM_BETA_API_KEY=replace_with_team_beta_key

GATEWAY_TIMEOUT=30
MAX_RETRIES=2
RETRY_BASE_DELAY=0.2
RETRY_MAX_DELAY=2.0
CIRCUIT_FAILURE_THRESHOLD=5
CIRCUIT_RECOVERY_TIMEOUT=30
OLLAMA_ENABLED=false
```

For **local Python execution**, configure `DATABASE_URL` and `REDIS_URL` to use `localhost`. For **Docker Compose**, use the Compose service names (`postgres` and `redis`). The gateway service's Compose configuration supplies those container-network URLs. URL-encode special characters in PostgreSQL credentials when constructing a connection URL.

### 3. Start the Docker stack

```bash
docker compose --env-file .env up -d
```

The Compose stack provides the gateway, Redis, and PostgreSQL. Prometheus and Grafana may be run as separately configured monitoring containers, as in the development setup; they are **not assumed to be part of the Compose file**.

### 4. Initialize the database (first-time setup)

The development Dockerfile copies `app/` into the image but not `scripts/`. Run the setup scripts from a local Python environment connected to PostgreSQL:

```bash
python -m scripts.create_tables
python -m scripts.seed_teams
python -m scripts.seed_budget_periods
```

Use the local environment's `DATABASE_URL` for this step. The seed scripts are intended for development initialization and can be rerun without overwriting existing team budgets.

### 5. Check gateway health

```bash
curl -i http://localhost:8000/health
```

Expected response:

```json
{"status":"healthy","service":"llm-gateway"}
```

## 🔌 API Reference

### `POST /v1/chat/completions`

Submit a normalized chat request. The route uses team authentication and rate limiting before budget admission.

```bash
curl -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $TEAM_ALPHA_API_KEY" \
  --data-raw '{
    "model": "local-chat",
    "messages": [{"role": "user", "content": "Explain circuit breakers briefly."}],
    "temperature": 0.7,
    "max_tokens": 100
  }'
```

**Example mock fallback response:**

```json
{
  "provider": "mock",
  "model": "mock-model",
  "content": "Hello! This response came from MockLLMProvider.",
  "usage": {
    "input_tokens": 0,
    "output_tokens": 0,
    "total_tokens": 0
  }
}
```

The actual provider and content depend on routing and availability. Responses include an `X-Request-ID` header for log correlation.

| HTTP status | Typical meaning |
|:--|:--|
| `200` | Successful completion |
| `400` | Invalid request or unsupported/unpriced route |
| `401` | Missing or invalid team API key |
| `403` | Team monthly budget period not configured |
| `429` | Rate limit or monthly budget exceeded |
| `502` | Upstream authentication or permission failure |
| `503` | Provider unavailable or Redis unavailable |
| `504` | Gateway deadline exceeded |

### Health and metrics endpoints

| Endpoint | Purpose |
|:--|:--|
| `GET /health` | Basic gateway health |
| `GET /v1/providers/health` | Provider health overview |
| `GET /metrics/` | Prometheus-format metrics |
| `GET /docs` | FastAPI interactive API documentation |

## 📈 Observability

The gateway exposes the following Prometheus metric families:

| Metric | Meaning |
|:--|:--|
| `gateway_requests_total` | API requests by outcome |
| `gateway_request_duration_seconds` | End-to-end latency histogram |
| `gateway_provider_attempts_total` | Provider calls, including retries |
| `gateway_provider_errors_total` | Provider errors by type |
| `gateway_retries_total` | Scheduled retries |
| `gateway_fallbacks_total` | Provider routing transitions |
| `gateway_circuit_state` | Circuit state: 0 CLOSED, 1 HALF_OPEN, 2 OPEN |
| `gateway_tokens_total` | Finalized input/output tokens |
| `gateway_cost_usd_total` | Finalized estimated USD cost |

**Representative PromQL:**

```promql
# Gateway requests per second
sum(rate(gateway_requests_total[5m]))

# p95 gateway latency in milliseconds
1000 * histogram_quantile(0.95, sum by (le) (rate(gateway_request_duration_seconds_bucket[5m])))

# Provider attempts per second
sum by (provider) (rate(gateway_provider_attempts_total[5m]))

# Provider errors per second
sum by (provider, error_type) (rate(gateway_provider_errors_total[5m]))

# Current circuit state
gateway_circuit_state

# Estimated USD cost over a rolling five-minute window
sum by (provider, model) (increase(gateway_cost_usd_total[5m]))
```

The Grafana dashboard includes **request rate, p95 latency, provider attempts, provider errors, retries/fallbacks, circuit states, token usage, and estimated cost**.

> Prometheus counters are operational telemetry, not an exactly-once financial ledger. **PostgreSQL is the source of truth** for usage and budget balances.

## 🧪 Testing & Continuous Integration

The repository includes executable test modules for:

- Authentication and Redis token-bucket behavior, including concurrency and failure handling
- Provider adapters and provider error translation
- Retry exhaustion, fallback, deadlines, and HTTP timeout behavior
- Circuit-breaker transitions, recovery probes, and concurrent admission
- PostgreSQL usage persistence, rollback, and budget reconciliation
- Reservation pricing, validation, and API integration
- Provider health checks

Run representative suites from the repository root:

```bash
python -m tests.test_retry
python -m tests.test_fallback
python -m tests.test_circuit_breaker
python -m tests.test_circuit_concurrency
python -m tests.test_circuit_integration
python -m tests.test_rate_limiter
python -m tests.test_budget_service
python -m tests.test_budget_reservation_calculator
python -m tests.test_budget_api_integration
```

Some suites require running Redis/PostgreSQL and seeded development records. The full suite is listed in `.github/workflows/ci.yml`.

### GitHub Actions CI

The [CI workflow](.github/workflows/ci.yml) runs on pushes and pull requests targeting `main`. It:

1. Provisions Python 3.14, PostgreSQL, and Redis.
2. Installs dependencies and verifies service connectivity.
3. Creates and seeds the database, including the deterministic budget-test period.
4. Runs provider, resilience, authentication, rate-limit, budget, and health tests.
5. Builds the Docker image.

The CI workflow has completed successfully in GitHub Actions. It **builds** an image; it does not publish or deploy one.

## 🗂️ Project Structure

```text
app/
├── api/                 # Chat and provider-health routes
├── core/                # Auth, config, retry, circuit, DB and rate limiting
├── models/              # Pydantic schemas and SQLAlchemy models
├── observability/       # JSON formatter and Prometheus metrics
├── providers/           # OpenAI, Anthropic, Ollama, Mock adapters
└── services/            # Routing, LLM execution, budgets, usage, pricing
scripts/                 # Database creation and seed scripts
tests/                   # Unit and integration test modules
monitoring/prometheus/   # Prometheus scrape configuration
.github/workflows/       # GitHub Actions CI
Dockerfile
requirements.txt
docker-compose.yml
```

## ⚙️ Configuration Notes

| Setting | Development default / behavior |
|:--|:--|
| `GATEWAY_TIMEOUT` | 30 seconds; validated range `(0, 300]` |
| `MAX_RETRIES` | 2 additional attempts; validated range `0–5` |
| `RETRY_BASE_DELAY` | 0.2 seconds |
| `RETRY_MAX_DELAY` | 2.0 seconds |
| `CIRCUIT_FAILURE_THRESHOLD` | 5 failures |
| `CIRCUIT_RECOVERY_TIMEOUT` | 30 seconds |
| `BUDGET_MAX_INPUT_CHARS` | 16,000 characters |
| `BUDGET_MAX_OUTPUT_TOKENS` | 2,048 tokens |

The reservation calculator rejects requests exceeding configured limits or using an eligible model without pricing. Pricing entries in `app/core/pricing_config.py` are **synthetic development rates**.

## ⚠️ Current Scope & Limitations

- **Not a production billing engine:** Pricing is illustrative, and character-count input estimates do not guarantee a hard provider-cost upper bound.
- **Anthropic configuration:** `configured-claude-model` is a placeholder; replace it with a valid model ID and configure pricing before enabling that fallback for budget-managed requests.
- **Uncertain charges:** Timeouts and ambiguous provider outcomes retain reservations for manual/evidence-based reconciliation; no automatic settlement worker is included.
- **Local Ollama cost:** Zero external API price does not mean zero infrastructure or compute cost.
- **Monitoring:** Prometheus metrics are process-local and can reset on restart. Dashboard availability depends on the running monitoring stack.
- **Deployment:** The provided Docker/Compose setup is for development and demonstration. Harden secrets, networking, persistence, and deployment policy before production use.

## 👨‍💻 Author

**Adarsh Kumar Gupta**  
[GitHub](https://github.com/AdarshGzz) · [Repository](https://github.com/AdarshGzz/llm-gateway-fallback-routing)

---

<div align="center">

**Built to explore the engineering challenges behind reliable, observable, multi-provider LLM systems.**

⭐ If you find the project useful, consider starring the repository.

</div>
