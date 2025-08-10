# order-service/app.py
import os, random, time, requests, logging
from fastapi import FastAPI, Request, HTTPException
from common.observability import (
    setup_logging,
    init_tracing,
    instrument_fastapi,
    REQUEST_COUNT,
    REQUEST_LATENCY,
    prometheus_metrics_response,
)
from opentelemetry.propagate import inject

os.environ.setdefault("SERVICE_NAME", "order-service")
setup_logging()
tracer = init_tracing()
app = FastAPI()
instrument_fastapi(app)
logger = logging.getLogger("order-service")

PRODUCT_SVC = os.environ.get("PRODUCT_URL", "http://product-service:8000")
PAYMENT_SVC = os.environ.get("PAYMENT_URL", "http://payment-service:8000")


def call_with_propagation(method, url, headers=None, json=None, timeout=6):
    headers = headers or {}
    try:
        inject(headers)
    except Exception:
        pass
    r = requests.request(method, url, headers=headers, json=json, timeout=timeout)
    return r


@app.post("/checkout")
async def checkout(payload: dict, request: Request):
    headers = {}
    if request.headers.get("X-Force-Fail"):
        headers["X-Force-Fail"] = request.headers.get("X-Force-Fail")
    try:
        # validate items
        for it in payload.get("items", []):
            r = call_with_propagation(
                "GET", f"{PRODUCT_SVC}/products/{it['product_id']}", headers=headers
            )
            if r.status_code != 200:
                raise HTTPException(status_code=502, detail="product lookup failed")
        # reserve
        r = call_with_propagation(
            "POST", f"{PRODUCT_SVC}/reserve", headers=headers, json=payload.get("items")
        )
        if r.status_code != 200:
            raise HTTPException(status_code=409, detail="inventory reserve failed")
        # payment
        r = call_with_propagation(
            "POST",
            f"{PAYMENT_SVC}/pay",
            headers=headers,
            json={"amount": payload.get("amount", 1.0)},
        )
        if r.status_code != 200:
            raise HTTPException(status_code=402, detail="payment failed")
        return {"order_id": f"ORD-{random.randint(1000,9999)}", "status": "confirmed"}
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("checkout error")
        raise HTTPException(status_code=500, detail="internal error")


@app.get("/health")
async def health():
    return {"status": "ok", "service": "order-service"}


@app.get("/metrics")
def metrics():
    data, ct = prometheus_metrics_response()
    return Response(content=data, media_type=ct)
