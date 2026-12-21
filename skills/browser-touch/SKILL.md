---
name: browser-touch
description: Chrome, Edge, and Brave fast-touch knowledge for URLs, Google Search organic #1 links, tabs, GitHub repos, YouTube, and flight searches.
apps: [chrome.exe, msedge.exe, brave.exe]
priority: 90
---

# Browser Fast-Touch Skill

- **Opening Search Results ("ഫസ്റ്റ് കാണുന്ന വെബ്സൈറ്റ് എടുക്കൂ"):** ALWAYS call `click_website_result(rank=1)` (or `rank=2`, `keyword="..."`). NEVER click gray description paragraphs or Sponsored ads.
- **Fast Search / URL Open:** Call `browser_search(query_or_url=...)` — focuses Chrome, opens a new tab only when needed, focuses address bar (`Ctrl+L`), and loads immediately.
- **GitHub Repos:** After opening `github.com`, use `click_website_result` or `click_text` on the exact repo name (e.g., `click_text("curiofy-3d-reel-maker")`).
- **Flights & Bookings:** If origin/destination/date/passengers are missing, ask briefly in Malayalam first and save via `remember(...)`. Search Google Flights, read actual fares with `read_screen_text()`, and NEVER click Pay/Confirm Booking without verbal permission.
