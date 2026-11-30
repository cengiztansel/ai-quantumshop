# TECHNICAL-DECISIONS.md

## ADR-001: LLM Provider Selection

Decision:

Use NVIDIA NIM hosted inference API.

Selected model:

nvidia/nemotron-3.5-lightning-30b-a3b

Reason:

- Avoid paid OpenAI API dependency.
- Avoid local LLM hardware requirements.
- Preserve available RAM for Docker, Kubernetes and microservices.
- Use NVIDIA's hosted inference infrastructure.

NVIDIA hosted API availability and usage conditions must be checked against the user's account.

## ADR-002: OpenAI-Compatible SDK

Decision:

Use the OpenAI Python SDK as an API client.

Important:

Using the OpenAI SDK does not imply using OpenAI models.

NVIDIA NIM exposes an OpenAI-compatible API.

## ADR-003: NVIDIA API Configuration

Base URL:

https://integrate.api.nvidia.com/v1

Environment variables:

NVIDIA_API_KEY

NVIDIA_BASE_URL

NVIDIA_MODEL

Selected model:

nvidia/nemotron-3.5-lightning-30b-a3b

Credentials must never be committed to GitHub.

## ADR-004: LLM Client Configuration

Proposed configuration:

AsyncOpenAI(
    base_url=settings.NVIDIA_BASE_URL,
    api_key=settings.NVIDIA_API_KEY
)

Use asynchronous Chat Completions:

client.chat.completions.create(
    model=settings.NVIDIA_MODEL,
    messages=[
        {"role": "user", "content": message}
    ]
)

Extract generated text from:

response.choices[0].message.content

The previous responses.create() implementation must be adapted to NVIDIA's documented interface.

## ADR-005: Provider Abstraction

Decision:

Keep the API layer independent of the LLM provider.

Target architecture:

FastAPI
   |
   v
API Layer
   |
   v
Application Service
   |
   v
LLM Provider Interface
   |
   v
NVIDIA Provider Implementation
   |
   v
NVIDIA NIM

Future providers may be added without changing the API endpoints.

## ADR-006: Local LLM Execution

Ollama was investigated as a local inference option.

However, the available 8 GB RAM is insufficient for practical LLM execution alongside the existing development environment.

Decision:

Use NVIDIA hosted inference instead of local Ollama.

Local Ollama integration is not part of the current development plan.

## ADR-007: Configuration and Security

Use Pydantic Settings.

Load configuration from environment variables and .env.

Never commit:
- NVIDIA API keys
- Passwords
- Private credentials
- Sensitive environment configuration

## ADR-008: Engineering Principles

Maintain:

- Separation of Concerns
- Clean Architecture
- SOLID
- Asynchronous programming
- Provider abstraction
- Testability
- Containerization
- Kubernetes compatibility


## 2026-11-28 AI Service error handling

- Service layer raises AIServiceError subclasses; HTTP mapping lives in one
  FastAPI exception handler (service stays HTTP-agnostic).
- Mapping: auth -> 502, empty response -> 502, other upstream status -> 502,
  rate limit -> 503, connection error -> 503, timeout -> 504.
- Upstream rate limit returns 503, not 429: the service is limited, not the client.
- Upstream error details are logged, never returned to the client.
- Retries use the SDK's max_retries (NVIDIA_MAX_RETRIES), no custom retry loop.
- Logs contain latency, token counts, finish_reason and request_id only;
  never prompts, responses or API keys.
- Model params (max_tokens, temperature, top_p, enable_thinking, timeout)
  are configured via .env.

## 2026-11-30 AI Service packaging and deployment

- Tests mock the SDK client (openai 3.x uses httpx2; httpx-based mocks cannot
  intercept it).
- Endpoint layer has no catch-all except; AIServiceError handler maps to
  502/503/504 (a catch-all hid the real error mapping).
- Container runs as UID 10001; ca-certificates installed because httpx2 uses
  the OS trust store.
- .env is excluded from the image; NVIDIA_API_KEY is a Kubernetes Secret
  created with kubectl and never committed.
- Non-secret settings live in ConfigMap ai-config (loaded via envFrom).
- ai-service is not registered in Eureka; gateway will route to it directly
  (postponed).
- LLM output quality is not guaranteed (factual and Turkish errors observed);
  product answers must be grounded in real service data.
