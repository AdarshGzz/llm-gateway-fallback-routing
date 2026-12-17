from prometheus_client import Counter, Gauge, Histogram


GATEWAY_REQUESTS = Counter(
    "gateway_requests_total",
    "Total gateway API requests",
    ["outcome"],
)

GATEWAY_REQUEST_DURATION = Histogram(
    "gateway_request_duration_seconds",
    "End-to-end gateway request duration in seconds",
)

PROVIDER_ATTEMPTS = Counter(
    "gateway_provider_attempts_total",
    "Total provider execution attempts",
    ["provider", "model"],
)

PROVIDER_ERRORS = Counter(
    "gateway_provider_errors_total",
    "Total provider execution errors",
    ["provider", "error_type"],
)

GATEWAY_RETRIES = Counter(
    "gateway_retries_total",
    "Total gateway retry attempts",
    ["provider"],
)

GATEWAY_FALLBACKS = Counter(
    "gateway_fallbacks_total",
    "Total provider fallback transitions",
    ["provider"],
)

CIRCUIT_STATE = Gauge(
    "gateway_circuit_state",
    "Current provider circuit breaker state",
    ["provider"],
)

GATEWAY_TOKENS = Counter(
    "gateway_tokens_total",
    "Total finalized token usage",
    ["provider", "model", "direction"],
)

GATEWAY_COST = Counter(
    "gateway_cost_usd_total",
    "Total finalized estimated LLM cost in USD",
    ["provider", "model"],
)