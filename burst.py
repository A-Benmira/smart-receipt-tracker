import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

URL = sys.argv[1]
COUNT = int(sys.argv[2]) if len(sys.argv) > 2 else 400


def hit(i):
    try:
        return requests.get(URL, timeout=60).status_code
    except requests.RequestException:
        return 0


start = time.time()
with ThreadPoolExecutor(max_workers=40) as pool:
    codes = list(pool.map(hit, range(COUNT)))

print("200:", codes.count(200), "other:", len(codes) - codes.count(200), f"time: {time.time() - start:.1f}s")
