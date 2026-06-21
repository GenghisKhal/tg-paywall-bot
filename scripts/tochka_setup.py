"""One-time Tochka setup helper.

With TOCHKA_API_TOKEN set in .env:

  uv run python scripts/tochka_setup.py            # print customerCode + merchantId
  uv run python scripts/tochka_setup.py --webhook https://host/tochka/webhook
                                                   # also register the webhook

Webhook registration needs TOCHKA_CLIENT_ID (shown in ЛК when issuing the token).
"""

import asyncio
import sys

import httpx

from app.config import settings

API = "https://enter.tochka.com/uapi"
HEADERS = {"Authorization": f"Bearer {settings.tochka_api_token}"}


async def main() -> None:
    if not settings.tochka_api_token:
        sys.exit("TOCHKA_API_TOKEN не задан в .env")

    async with httpx.AsyncClient(timeout=30, headers=HEADERS) as client:
        resp = await client.get(f"{API}/open-banking/v1.0/customers")
        resp.raise_for_status()
        customers = resp.json()["Data"]["Customer"]
        print("== Customers ==")
        for c in customers:
            print(f"  customerCode={c.get('customerCode')}  "
                  f"type={c.get('customerType')}  {c.get('fullName', '')}")

        params = {}
        if settings.tochka_customer_code:
            params["customerCode"] = settings.tochka_customer_code
        resp = await client.get(f"{API}/acquiring/v1.0/retailers", params=params)
        if resp.status_code == 200:
            print("== Retailers (интернет-эквайринг) ==")
            for r in resp.json()["Data"].get("Retailer", []):
                print(f"  merchantId={r.get('merchantId')}  status={r.get('status')}  "
                      f"isActive={r.get('isActive')}  {r.get('name', '')}")
        else:
            print(f"!! retailers: HTTP {resp.status_code} — "
                  "интернет-эквайринг ещё не подключён в ЛК?")
            print(resp.text)

        if "--webhook" in sys.argv:
            url = sys.argv[sys.argv.index("--webhook") + 1]
            if not settings.tochka_client_id:
                sys.exit("TOCHKA_CLIENT_ID не задан — нужен для управления вебхуками")
            resp = await client.put(
                f"{API}/webhook/v1.0/{settings.tochka_client_id}",
                json={"webhooksList": ["acquiringInternetPayment"], "url": url},
            )
            print(f"== Webhook registration: HTTP {resp.status_code} ==")
            print(resp.text)


if __name__ == "__main__":
    asyncio.run(main())
