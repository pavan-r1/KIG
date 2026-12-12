import os
import time
import httpx
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("DATA_GOV_API_KEY")
resource_id = os.getenv(
    "DATA_GOV_RESOURCE_ID",
    "9ef84268-d588-465a-a308-a864a43d0070"
)

if not api_key:
    print("ERROR: API key not found in .env")
    raise SystemExit(1)

url = f"https://api.data.gov.in/resource/{resource_id}"

params = {
    "api-key": api_key,
    "format": "json",
    "limit": 5
}

timeout = httpx.Timeout(
    connect=20,
    read=90,
    write=20,
    pool=20
)

for attempt in range(1, 4):
    print(f"\nAttempt {attempt}/3...")

    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.get(url, params=params)

        print("HTTP Status:", response.status_code)

        if response.status_code == 200:
            data = response.json()

            print("\nAPI connection successful!")
            print("Total records:", data.get("total"))
            print("Returned records:", data.get("count"))

            for record in data.get("records", []):
                print("-" * 40)
                print("State:", record.get("state"))
                print("District:", record.get("district"))
                print("Market:", record.get("market"))
                print("Commodity:", record.get("commodity"))
                print("Arrival Date:", record.get("arrival_date"))
                print("Modal Price:", record.get("modal_price"))

            break

        print("Response:", response.text[:1000])

    except httpx.TimeoutException:
        print("Request timed out.")

    except httpx.RequestError as exc:
        print("Connection error:", type(exc).__name__)

    if attempt < 3:
        print("Waiting 5 seconds before retry...")
        time.sleep(5)

else:
    print("\nAPI unavailable after 3 attempts.")
