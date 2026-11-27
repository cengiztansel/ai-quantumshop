# Current Development Task

Last Updated: 2026-11-28

## Active Module

AI Service

## Objective

Integrate NVIDIA NIM hosted LLM inference into the existing FastAPI application.

Selected model:

nvidia/nemotron-3.5-lightning-30b-a3b

Provider:
NVIDIA

API:
OpenAI-compatible NVIDIA NIM API.

## Hardware Decision

Local Ollama execution was investigated.

However, the available 8 GB RAM is insufficient for practical local LLM execution alongside Docker, Kubernetes and other development processes.

Decision:
Use NVIDIA's hosted inference API.

NVIDIA hosted inference access has been registered.

Availability, rate limits and usage conditions must be verified through the NVIDIA account.

## Completed Tasks

- Python virtual environment created.
- FastAPI installed.
- Application starts with Uvicorn.
- GET / implemented.
- GET /health implemented.
- POST /api/v1/ai/chat implemented.
- Swagger/OpenAPI endpoints previously verified.
- OpenAI Python SDK installed.
- NVIDIA hosted inference provider selected.
- NVIDIA model and API endpoint identified.

## Current Code Situation

### config.py

Current configuration previously contained:

OPENAI_API_KEY
OPENAI_MODEL

These settings must be replaced with:

NVIDIA_API_KEY
NVIDIA_BASE_URL
NVIDIA_MODEL

### chat.py

Existing FastAPI endpoint:

POST /api/v1/ai/chat

It calls:

generate_response(message)

The API layer should remain independent of the LLM provider.

### openai_service.py

Existing implementation uses:

AsyncOpenAI client.

However, it currently uses:

client.responses.create()

NVIDIA's documented integration uses:

client.chat.completions.create()

The service implementation must be adapted to NVIDIA's supported Chat Completions interface.

## Target Architecture

FastAPI
   |
   v
chat.py
   |
   v
generate_response()
   |
   v
AsyncOpenAI
   |
   | base_url:
   | https://integrate.api.nvidia.com/v1
   |
   v
NVIDIA NIM
   |
   v
Nemotron 3.5 Lightning

## Next Steps

1. Review current config.py.
2. Configure NVIDIA_API_KEY.
3. Configure NVIDIA_BASE_URL.
4. Configure NVIDIA_MODEL.
5. Update openai_service.py to use AsyncOpenAI with NVIDIA's base_url.
6. Replace responses.create() with chat.completions.create().
7. Extract the response from choices[0].message.content.
8. Verify NVIDIA API connectivity.
9. Make the first real LLM request.
10. Test POST /api/v1/ai/chat through Swagger.
11. Implement proper exception handling.
12. Add unit tests.
13. Add integration tests.
14. Introduce provider abstraction.
15. Dockerize AI Service.
16. Prepare Kubernetes deployment.

## Important Engineering Requirements

- Do not use a paid OpenAI API subscription.
- Keep NVIDIA credentials in .env.
- Never commit secrets to GitHub.
- Keep API endpoints independent of the LLM provider.
- Use asynchronous HTTP communication.
- Handle provider errors and timeouts properly.
- Avoid unnecessary architectural changes.
- Preserve existing working functionality.

## Current Starting Point

Start by inspecting:

ai-service/app/core/config.py

ai-service/app/api/v1/chat.py

ai-service/app/services/openai_service.py

Continue from the NVIDIA configuration and integration task.

Do not repeat completed FastAPI setup tasks.