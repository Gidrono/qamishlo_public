# Qamishlo

Public landing page for **Qamishlo**: narrated Jewish bedtime stories for ages 3 to 9, in English and Hebrew.

Artwork and screenshots in `images/` come from the app. The previous audio-courses design is kept on the
`archive/courses-design-2026-12` branch.

Hosted on **GitHub Pages**. Pushes to `main` publish automatically.

- Site: [https://qamishlo.org](https://qamishlo.org)
- Also: [https://www.qamishlo.org](https://www.qamishlo.org)

## DNS (Azure DNS)

The zone `qamishlo.org` is in resource group `rg-qamishlo-web` (ImprovMX MX/SPF preserved).

- Apex `A` / `AAAA` → GitHub Pages
- `www` `CNAME` → `Gidrono.github.io`
- Mail via ImprovMX (unchanged)

Open `index.html` in a browser, or serve the repo root with any static host.
