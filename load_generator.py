# load_generator.py
import asyncio, aiohttp, random, time, os, signal

FRONTEND = os.environ.get("FRONTEND_URL", "http://localhost:5000")
TPS = int(os.environ.get("TARGET_TPS", "25"))
if TPS < 15:
    TPS = 15
if TPS > 35:
    TPS = 35
FAIL_RATIO = float(os.environ.get("FAIL_RATIO", "0.05"))
SERVICES = [
    "product-service",
    "order-service",
    "payment-service",
    "cart-service",
    "user-service",
]

running = True
success = 0
failure = 0


def stop_handler(sig, frame):
    global running
    running = False


import signal

signal.signal(signal.SIGINT, stop_handler)
signal.signal(signal.SIGTERM, stop_handler)


async def single_tx(session, tx_id):
    global success, failure
    product_id = random.randint(1, 5)
    items = [{"product_id": product_id, "qty": random.randint(1, 2)}]
    amount = round(random.uniform(50, 300), 2)
    payload = {"user_id": random.randint(1, 50), "items": items, "amount": amount}
    headers = {}
    if random.random() < FAIL_RATIO:
        headers["X-Force-Fail"] = random.choice(SERVICES)
    try:
        async with session.post(
            f"{FRONTEND}/api/buy", json=payload, headers=headers, timeout=10
        ) as resp:
            if resp.status == 200:
                success += 1
            else:
                failure += 1
    except Exception:
        failure += 1


async def runner():
    global running
    async with aiohttp.ClientSession() as session:
        while running:
            start = time.time()
            tasks = [asyncio.create_task(single_tx(session, i)) for i in range(TPS)]
            await asyncio.gather(*tasks)
            elapsed = time.time() - start
            if elapsed < 1.0:
                await asyncio.sleep(1.0 - elapsed)
            print(f"[load] success={success} failure={failure}")
    print("Load generator stopped. final:", success, failure)


if __name__ == "__main__":
    asyncio.run(runner())
