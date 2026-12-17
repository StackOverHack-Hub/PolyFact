"""Collect short publisher excerpts and ratings. Run with python -m src.scrape."""
import json
import re
import time
from itertools import islice
from pathlib import Path
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[1] / "data/factchecks.jsonl"
SESSION = requests.Session()
SESSION.headers["User-Agent"] = "Mozilla/5.0 (compatible; PolyFact/0.1; research fact check index)"
ROBOTS = {}
last_request = 0.0


def request(url):
    global last_request
    time.sleep(max(0, last_request + 1 - time.monotonic()))
    last_request = time.monotonic()
    return SESSION.get(url, timeout=35)


def get(url):
    origin = urljoin(url, "/")
    if origin not in ROBOTS:
        response = request(origin + "robots.txt")
        rules = RobotFileParser()
        if response.status_code == 404:
            rules.allow_all = True
        else:
            response.raise_for_status()
            rules.parse(response.text.splitlines())
        ROBOTS[origin] = rules
    if not ROBOTS[origin].can_fetch("PolyFact", url):
        raise PermissionError(f"robots.txt disallows {url}")
    response = request(url)
    response.raise_for_status()
    return response.content


def html(data):
    return BeautifulSoup(data.decode("utf-8") if isinstance(data, bytes) else data, "lxml")


def plain(tag):
    return " ".join(tag.get_text().split()) if tag else ""


def paragraph(soup):
    return next((plain(p)[:500] for p in soup.find_all("p") if plain(p)), "")


def row(key, source, lang, title, excerpt, verdict, date, url):
    return dict(id=key, source=source, lang=lang, title=title, excerpt=excerpt[:500],
                verdict=verdict.strip(), date=date[:10], url=url)


def newschecker(lang):
    base = "https://newschecker.in" + ("/hi" if lang == "hi" else "")
    for page in (1, 2):
        posts = json.loads(get(f"{base}/wp-json/wp/v2/posts?per_page=100&page={page}"))
        for post in posts:
            # WordPress exposes the structured ClaimReview rating directly.
            reviews = post.get("fact_claim") or []
            if not any(r.get("claimreviewed") for r in reviews):
                continue  # weekly roundups, not checks of an individual claim
            labels = {r["assessment"] for r in reviews if r.get("assessment")}
            title = plain(html(post["title"]["rendered"]))
            excerpt = paragraph(html(post["content"]["rendered"]))
            yield row(f"nc-{post['id']}", "Newschecker", lang, title, excerpt,
                      labels.pop() if len(labels) == 1 else "", post["date"], post["link"])


def boom_links(lang):
    base = "https://" + ("hindi" if lang == "hi" else "www") + ".boomlive.in"
    seen = set()
    for path in ("/fact-check/feed", "/fact-check/feed?paged=2", "/fact-check/2", "/fact-check/3"):
        data = get(base + path)
        if "feed" in path:
            links = [plain(t) for t in BeautifulSoup(data, "xml").select("item link")]
        else:
            links = [urljoin(base, a["href"]) for a in html(data).select('a[href*="/fact-check/"]')]
        for link in links:
            if link.startswith(base + "/fact-check/") and re.search(r"-\d+/?$", link) and link not in seen:
                seen.add(link)
                yield link


def boom(lang):
    for url in boom_links(lang):
        try:
            doc = html(get(url))
        except requests.RequestException as exc:
            print(f"Skipping {url}: {exc}")
            continue
        label = ""
        for script in doc.select('script[type="application/ld+json"]'):
            try:
                data = json.loads(script.get_text())
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("@type") == "ClaimReview":
                label = data.get("reviewRating", {}).get("alternateName", "")
                break
        if not label:
            for block in doc.select(".claim-value"):
                if "Fact Check" in plain(block.select_one(".heading")):
                    label = plain(block.select_one(".value"))
        article = doc.select_one("article")
        published = doc.select_one('meta[property="article:published_time"]')
        if article and published and doc.h1:
            key = url.rstrip("/").rsplit("-", 1)[-1]
            yield row("boom-" + key, "BOOM", lang, plain(doc.h1), paragraph(article),
                      label, published["content"], url)


