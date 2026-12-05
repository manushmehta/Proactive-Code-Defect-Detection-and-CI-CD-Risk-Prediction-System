"""Test Gemini using requests library."""
import os, sys, json

# Load .env
env_path = os.path.join(os.path.dirname(__file__), ".env")
with open(env_path) as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())

key = os.environ.get("GEMINI_API_KEY", "")
if not key:
    print("FAIL: No GEMINI_API_KEY in .env")
    sys.exit(1)

import requests

url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent?key={key}"
payload = {
    "contents": [{"parts": [{"text": "Say only: working"}]}],
    "generationConfig": {"temperature": 0.1, "maxOutputTokens": 10},
}

try:
    r = requests.post(url, json=payload, timeout=20)
    print(f"HTTP status: {r.status_code}")
    if r.ok:
        data = r.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        print(f"OK: {text.strip()}")
    else:
        print(f"FAIL: {r.text[:400]}")
except Exception as e:
    print(f"FAIL: {e}")
