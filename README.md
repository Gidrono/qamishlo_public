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

## Building the pages

The homepage, stories, questions and about pages, in English and Hebrew, and `sitemap.xml` are generated.
Edit `content/`, not the generated HTML. `privacy/`, `terms/`, `school/` and `robots.txt` are edited by hand.

```bash
python3 scripts/build_site.py
python3 -m http.server 4173
```

The script needs only Python 3.9 or newer. It reads the app's public catalog to learn which stories are
published and free, checks every page, and writes nothing if a check fails.

- `content/stories/<slug>.json`: one file per story page, both languages
- `content/pages.json` and `content/pages/`: titles, descriptions and text of the other pages
- `content/faq.json`: questions and answers; `"home": true` also shows one on the homepages
- `content/ui.json`: the app name, menu, buttons and labels in each language
- `images/covers/`: covers from the app, named by catalog slug

### Rewriting the Hebrew

```bash
python3 scripts/edit_hebrew.py
```

Open http://localhost:4174/edit. It shows the English beside the Hebrew. Saving updates `content/` and rebuilds
the site on this computer; commit the result to publish it. Story text is left out because it must match the app.

### Adding a story

1. Publish it in the app first. A new story shows up on the stories page at the next build, without a link.
2. Run `python3 scripts/build_site.py`. It also downloads the cover of a new story.
3. To give it a page, add `content/stories/<slug>.json`, using an existing file as the model. Set `"approved": true`
   only once Gidi has approved the story and the page text. For each language include `title` (exactly as in the
   app), `seo_title`, `description`, `summary`, `cover_alt`, `context`, `questions` and one of:
   - `text`: the full story as a list of paragraphs, **only if the story is free in that language**
   - `preview`: a separate 100 to 150 word summary, for paid stories
4. Add a Bible story to `content/pages/bible.en.html` and `bible.he.html`. The build reminds you if one is missing.
5. Build, open a pull request, and merge after Gidi approves it.

This repository is public, so never commit the full text of a paid story, even briefly. If a free story becomes
paid, the build fails until its `text` is replaced with a `preview`. Git history and caches may still hold the old
text. If a story leaves the app, the build says so and deletes its page.
