# product-service/app.py
import os, sqlite3, time, random, logging
from fastapi import FastAPI, Request, HTTPException, Response
from common.observability import (
    setup_logging,
    init_tracing,
    REQUEST_COUNT,
    REQUEST_LATENCY,
    instrument_fastapi,
    prometheus_metrics_response,
    SERVICE_NAME,
)
from opentelemetry import trace

os.environ.setdefault("SERVICE_NAME", "product-service")
setup_logging()
tracer = init_tracing()
app = FastAPI()
instrument_fastapi(app)

DB = os.path.join(os.path.dirname(__file__), "db.sqlite3")
FAIL_RATE = float(os.environ.get("FAIL_RATE", "0.01"))


def get_db():
    conn = sqlite3.connect(DB, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def seed():
    if os.path.exists(DB):
        return
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute(
        """CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, price REAL, inventory INTEGER, description TEXT, image TEXT);"""
    )
    products = [
        (1, "Captain America Battle Pose Statue", 189.99, 40, "Ultra-realistic Captain America statue in forward stride with raised shield. Features weathered uniform, battle-scuffed shield, and dramatic lighting on concrete base.", "/static/img/01.captain-america.png"),
        (2, "Steve Rogers USO Tour Statue", 159.99, 35, "Detailed Steve Rogers in 1940s bomber jacket with realistic textures. Includes hand-painted weathering and USO Tour crate base.", "/static/img/02.steve-rogers.png"),
        (3, "Iron Man Mark LXXXV Flight Statue", 199.99, 25, "Photo-realistic Iron Man in mid-flight with repulsor effects. Features metallic armor, battle damage, and magnetic levitation stand.", "/static/img/03.iron-man.png"),
        (4, "Tony Stark Bust Statue", 149.99, 45, "Polystone bust of Tony Stark with crossed arms. Detailed facial hair, tie-dye shirt, and wooden desk base with blueprints.", "/static/img/04.tony-stark.png"),
        (5, "Spider-Man Perched Statue", 179.99, 50, "Agile Spider-Man perched upside-down with loaded webs. Vibrant suit textures and city sidewalk base with debris.", "/static/img/05.spiderman.png"),
        (6, "Doctor Strange Portal Statue", 189.99, 30, "Mystical Doctor Strange conjuring mandala portal. Features levitating cloak and Sanctum Sanctorum stone base.", "/static/img/06.dr-strange.png"),
        (7, "Hulk Smash Statue", 199.99, 20, "Monumental Hulk roaring mid-smash with bulging muscles. Cracked asphalt base with rubble effects.", "/static/img/07.hulk.png"),
        (8, "Thor Lightning Summon Statue", 189.99, 25, "Thor summoning Mjolnir with lightning effects. Detailed armor, flowing hair, and shattered Asgardian pillar base.", "/static/img/08.thor.png"),
        (9, "Loki Scepter Statue", 179.99, 35, "Cunning Loki leaning with glowing scepter. Features horned helmet and frost-etched ice palace base.", "/static/img/09.loki.png"),
        (10, "Vision Hover Statue", 189.99, 20, "Futuristic Vision floating with billowing cape. Synthetic skin with Mind Stone glow on energy-stream base.", "/static/img/10.vision.png"),
        (11, "Scarlet Witch Chaos Magic Statue", 179.99, 30, "Scarlet Witch harnessing swirling chaos magic. Detailed costume with rune-etched gothic base.", "/static/img/11.scarlet-witch.png"),
        (12, "Hawkeye Aiming Statue", 169.99, 40, "Tactical Hawkeye drawing bow with nocked arrow. Rooftop antenna base with silhouette lighting.", "/static/img/12.hawkeye.png"),
        (13, "Black Widow Crouch Statue", 174.99, 35, "Black Widow in dynamic crouch with batons. Matte suit with glossy accents on industrial rooftop base.", "/static/img/13.black-widow.png"),
        (14, "Black Panther Pounce Statue", 189.99, 25, "Black Panther crouched to pounce with kinetic energy lines. Vibranium mine crystalline base.", "/static/img/14.black-panther.png"),
        (15, "Star-Lord Blasters Statue", 179.99, 30, "Star-Lord firing Quad Blasters atop alien rock. Features leather jacket and cosmic dust accents.", "/static/img/15.start-lord.png"),
        (16, "Rocket Raccoon Blaster Statue", 169.99, 40, "Rocket Raccoon firing blaster in tactical crouch. Detailed fur texture on spaceship hull base.", "/static/img/16.rocket.png"),
        (17, "Groot 'I Am Groot' Statue", 159.99, 50, "Groot in exuberant pose with raised arms. Ultra-detailed wood grain on forest floor base.", "/static/img/17.groot.png"),
        (18, "Ant-Man Shrinking Statue", 189.99, 30, "Ant-Man mid-shrink atop circuit board. Features Pym Particle effects and electronics diorama base.", "/static/img/18.antman.png"),
        (19, "Captain Marvel Soaring Statue", 199.99, 25, "Captain Marvel soaring with energy-fisted flight. Space-rock base with translucent power surge effects.", "/static/img/19.captain-marvel.png"),
        (20, "Thanos Gauntlet Statue", 249.99, 15, "Colossal Thanos wielding Infinity Gauntlet. Ornamental armor on ruined Titan courtyard base.", "/static/img/20.thanos.png"),
        (21, "Avengers: Infinity War Diorama", 349.99, 10, "Epic Wakandan battle scene featuring 11 heroes. Multi-tiered base with debris and tech pillars.", "/static/img/21.avengers-1.png"),
        (22, "Avengers: Endgame Battle Set (Team)", 399.99, 8, "Endgame final battle diorama with 9 heroes. Blasted suburban landscape with 'I am Iron Man' plaque.", "/static/img/22.avengers-2.png"),
        (23, "Avengers: Endgame Battle Set (Trio)", 399.99, 8, "Core trio in Endgame battle stances: Cap w/Mjolnir, Iron Man repulsors, Thor/Stormbreaker.", "/static/img/23.avengers-3.png"),
        (24, "Infinity Saga Heroes Collection Vol.1", 499.99, 5, "Part 1 of full Infinity Saga roster. Features interconnected bases with cosmic energy tendrils.", "/static/img/24.avengers-4.png"),
        (25, "Infinity Saga Heroes Collection Vol.2", 499.99, 5, "Part 2 of full Infinity Saga roster. LED lighting highlights unique details on cosmic bases.", "/static/img/25.avengers-5.png")
    ]
    cur.executemany("INSERT INTO products VALUES (?,?,?,?,?,?)", products)
    conn.commit()
    conn.close()


seed()
logger = logging.getLogger("product-service")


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
        REQUEST_COUNT.labels(
            "product-service", request.method, request.url.path, status
        ).inc()
        REQUEST_LATENCY.labels("product-service", request.url.path).observe(latency)
    return resp


@app.get("/health")
async def health():
    return {"status": "ok", "service": "product-service"}


@app.get("/products")
async def list_products(request: Request):
    if (
        request.headers.get("X-Force-Fail") == "product-service"
        or random.random() < FAIL_RATE
    ):
        logger.info(
            "Simulated product service failure", extra={"service": "product-service"}
        )
        raise HTTPException(status_code=500, detail="product service simulated failure")
    conn = get_db()
    rows = conn.execute(
        "SELECT id,name,price,inventory,description,image FROM products"
    ).fetchall()
    items = [dict(r) for r in rows]
    conn.close()
    logger.info(
        "list_products", extra={"service": "product-service", "count": len(items)}
    )
    return {"products": items}


@app.get("/products/{pid}")
async def get_product(pid: int, request: Request):
    if random.random() < 0.05:
        time.sleep(0.1)
    if request.headers.get("X-Force-Fail") == "product-service":
        logger.info(
            "product detail forced fail",
            extra={"service": "product-service", "pid": pid},
        )
        raise HTTPException(status_code=500, detail="forced fail")
    conn = get_db()
    r = conn.execute(
        "SELECT id,name,price,inventory,description,image FROM products WHERE id=?",
        (pid,),
    ).fetchone()
    conn.close()
    if not r:
        raise HTTPException(status_code=404, detail="not found")
    return dict(r)


@app.post("/reserve")
async def reserve(items: list, request: Request):
    # items: [{product_id, qty}]
    if request.headers.get("X-Force-Fail") == "product-service":
        raise HTTPException(status_code=500, detail="forced reserve fail")
    conn = get_db()
    cur = conn.cursor()
    try:
        for it in items:
            cur.execute(
                "SELECT inventory FROM products WHERE id=?", (it["product_id"],)
            )
            r = cur.fetchone()
            if not r or r["inventory"] < it["qty"]:
                conn.rollback()
                raise HTTPException(status_code=409, detail="insufficient inventory")
            cur.execute(
                "UPDATE products SET inventory=inventory-? WHERE id=?",
                (it["qty"], it["product_id"]),
            )
        conn.commit()
        return {"reserved": True}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail="reserve failed")
    finally:
        conn.close()


@app.get("/metrics")
def metrics():
    data, ct = prometheus_metrics_response()
    return Response(content=data, media_type=ct)
