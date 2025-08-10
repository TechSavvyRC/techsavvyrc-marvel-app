# user-service/app.py
import os, logging, time, random
from fastapi import FastAPI, Request, HTTPException, Response
from common.observability import (
    setup_logging,
    init_tracing,
    REQUEST_COUNT,
    REQUEST_LATENCY,
    instrument_fastapi,
    prometheus_metrics_response,
)
import sqlite3, json

os.environ.setdefault("SERVICE_NAME", "user-service")
setup_logging()
tracer = init_tracing()
app = FastAPI()
instrument_fastapi(app)

DB = os.path.join(os.path.dirname(__file__), "db.sqlite3")


def seed():
    if os.path.exists(DB):
        return
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute(
        """CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT, email TEXT);"""
    )
    users = [(i, f"user{i}", f"user{i}@example.com") for i in range(1, 51)]
    cur.executemany("INSERT INTO users VALUES (?,?,?)", users)
    conn.commit()
    conn.close()


seed()


#@app.get("/users/{uid}")
#async def get_user(uid: int, request: Request):
#    if request.headers.get("X-Force-Fail") == "user-service":
#        raise HTTPException(status_code=500, detail="forced user fail")
#    conn = sqlite3.connect(DB)
#    r = conn.execute("SELECT id,name,email FROM users WHERE id=?", (uid,)).fetchone()
#    conn.close()
#    if not r:
#        raise HTTPException(status_code=404, detail="not found")
#    return {"id": r[0], "name": r[1], "email": r[2]}

# Update the get_user endpoint
@app.get("/users/{uid}")
async def get_user(uid: int, request: Request):
    # ADD THIS VERIFICATION BLOCK
    user_email = request.headers.get('X-User-Email')
    if not user_email:
        raise HTTPException(status_code=403, detail="Missing user context")
    
    # Existing failure injection
    if request.headers.get("X-Force-Fail") == "user-service":
        raise HTTPException(status_code=500, detail="forced user fail")
    
    # Existing database logic
    conn = sqlite3.connect(DB)
    r = conn.execute("SELECT id,name,email FROM users WHERE id=?", (uid,)).fetchone()
    conn.close()
    
    if not r:
        raise HTTPException(status_code=404, detail="not found")
    
    return {"id": r[0], "name": r[1], "email": r[2]}


@app.get("/health")
async def health():
    return {"status": "ok", "service": "user-service"}


@app.get("/metrics")
def metrics():
    data, ct = prometheus_metrics_response()
    return Response(content=data, media_type=ct)
