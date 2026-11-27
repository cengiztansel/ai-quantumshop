# QuantumShop - Project Status

Last Updated: 2026-11-26

## Project Overview

Cloud-native microservices-based e-commerce platform.

Repository:
cloud-native-ecommerce

## Technology Stack

### Backend
- Java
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
- Ollama
- OpenAI-compatible API
- LLM integration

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
│   ├── models/
│   ├── services/
│   └── main.py
├── tests/
├── requirements.txt
└── .venv/

## Development Environment

- Windows 11
- WSL2
- Ubuntu
- Docker Desktop
- Python Virtual Environment
- Java 21
- IntelliJ IDEA

## Current AI Provider Strategy

Primary development provider:
Ollama (local LLM)

Reason:
Avoid dependency on paid API subscriptions.

OpenAI-compatible SDK remains installed.

## Important Constraints

- Laptop RAM is approximately 6.28 GB.
- WSL currently has approximately 2.2 GiB available.
- CPU: AMD Ryzen 5 5500U, 4 allocated CPUs.
- Integrated Radeon graphics.

Large LLM models may exceed available memory.

## Project Development Principle

Maintain production-oriented architecture.

Priorities:
- Clean Architecture
- Separation of Concerns
- SOLID
- Testing
- Dockerization
- Kubernetes deployment
- Observability
- AI integration