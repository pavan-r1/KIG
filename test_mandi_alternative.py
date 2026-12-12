import httpx

url = "https://mandi-api.onrender.com/v1/prices"

params = {
    "state": "Karnataka",
    "commodity": "Tomato"
}

try:
    response = httpx.get(url, params=params, timeout=60)

    print("HTTP Status:", response.status_code)

    if response.status_code == 200:
        data = response.json()
        print("API RESPONSE:")
        print(data)
    else:
        print("Response:", response.text[:1000])

except Exception as e:
    print("Request failed:", type(e).__name__, str(e))
