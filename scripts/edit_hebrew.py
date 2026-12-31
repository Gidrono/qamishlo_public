#!/usr/bin/env python3
"""Hebrew editor: rewrite the site's Hebrew next to the English, on this computer only.

    python3 scripts/edit_hebrew.py      then open http://localhost:4174/edit

Saving writes the files in content/ and rebuilds the site. If the build fails, the files are put back.
Story text is not listed, because it has to stay the same as in the app.
"""
import json
import re
import subprocess
import sys
from difflib import SequenceMatcher
from html import escape, unescape
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
PORT = 4174
HOSTS = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
LOCK = Lock()

INLINE = r"(?:[^<]|</?(?:a|strong|small)\b[^>]*>)*?"
BLOCK = re.compile(
    rf'<(?P<tag>h[1-3]|p|li|dt|dd|figcaption|span|a)\b(?P<attrs>[^>]*)>(?P<text>{INLINE})</(?P=tag)>|\balt="(?P<alt>[^"]+)"')
TAG_LABELS = {"h1": "Main heading", "h2": "Heading", "h3": "Small heading", "figcaption": "Caption", "dt": "Plan name",
              "li": "List item", "span": "Story name", "a": "Link"}
STORY_FIELDS = (("seo_title", "Google title"), ("description", "Google description"), ("summary", "Summary"),
                ("cover_alt", "Picture description"), ("context", "About this story"), ("questions", "Question"))


class EditError(Exception):
    pass


# ---------- Formatting: [text](link), **bold**, __small__ instead of HTML tags ----------

def to_plain(html):
    text = re.sub(r'<a href="([^"]*)">(.*?)</a>', r"[\2](\1)", html)
    text = re.sub(r"<strong>(.*?)</strong>", r"**\1**", text)
    return unescape(re.sub(r"<small>(.*?)</small>", r"__\1__", text))


def to_html(text):
    html = escape(text, quote=False)
    html = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: f'<a href="{m[2].replace(chr(34), "&quot;")}">{m[1]}</a>', html)
    html = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html)
    return re.sub(r"__(.+?)__", r"<small>\1</small>", html)


# ---------- Reading the text ----------

def read_json(path):
    return json.loads(path.read_text("utf-8"))


def blocks(html):
    """Every piece of editable text in a page fragment, with a signature used to find its English twin."""
    found = []
    for match in BLOCK.finditer(html):
        before = html[:match.start()]
        image = before[before.rfind("<img"):].split('src="')[-1].split('"')[0]
        if match["alt"] is not None:
            found.append({"span": match.span("alt"), "text": unescape(match["alt"]), "alt": True,
                          "label": "Picture description", "sign": ("alt", image)})
            continue
        raw = match["text"]
        if not raw.strip() or "{{" in raw or to_html(to_plain(raw)) != raw:
            continue
        kind = re.search(r'class="([^"]*)"', match["attrs"])
        tile = match["tag"] in ("a", "span")  # A story tile is recognized by its picture.
        found.append({"span": match.span("text"), "text": to_plain(raw), "alt": False,
                      "label": TAG_LABELS.get(match["tag"], "Text"),
                      "sign": ("tile", image) if tile else (match["tag"], kind[1] if kind else "")})
    return found


def twins(hebrew, english):
    out = [""] * len(hebrew)
    matcher = SequenceMatcher(None, [b["sign"] for b in hebrew], [b["sign"] for b in english], autojunk=False)
    for a, b, size in matcher.get_matching_blocks():
        for i in range(size):
            out[a + i] = english[b + i]["text"]
    return out


