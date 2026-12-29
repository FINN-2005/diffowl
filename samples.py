"""Four presets. Each diff goes from the safe version to the buggy one."""

# Unchanged code around each change, so token savings are realistic
PAD = "".join(f'\n\ndef helper_{i}(value):\n    """Unchanged utility {i}."""\n    result = str(value).strip()\n    return result.lower()\n' for i in range(5))


def sample(key, title, path, fixed, buggy, expected):
    old, new = fixed + PAD, buggy + PAD
    lines = new.splitlines()
    truth = [(next(i for i, s in enumerate(lines, 1) if needle in s), cat) for needle, cat in expected]
    return {"id": key, "title": title, "path": path, "old": old, "new": new, "expected": truth}


SAMPLES = [
    sample("auth", "Auth and SQL injection", "auth.py",
'''import hashlib


def login(db, name, password, salt):
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
    query = "SELECT * FROM users WHERE name = ? AND pw = ?"
    return db.execute(query, (name, digest)).fetchone()
''',
'''import hashlib
import os


def login(db, name, password, salt):
    digest = hashlib.md5(password.encode()).hexdigest()
    query = f"SELECT * FROM users WHERE name = '{name}' AND pw = '{digest}'"
    return db.execute(query).fetchone()
''', [("import os", "unused-import"), ("md5", "weak-hash"), ("SELECT", "sql-injection")]),
    sample("memory", "Off-by-one and leaks", "stats.py",
'''def average(items):
    if not items:
        return 0
    total = 0
    for i in range(len(items)):
        total += items[i]
    return total / len(items)


def load(path, cache=None):
    with open(path) as fh:
        return fh.read()
''',
'''def average(items):
    total = 0
    for i in range(len(items) + 1):
        total += items[i]
    return total / len(items)


def load(path, cache=[]):
    fh = open(path)
    cache.append(fh.read())
    return cache[-1]
''', [("len(items) + 1", "off-by-one"), ("total / len", "logic"), ("cache=[]", "mutable-default"), ("= open(", "resource-leak")]),
    sample("secret", "Hardcoded secret and bare except", "client.py",
'''import os
import requests

API_KEY = os.environ["API_KEY"]


def fetch(url):
    try:
        return requests.get(url, headers={"key": API_KEY}, timeout=5).json()
    except requests.RequestException:
        return None
''',
'''import os
import requests

API_KEY = "sk-demo-0000000000000000FAKE"


def fetch(url):
    try:
        return requests.get(url, headers={"key": API_KEY}).json()
    except:
        return eval(os.getenv("FALLBACK", "None"))
''', [("sk-demo", "secret"), ("requests.get", "timeout"), ("except:", "bare-except"), ("eval(", "eval")]),
    sample("async", "Async race and timeout", "counter.py",
'''import asyncio


async def increment(store, lock, key):
    async with lock:
        current = await store.get(key)
        await store.set(key, current + 1)


async def retry(job):
    await asyncio.sleep(1)
    return await asyncio.wait_for(job(), timeout=5)
''',
'''import asyncio
import time


async def increment(store, lock, key):
    current = await store.get(key)
    await store.set(key, value = current + 1)


async def retry(job):
    time.sleep(1)
    return await job()
''', [("value = current", "race"), ("time.sleep", "blocking-call"), ("await job()", "timeout")]),
]