def pib_claim(title):
    """Keep the quoted claim when it stands alone without the introductory clause."""
    title = " ".join(title.split()).lstrip("🚨❌💻⚠️📢 ").replace("*", "")
    title = re.sub(r"^(?:दावा|claim)\s*:\s*", "", title, flags=re.I)
    parts = re.split(r"\bclaim(?:s|ed|ing)? that,? |with the claim (?:that )?|falsely claim "
                     r"|दावा किया (?:जा रहा|गया) है कि ", title, maxsplit=1, flags=re.I)
    if len(parts) == 2 and not re.match(r"(it|he|she|they|this|that|these|those)\b", parts[1], re.I):
        title = parts[1].split(", urging recipients to ")[0]
    return re.sub(r" +([.,।])", r"\1", title)


def pib_post(body, date, url):
    for br in body.select("br"):
        br.replace_with("\n")
    # The post starts with the circulated claim. Its first fact-check paragraph
    # follows the hashtag. Ignore generic cyber safety tips and promotions.
    parts = re.split(r"#PIBFactCheck\s*:?", body.get_text(), maxsplit=1, flags=re.I)
    if len(parts) != 2:
        return None
    claim = [line.strip() for line in parts[0].splitlines() if len(line.strip()) > 45]
    finding = [line.strip(" ❌✅▶️🔹") for line in parts[1].splitlines() if line.strip()]
    if not claim or not finding:
        return None
    verdict = re.search(r"\b(?:deepfake|fake|false|misleading|altered)\b|फर्जी|फ़र्ज़ी|फर्ज़ी|भ्रामक|गलत",
                        finding[0], re.I)
    if not verdict:
        return None
    title = pib_claim(claim[0])
    lang = "hi" if re.search("[अ-ह]", title) else "en"
    excerpt = re.sub(r"🔗?https?://\S+", "", " ".join(finding[:2])).strip()
    excerpt = " ".join(excerpt.split()).lstrip("🚨❌💻⚠️📢🔸⏩➡🚫 ")
    return row("pib-" + url.rsplit("/", 1)[-1], "PIB Fact Check", lang, title,
               excerpt, verdict[0], date, url)


def pib():
    # PIB's HTML can contain only an X widget. Its FAQ lists the official
    # Telegram channel: https://www.pib.gov.in/FAQ_fact.aspx?lang=1&reg=3
    for lang in (1, 2):
        page = html(get(f"https://pib.gov.in/factcheck.aspx?reg=3&lang={lang}"))
        for tweet in page.select("blockquote.twitter-tweet"):
            link = tweet.select_one('a[href*="PIBFactCheck/status/"]')
            if link and tweet.p:
                item = pib_post(tweet.p, plain(link), link["href"].split("?")[0])
                if item:
                    yield item
    url = "https://t.me/s/PIB_FactCheck"
    for _ in range(12):
        doc = html(get(url))
        for post in reversed(doc.select('[data-post^="PIB_FactCheck/"]')):
            body = post.select_one(".tgme_widget_message_text")
            stamp = post.select_one("time[datetime]")
            if body and stamp and not post.select_one(".tgme_widget_message_forwarded_from"):
                item = pib_post(body, stamp["datetime"], "https://t.me/" + post["data-post"])
                if item:
                    yield item
        older = doc.select_one("a[data-before]")
        if not older:
            break
        url = urljoin(url, older["href"])


def main():
    items = {}
    for stream, limit in [(newschecker("hi"), 160), (newschecker("en"), 160),
                          (boom("hi"), 24), (boom("en"), 24), (pib(), 50)]:
        for item in islice(stream, limit):
            items[item["id"]] = item
        print(f"Collected {len(items)} checks")
    OUT.parent.mkdir(exist_ok=True)
    with OUT.with_suffix(".tmp").open("w", encoding="utf-8") as out:
        for item in items.values():
            out.write(json.dumps(item, ensure_ascii=False) + "\n")
    OUT.with_suffix(".tmp").replace(OUT)


if __name__ == "__main__":
    main()
