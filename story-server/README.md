# The design story server

A small function that writes the studio's optional design story with Claude Haiku (`claude-haiku-5-5`), about
100 words from the summary the studio already shows. The studio sends only that summary, and only when the visitor
asks for a story; the drawing never leaves the browser.

Deploy it on Vercel as its own project with this folder (`story-server/`) as the root directory, then set:

- `ANTHROPIC_API_KEY`: a key from a Claude Console workspace that has a monthly spend limit (the real cap).
- `ALLOWED_ORIGINS` (optional): the pages that may ask, comma-separated. Default `https://apartment.kamelnabil.com`.
- `DAILY_CAP` (default 300) and `PER_IP_HOUR` (default 6): limits kept by each running copy of the function.

Then give the studio its address: the repository variable `STORY_URL` (Settings → Secrets and variables → Actions →
Variables), e.g. `https://<project>.vercel.app/api/story`. Without it the studio shows no story button.

`node test.mjs` checks the request handling with a stand-in for the model (no key, no cost).
