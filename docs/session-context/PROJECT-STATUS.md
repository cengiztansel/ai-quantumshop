# QuantumShop - Project Status

Last Updated: 2026-11-28

## Project Overview

Cloud-native microservices-based e-commerce platform.

Local Project Directory:
cloud-native-ecommerce

GitHub Repository:
https://github.com/cengiztansel/quantumshop

## Technology Stack

### Backend
- Java 21
- Spring Boot
- Spring Cloud
- Python
- FastAPI

### Infrastructure
- Docker
- Kubernetes
- RabbitMQ
- Apache Kafka
- Redis
- PostgreSQL
- Eureka
- Keycloak

### AI Integration
- Python
- FastAPI
- OpenAI Python SDK
- NVIDIA NIM API
- Nemotron 3.5 Lightning 30B A3B
- OpenAI-compatible API
- Asynchronous LLM integration

## AI Service

Location:
ai-service/

Framework:
FastAPI

Current Endpoints:
- GET /
- GET /health
- POST /api/v1/ai/chat

Current Architecture:

ai-service/
├── app/
│   ├── api/
│   │   └── v1/
│   │       └── chat.py
│   ├── core/
│   │   └── config.py
│   ├── models/
│   ├── services/
│   │   └── openai_service.py
│   └── main.py
├── tests/
├── requirements.txt
└── .venv/

NVIDIA NIM integration working, production error handling done, tests pending
Working in Kubernetes (NVIDIA NIM), tested, Dockerized. Gateway integration pending (2026-11-30)


## Current AI Provider Strategy

Primary provider:
NVIDIA NIM hosted inference API.

Selected model:
nvidia/nemotron-3.5-lightning-30b-a3b

API Base URL:
https://integrate.api.nvidia.com/v1

Integration:
OpenAI-compatible Python SDK using AsyncOpenAI.

Important:
Using the OpenAI SDK does not require using OpenAI models.

NVIDIA provides an OpenAI-compatible API interface.

## AI Provider Architecture

FastAPI
   |
   v
Chat API
   |
   v
AI Service Layer
   |
   v
AsyncOpenAI Client
   |
   v
NVIDIA NIM API
   |
   v
Nemotron 3.5 Lightning

## Development Environment

- Windows 11
- WSL2
- Ubuntu
- Docker Desktop
- Python Virtual Environment
- Java 21
- IntelliJ IDEA

## Hardware Constraints

- Physical RAM: 8 GB
- CPU: AMD Ryzen 5 5500U
- Integrated Radeon graphics

Local LLM execution was tested but proved impractical alongside other development processes.

Decision:
Use hosted NVIDIA inference instead of local Ollama execution.

## API Configuration

Environment variables:

NVIDIA_API_KEY
NVIDIA_BASE_URL
NVIDIA_MODEL

Secrets must remain in the local .env file.

Never commit API keys or credentials to GitHub.

## Project Development Principles

Maintain production-oriented architecture.

Priorities:
- Clean Architecture
- Separation of Concerns
- SOLID
- Provider abstraction
- Asynchronous programming
- Unit and integration testing
- Dockerization
- Kubernetes deployment
- Observability
- AI integration