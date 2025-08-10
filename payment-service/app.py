# payment-service/app.py
import os, time, random, logging
from fastapi import FastAPI, Request, HTTPException, Response
from common.observability import (
    setup_logging,
    init_tracing,
    instrument_fastapi,
    prometheus_metrics_response,
)

os.environ.setdefault("SERVICE_NAME", "payment-service")
setup_logging()
tracer = init_tracing()
app = FastAPI()
instrument_fastapi(app)
logger = logging.getLogger("payment-service")
FAIL_RATE = float(os.environ.get("FAIL_RATE", "0.01"))


@app.post("/pay")
async def pay(request: Request):
    headers = request.headers
    time.sleep(random.uniform(0.02, 0.18))
    if headers.get("X-Force-Fail") == "payment-service":
        logger.info("forced payment fail")
        raise HTTPException(status_code=504, detail="payment timeout")
    if random.random() < FAIL_RATE:
        raise HTTPException(status_code=502, detail="payment transient error")
    return {"status": "ok", "tx": f"TX-{random.randint(100000,999999)}"}


@app.get("/health")
async def health():
    return {"status": "ok", "service": "payment-service"}


@app.get("/metrics")
def metrics():
    data, ct = prometheus_metrics_response()
    return Response(content=data, media_type=ct)