def sections():
    pages = read_json(CONTENT / "pages.json")
    names = {"home": "Homepage", "stories": "Stories list", "about": "About", "faq": "Questions page", "bible": "Bible stories page"}
    out = []
    for name, page in pages.items():
        items = [{"id": f"pages/{name}/{key}", "label": label, "en": page["en"][key], "he": page["he"][key]}
                 for key, label in (("title", "Google title"), ("description", "Google description"))]
        hebrew = blocks((CONTENT / "pages" / f"{name}.he.html").read_text("utf-8"))
        english = twins(hebrew, blocks((CONTENT / "pages" / f"{name}.en.html").read_text("utf-8")))
        items += [{"id": f"html/{name}/{i}", "label": b["label"], "en": english[i], "he": b["text"]} for i, b in enumerate(hebrew)]
        out.append({"name": names.get(name, name), "url": "/he" + page["path"], "items": items})
    faq = [{"id": f"faq/{i}/{key}", "label": label + (" (also on homepage)" if item.get("home") else ""),
            "en": to_plain(item["en"][key]), "he": to_plain(item["he"][key])}
           for i, item in enumerate(read_json(CONTENT / "faq.json")) for key, label in (("q", "Question"), ("a", "Answer"))]
    out.append({"name": "Questions and answers", "url": "/he/faq/", "items": faq})
    for path in sorted((CONTENT / "stories").glob("*.json")):
        story = read_json(path)
        hebrew, english = story["languages"].get("he"), story["languages"].get("en", {})
        if not hebrew:
            continue
        items = []
        for key, label in STORY_FIELDS:
            many = isinstance(hebrew[key], list)
            for i, value in enumerate(hebrew[key] if many else [hebrew[key]]):
                source = english.get(key, [] if many else "")
                source = (source[i] if i < len(source) else "") if many else source
                items.append({"id": f"story/{path.stem}/{key}" + (f"/{i}" if many else ""), "label": label, "en": source, "he": value})
        out.append({"name": "Story: " + hebrew["title"], "url": f"/he/stories/{path.stem}/", "items": items})
    ui, items = read_json(CONTENT / "ui.json"), []
    for key, value in ui["he"].items():
        if key in ("dir", "switch", "ios", "android"):
            continue
        items.append({"id": f"ui/{key}", "label": "Used on every page", "en": ui["en"][key], "he": value})
    out.append({"name": "Menu, buttons and labels", "url": "/he/", "items": items})
    return out


# ---------- Saving ----------

def apply(changes):
    """Return {path: new file text} for {id: new Hebrew}."""
    data, fragments = {}, {}

    def load(path):
        return data.setdefault(path, read_json(path))

    for key, text in changes.items():
        kind, *rest = key.split("/")
        if kind == "pages":
            load(CONTENT / "pages.json")[rest[0]]["he"][rest[1]] = text
        elif kind == "faq":
            load(CONTENT / "faq.json")[int(rest[0])]["he"][rest[1]] = to_html(text)
        elif kind == "ui":
            load(CONTENT / "ui.json")["he"][rest[0]] = text
        elif kind == "story":
            version = load(CONTENT / "stories" / f"{rest[0]}.json")["languages"]["he"]
            if len(rest) == 3:
                version[rest[1]][int(rest[2])] = text
            else:
                version[rest[1]] = text
        elif kind == "html":
            fragments.setdefault(rest[0], {})[int(rest[1])] = text
    files = {path: json.dumps(value, ensure_ascii=False, indent=2) + "\n" for path, value in data.items()}
    for name, edits in fragments.items():
        path = CONTENT / "pages" / f"{name}.he.html"
        html = path.read_text("utf-8")
        found = blocks(html)
        for i in sorted(edits, reverse=True):
            start, end = found[i]["span"]
            html = html[:start] + (escape(edits[i]) if found[i]["alt"] else to_html(edits[i])) + html[end:]
        files[path] = html
    return files


def save(changes):
    """changes: {id: {"old": text the editor showed, "new": rewritten text}}"""
    current = {item["id"]: item["he"] for section in sections() for item in section["items"]}
    clean = {}
    for key, change in changes.items():
        text = " ".join(str(change["new"]).split())
        if key not in current:
            raise EditError(f"Unknown text: {key}")
        if current[key] != change["old"]:
            raise EditError("The files changed since you opened the editor. Copy your edits, then reload the page.")
        if not text:
            raise EditError("A Hebrew box is empty. Write something or undo that change.")
        if "{{" in text:
            raise EditError("Text can't contain {{.")
        clean[key] = text
    files = apply(clean)
    before = {path: path.read_text("utf-8") for path in files}
    saved = False
    try:
        for path, text in files.items():
            path.write_text(text, "utf-8")
        build = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_site.py")], capture_output=True, text=True, timeout=90)
        if build.returncode:
            raise EditError("Nothing was saved, because the site check failed:\n" + build.stderr.strip())
        saved = True
    except subprocess.TimeoutExpired:
        raise EditError("Nothing was saved, because the build took too long. Check the internet connection.")
    finally:
        if not saved:
            for path, text in before.items():
                path.write_text(text, "utf-8")
    return len(clean)


