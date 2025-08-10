# Marvel Figurines Observability Demo

Ready-to-run microservices demo (FastAPI + Flask) for showcasing metrics, logs, and traces.

Services:
- product-service (8001)
- payment-service (8002)
- order-service (8003)
- cart-service (8004)
- user-service (8005)
- frontend (5000)
- otel-collector (4318)

Quick start:
1. Install Docker & Docker Compose.
2. From the repo root run: `docker-compose up --build`
3. Open http://localhost:5000 for the frontend.
4. The load generator runs as `loadgen` container to generate 25 TPS by default.

Notes:
- For full tracing, point `otel-collector` exporters to your tracing backend (Jaeger/Elastic/APM).
- All services log JSON to stdout and expose Prometheus metrics (prom client server started per-service).
