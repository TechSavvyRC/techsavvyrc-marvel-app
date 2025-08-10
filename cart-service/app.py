import os, sqlite3, time, random, logging, json
from fastapi import FastAPI, Request, HTTPException, Response, Query
from common.observability import (
    setup_logging,
    init_tracing,
    REQUEST_COUNT,
    REQUEST_LATENCY,
    instrument_fastapi,
    prometheus_metrics_response,
)

os.environ.setdefault("SERVICE_NAME", "cart-service")
setup_logging()
tracer = init_tracing()
app = FastAPI()
instrument_fastapi(app)

DB = os.path.join(os.path.dirname(__file__), "db.sqlite3")


def get_db():
    conn = sqlite3.connect(DB, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def seed():
    if os.path.exists(DB):
        return
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("""CREATE TABLE carts (user_id INTEGER PRIMARY KEY, items TEXT);""")
    conn.commit()
    conn.close()


seed()
logger = logging.getLogger("cart-service")


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    start = time.time()
    try:
        resp = await call_next(request)
        status = resp.status_code
    except Exception:
        status = 500
        raise
    finally:
        latency = time.time() - start
        try:
            REQUEST_COUNT.labels(
                "cart-service", request.method, request.url.path, status
            ).inc()
            REQUEST_LATENCY.labels("cart-service", request.url.path).observe(latency)
        except Exception:
            # metric failures should not break request handling
            logger.debug("metrics update failed", exc_info=True)
    return resp


def _parse_items_row(r):
    if not r or not r["items"]:
        return []
    try:
        return json.loads(r["items"])
    except Exception:
        logger.exception("failed to parse items json from DB, returning empty list")
        return []


def _cart_count(items):
    try:
        return sum(int(it.get("qty", 0)) for it in items)
    except Exception:
        return 0


@app.post("/cart/add")
async def add_to_cart(payload: dict, request: Request):
    """
    payload: { user_id: int, item: { product_id, qty, price, ... } }
    Returns: { status: "ok", items: [...], count: N }
    """
    if request.headers.get("X-Force-Fail") == "cart-service":
        raise HTTPException(status_code=500, detail="forced cart failure")

    conn = get_db()
    cur = conn.cursor()
    user_id = int(payload.get("user_id", 1))
    item = payload.get("item")
    if not item or "product_id" not in item:
        raise HTTPException(status_code=400, detail="missing item")

    # default qty
    try:
        item.setdefault("qty", 1)
        item_qty = int(item.get("qty", 1))
    except Exception:
        item_qty = 1
        item["qty"] = 1

    r = conn.execute("SELECT items FROM carts WHERE user_id=?", (user_id,)).fetchone()
    items = _parse_items_row(r)

    # merge: if same product_id exists, increment qty
    merged = False
    for it in items:
        try:
            if int(it.get("product_id")) == int(item["product_id"]):
                it["qty"] = int(it.get("qty", 1)) + int(item["qty"])
                merged = True
                break
        except Exception:
            # ignore malformed item entries
            continue

    if not merged:
        items.append(
            {
                "product_id": int(item["product_id"]),
                "qty": int(item["qty"]),
                "price": float(item.get("price", 0.0)),
            }
        )

    if r:
        cur.execute(
            "UPDATE carts SET items=? WHERE user_id=?", (json.dumps(items), user_id)
        )
    else:
        cur.execute(
            "INSERT INTO carts (user_id, items) VALUES (?,?)",
            (user_id, json.dumps(items)),
        )
    conn.commit()
    conn.close()
    return {"status": "ok", "items": items, "count": sum(item["qty"] for item in items)}


@app.post("/cart/update")
async def update_cart(payload: dict):
    """
    payload: { user_id, product_id, qty }
    """
    user_id = int(payload.get("user_id", 1))
    product_id = int(payload.get("product_id"))
    qty = int(payload.get("qty", 0))

    conn = get_db()
    cur = conn.cursor()
    r = conn.execute("SELECT items FROM carts WHERE user_id=?", (user_id,)).fetchone()
    items = _parse_items_row(r)

    if not items:
        conn.close()
        raise HTTPException(status_code=404, detail="cart empty")

    new_items = []
    for it in items:
        try:
            if int(it.get("product_id")) == product_id:
                if qty > 0:
                    it["qty"] = qty
                    new_items.append(it)
                # if qty == 0 -> drop (remove)
            else:
                new_items.append(it)
        except Exception:
            # keep malformed entries to avoid data loss
            new_items.append(it)

    cur.execute(
        "UPDATE carts SET items=? WHERE user_id=?", (json.dumps(new_items), user_id)
    )
    conn.commit()
    conn.close()
    return {"items": new_items, "count": _cart_count(new_items)}


@app.post("/cart/remove")
async def remove_cart_item(payload: dict):
    payload.setdefault("qty", 0)
    return await update_cart(payload)


@app.get("/cart/{user_id}")
async def get_cart(user_id: int, request: Request):
    """
    Returns { items: [...] }
    """
    conn = get_db()
    r = conn.execute("SELECT items FROM carts WHERE user_id=?", (user_id,)).fetchone()
    conn.close()
    items = _parse_items_row(r)
    return {"items": items}


@app.get("/cart/count")
async def get_cart_count(user_id: int = Query(1)):
    """
    Returns { count: <int> }  <-- handy for frontend quick badge update
    Example: GET /cart/count?user_id=1
    """
    conn = get_db()
    r = conn.execute("SELECT items FROM carts WHERE user_id=?", (user_id,)).fetchone()
    conn.close()
    items = _parse_items_row(r)
    return {"count": _cart_count(items)}


@app.get("/health")
async def health():
    return {"status": "ok", "service": "cart-service"}


@app.get("/metrics")
def metrics():
    data, ct = prometheus_metrics_response()
    return Response(content=data, media_type=ct)