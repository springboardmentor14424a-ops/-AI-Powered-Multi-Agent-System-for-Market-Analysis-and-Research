import httpx

import server
import supervisor

output = supervisor.run_supervisor("RELIANCE.NS", "NSE", "", on_progress=lambda rows: None)
sections = output["report"]["sections"]
news = sections["news"].get("result", {})

links = [s.get("link") for s in news.get("stories", [])]
links += [a.get("link") for a in news.get("announcements", [])]
links = [link for link in links if link]

opened = 0
for link in links:
    try:
        response = httpx.get(link, follow_redirects=True, timeout=15,
                             headers={"User-Agent": "Mozilla/5.0"})
        result = str(response.status_code)
        if response.status_code == 200:
            opened += 1
    except httpx.HTTPError:
        result = "no response"
    print(result, link[:90])

print(f"{opened} of {len(links)} links opened")
