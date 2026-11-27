# Technical Decisions

## ADR-001: Local LLM Provider

Decision:
Use Ollama as the initial local LLM provider.

Reason:
Avoid paid API costs.

## ADR-002: LLM Integration Interface

Proposed integration:

FastAPI
   |
   v
AI Service Layer
   |
   v
LLM Provider Abstraction
   |
   v
Ollama

## ADR-003: OpenAI-Compatible API

Proposed client configuration:

AsyncOpenAI(
    base_url="http://localhost:11434/v1",
    api_key="ollama"
)

Status:
Not yet verified.

Important:
The connection address must be validated
against the actual Windows/WSL2 networking setup.

## ADR-004: Architecture

Separate the following responsibilities:

- API Layer
- Core Configuration
- Domain Models
- Application Services
- LLM Provider Integration

Avoid coupling FastAPI endpoints directly
to a specific LLM provider.