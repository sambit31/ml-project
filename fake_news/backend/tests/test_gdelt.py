
import asyncio
import httpx

async def test_gdelt():
    url = "https://api.gdeltproject.org/api/v2/doc/doc"

    params = {
        "query": "India space mission",
        "mode": "ArtList",
        "format": "json",
        "maxrecords": 5,
        "sort": "DateDesc",
        "timespan": "3m",
    }

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(url, params=params)

        print("HTTP Status:", response.status_code)
        print("Response body:")
        print(response.text[:2000])

asyncio.run(test_gdelt())