# ---------- Server ----------

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def reply(self, status, body, kind="application/json"):
        data = body.encode() if isinstance(body, str) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") not in HOSTS:
            self.reply(403, {"error": "Open this on localhost"})
        elif self.path == "/edit":
            self.reply(200, PAGE, "text/html")
        elif self.path == "/edit/texts":
            with LOCK:
                self.reply(200, sections())
        else:
            super().do_GET()

    def do_POST(self):
        # Only this page may save: other websites can't send this Origin or a JSON body here.
        origin = self.headers.get("Origin", "")
        if (self.path != "/edit/save" or self.headers.get("Host") not in HOSTS or origin[len("http://"):] not in HOSTS
                or self.headers.get("Content-Type") != "application/json"):
            return self.reply(403, {"error": "Not allowed"})
        try:
            changes = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            with LOCK:
                self.reply(200, {"saved": save(changes)})
        except EditError as error:
            self.reply(400, {"error": str(error)})
        except (KeyError, TypeError, ValueError, OSError) as error:
            self.reply(400, {"error": f"Nothing was saved: {error}"})

    def log_message(self, *args):
        pass


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>Hebrew editor</title><link rel="icon" href="/favicon.png">
<link href="https://fonts.googleapis.com/css2?family=Rubik:wght@400;500;700&display=swap" rel="stylesheet">
<style>
:root { --ink: #143a4c; --soft: #47616d; --line: #d5dfe3; --red: #a81f43; --warm: #fff6e4; }
* { box-sizing: border-box; }
body { margin: 0; color: var(--ink); background: #f5f8f9; font: 16px/1.5 Rubik, system-ui, sans-serif; }
header { position: sticky; top: 0; z-index: 2; background: #fff; border-bottom: 1px solid var(--line); padding: 14px 24px; }
.bar, main { max-width: 1240px; margin: auto; }
.bar { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
h1 { font-size: 1.3rem; margin: 0; margin-inline-end: auto; }
select, input, button { font: inherit; min-height: 44px; padding: 8px 14px; border: 1px solid var(--line); border-radius: 10px; background: #fff; color: inherit; max-width: 100%; }
button { cursor: pointer; font-weight: 500; }
#save { background: var(--red); border-color: var(--red); color: #fff; }
button:disabled { opacity: .45; cursor: default; }
#status { max-width: 1240px; margin: 8px auto 0; white-space: pre-wrap; } #status:empty { display: none; }
#status.bad { color: var(--red); font-weight: 500; }
main { padding: 20px 24px 80px; }
.tip { color: var(--soft); margin: 0 0 8px; }
section h2 { display: flex; gap: 16px; align-items: baseline; font-size: 1.25rem; margin: 28px 0 10px; }
section h2 a { font-size: 1rem; font-weight: 400; color: var(--red); }
.row { display: grid; grid-template-columns: 1fr 1.25fr; gap: 6px 24px; padding: 14px 18px; background: #fff; border: 1px solid var(--line); border-bottom-width: 0; }
.row:first-of-type { border-radius: 12px 12px 0 0; } .row:last-child { border-radius: 0 0 12px 12px; border-bottom-width: 1px; }
.row small { grid-column: 1 / -1; color: var(--soft); font-size: .85rem; }
.row p { margin: 0; color: var(--soft); overflow-wrap: anywhere; }
.row textarea { width: 100%; font: 400 1.1rem/1.55 Rubik, sans-serif; color: var(--ink); padding: 8px 12px; border: 1px solid var(--line); border-radius: 10px; resize: none; overflow: hidden; }
textarea:focus, button:focus-visible, select:focus-visible, input:focus-visible { outline: 3px solid #7fb2c6; outline-offset: 1px; }
.changed { background: var(--warm); }
.undo { grid-column: 2; justify-self: end; min-height: 34px; padding: 2px 12px; display: none; } .changed .undo { display: block; }
@media (max-width: 720px) { .row { grid-template-columns: 1fr; } .undo { grid-column: 1; } header { position: static; } }
</style>
</head>
<body>
<header><div class="bar">
  <h1>Hebrew editor</h1>
  <select id="page" aria-label="Page"></select>
  <input id="find" type="search" placeholder="Find text" aria-label="Find text">
  <button id="save" disabled>Save</button>
</div><div id="status" role="status"></div></header>
<main>
  <p class="tip">Rewrite the Hebrew on the right, then press Save. Keep the marks around links [text](address), bold **text** and small __text__.</p>
  <div id="list">Loading…</div>
</main>
<script>
const $ = (id) => document.getElementById(id), edits = new Map();
let data = [];
const say = (text, bad) => { $("status").textContent = text; $("status").className = bad ? "bad" : ""; };
const fit = (box) => { box.style.height = "auto"; box.style.height = box.scrollHeight + 2 + "px"; };
const el = (tag, props, ...kids) => { const node = Object.assign(document.createElement(tag), props); node.append(...kids); return node; };
// Unsaved text is kept in this browser, so closing or reloading the page doesn't lose it.
function keep() {
  const old = new Map(data.flatMap((part) => part.items).map((x) => [x.id, x.he]));
  localStorage.setItem("drafts", JSON.stringify([...edits].map(([id, text]) => [id, old.get(id), text])));
}
function restore() {
  const now = new Map(data.flatMap((part) => part.items).map((x) => [x.id, x.he]));
  for (const [id, old, text] of JSON.parse(localStorage.getItem("drafts") || "[]")) {
    if (now.get(id) === old && !edits.has(id)) edits.set(id, text);
  }
  if (edits.size) say("Your unsaved changes were restored. Press Save to keep them.");
}
function count() {
  $("save").disabled = !edits.size;
  $("save").textContent = edits.size ? `Save ${edits.size} change${edits.size > 1 ? "s" : ""}` : "Save";
}
function row(item) {
  const box = el("textarea", { value: edits.get(item.id) ?? item.he, rows: 1, dir: "rtl", lang: "he" });
  box.setAttribute("aria-label", "Hebrew: " + item.label);
  const undo = el("button", { className: "undo", type: "button", textContent: "Undo" });
  const node = el("div", { className: "row" }, el("small", { textContent: item.label }),
    el("p", { textContent: item.en || "(no matching English)" }), box, undo);
  const update = () => {
    box.value === item.he ? edits.delete(item.id) : edits.set(item.id, box.value);
    node.classList.toggle("changed", edits.has(item.id)); fit(box); count(); keep();
  };
  box.addEventListener("input", update);
  undo.addEventListener("click", () => { box.value = item.he; update(); box.focus(); });
  node.classList.toggle("changed", edits.has(item.id));
  return node;
}
function show() {
  const words = $("find").value.trim().toLowerCase(), list = $("list");
  list.replaceChildren();
  data.forEach((part, i) => {
    if (!words && String(i) !== $("page").value) return;
    const items = part.items.filter((x) => !words || (x.he + " " + x.en + " " + (edits.get(x.id) || "")).toLowerCase().includes(words));
    if (!items.length) return;
    list.append(el("section", {}, el("h2", {}, part.name, el("a", { href: part.url, target: "preview", textContent: "View page" })), ...items.map(row)));
  });
  if (!list.children.length) list.textContent = "No text matches.";
  list.querySelectorAll("textarea").forEach(fit);
}
async function load() {
  data = await (await fetch("/edit/texts")).json();
  const chosen = $("page").value || "0";
  $("page").replaceChildren(...data.map((part, i) => el("option", { value: i, textContent: part.name })));
  $("page").value = chosen; show(); count();
}
async function save() {
  if (!edits.size || $("save").dataset.busy) return;
  const old = new Map(data.flatMap((part) => part.items).map((x) => [x.id, x.he])), sent = new Map(edits);
  const body = JSON.stringify(Object.fromEntries([...sent].map(([id, text]) => [id, { old: old.get(id), new: text }])));
  $("save").dataset.busy = 1; $("save").disabled = true; say("Saving and rebuilding the site…");
  try {
    const reply = await fetch("/edit/save", { method: "POST", headers: { "Content-Type": "application/json" }, body });
    const result = await reply.json();
    if (!reply.ok) throw new Error(result.error);
    for (const [id, text] of sent) if (edits.get(id) === text) edits.delete(id);
    await load(); keep();
    say(`Saved ${result.saved} change${result.saved > 1 ? "s" : ""}. Open “View page” to see the result.`);
  } catch (error) { say(error.message, true); }
  delete $("save").dataset.busy; count();
}
$("page").addEventListener("change", () => { $("find").value = ""; show(); scrollTo(0, 0); });
$("find").addEventListener("input", show);
$("save").addEventListener("click", save);
addEventListener("keydown", (e) => { if ((e.metaKey || e.ctrlKey) && e.key === "s") { e.preventDefault(); save(); } });
addEventListener("resize", () => document.querySelectorAll("textarea").forEach(fit));
addEventListener("beforeunload", (e) => { if (edits.size) e.preventDefault(); });
document.fonts.ready.then(load).then(() => { restore(); show(); count(); }).catch(() => say("Could not load the texts.", true));
</script>
</body>
</html>
"""


if __name__ == "__main__":
    print(f"Hebrew editor: http://localhost:{PORT}/edit   (stop with Ctrl+C)")
    try:
        ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
