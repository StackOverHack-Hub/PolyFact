"""Collect short publisher excerpts and ratings. Run with python -m src.scrape."""
import json
import re
import time
from collections import Counter
from email.utils import parsedate_to_datetime
from itertools import count, islice
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[1] / "data/factchecks.jsonl"
SESSION = requests.Session()
SESSION.headers["User-Agent"] = "Mozilla/5.0 (compatible; PolyFact/0.1; research fact check index)"
ROBOTS = {}
last_request = 0.0

# These editions have working feeds. Newschecker uses ISO codes in its paths.
EDITIONS = {
    "as": "assamese", "bn": "bangla", "gu": "gujarati", "kn": "kannada",
    "ml": "malayalam", "mr": "marathi", "or": "odia", "pa": "punjabi",
    "ta": "tamil", "te": "telugu", "ur": "urdu",
}
NEWS_CHECKER = ("bn", "mr", "gu", "ta", "ml", "pa", "kn", "as", "ur")
CRESCENDO = ("as", "bn", "gu", "ml", "mr", "or", "ta")
EXTENDED = ("or", "as", "pa", "kn", "ur")


def request(url):
    global last_request
    time.sleep(max(0, last_request + 1 - time.monotonic()))
    last_request = time.monotonic()
    return SESSION.get(url, timeout=35, allow_redirects=False)


def fetch(url, *, robots=False):
    # Count redirects against the same rate limit and check their destination.
    for _ in range(6):
        if not robots and not rules_for(url).can_fetch("PolyFact", url):
            raise PermissionError(f"robots.txt disallows {url}")
        response = request(url)
        if not response.is_redirect:
            if not (robots and response.status_code == 404):
                response.raise_for_status()
            return response
        url = urljoin(url, response.headers["Location"])
    raise requests.TooManyRedirects(url)


def rules_for(url):
    origin = urljoin(url, "/")
    if origin not in ROBOTS:
        response = fetch(origin + "robots.txt", robots=True)
        rules = RobotFileParser()
        if response.status_code == 404:
            rules.allow_all = True
        else:
            rules.parse(response.content.decode("utf-8-sig", errors="replace").splitlines())
        ROBOTS[origin] = rules
    return ROBOTS[origin]


def get(url):
    return fetch(url).content


def html(data):
    return BeautifulSoup(data.decode("utf-8") if isinstance(data, bytes) else data, "lxml")


def plain(tag):
    return " ".join(tag.get_text().split()) if tag else ""


def paragraph(soup):
    for p in soup.find_all("p"):
        text = " ".join(p.get_text(" ", strip=True).split())
        if text and text.casefold() not in ("claim", "claim:"):
            return text[:500]
    return ""


def row(key, source, lang, title, excerpt, verdict, date, url):
    return dict(id=key, source=source, lang=lang, title=title, excerpt=excerpt[:500],
                verdict=verdict.strip(), date=date[:10], url=url)


def single_label(values):
    labels = {v.strip() for v in values if isinstance(v, str) and v.strip()
              and not v.strip().startswith(("http:", "https:"))}
    return labels.pop() if len(labels) == 1 else ""


def claim_review(doc):
    """Read only a ClaimReview's rating, including reviews in a JSON-LD graph."""
    def ratings(node):
        if isinstance(node, list):
            for part in node:
                yield from ratings(part)
        elif isinstance(node, dict):
            types = node.get("@type")
            if types == "ClaimReview" or (isinstance(types, list) and "ClaimReview" in types):
                rating = node.get("reviewRating")
                if isinstance(rating, dict):
                    yield rating.get("alternateName")
            for part in node.values():
                yield from ratings(part)

    labels = []
    for script in doc.select('script[type="application/ld+json"]'):
        try:
            labels.extend(ratings(json.loads(script.get_text())))
        except ValueError:
            continue
    return single_label(labels)


def article_label(url):
    try:
        return claim_review(html(get(url)))
    except (requests.RequestException, PermissionError) as exc:
        print(f"Cannot read rating for {url}: {exc}")
        return ""


def newschecker(lang, since=None):
    base = "https://newschecker.in" + ("" if lang == "en" else f"/{lang}")
    size = 100 if lang in ("hi", "en") else 50
    pages = 2 if size == 100 or lang in EXTENDED else 1
    for post in wp_posts(base, size, since, pages):
        # This REST field supplies the article's ClaimReview alternateName.
        reviews = [r for r in post.get("fact_claim") or [] if r.get("claimreviewed")]
        if not reviews:
            continue  # weekly roundups, not checks of an individual claim
        label = single_label(r.get("assessment") for r in reviews)
        if not label and len(reviews) == 1:
            label = article_label(post["link"])
        title = plain(html(post["title"]["rendered"]))
        excerpt = paragraph(html(post["content"]["rendered"]))
        yield row(f"nc-{post['id']}", "Newschecker", lang, title, excerpt,
                  label, post["date"], post["link"])


def boom_links(lang, since=None):
    base = "https://" + ("hindi" if lang == "hi" else "www") + ".boomlive.in"
    seen = set()
    paths = ("/fact-check/feed", "/fact-check/feed?paged=2", "/fact-check/2", "/fact-check/3")
    for path in paths[:2] if since else paths:
        data = get(base + path)
        if "feed" in path:
            links = [plain(item.link) for item in BeautifulSoup(data, "xml").select("item")
                     if not since or not item.pubDate
                     or parsedate_to_datetime(plain(item.pubDate)).date().isoformat() > since]
        else:
            links = [urljoin(base, a["href"]) for a in html(data).select('a[href*="/fact-check/"]')]
        for link in links:
            if link.startswith(base + "/fact-check/") and re.search(r"-\d+/?$", link) and link not in seen:
                seen.add(link)
                yield link


def boom(lang, since=None):
    for url in boom_links(lang, since):
        try:
            doc = html(get(url))
        except requests.RequestException as exc:
            print(f"Skipping {url}: {exc}")
            continue
        label = claim_review(doc)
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


def regional_feed(source, lang, since=None):
    bangla = source == "BOOM"
    base = ("https://bangla.boomlive.in/fact-check/" if bangla else
            f"https://www.vishvasnews.com/{EDITIONS[lang]}/")
    feed = BeautifulSoup(get(base + ("feed" if bangla else "feed/")), "xml")
    for item in feed.select("item"):
        url = plain(item.link)
        if not url.startswith(base) or (not bangla and "/fact-check-" not in url):
            continue
        key = re.search(r"-(\d+)/?$", url) if bangla else re.search(r"[?&]p=(\d+)", plain(item.guid))
        if not key or not item.pubDate:
            continue
        date = parsedate_to_datetime(plain(item.pubDate)).date().isoformat()
        if since and date <= since:
            continue
        body = item.find("encoded") or item.description
        excerpt = paragraph(html(body.get_text())) if body else ""
        prefix = "boom" if bangla else "vn"
        yield row(f"{prefix}-{lang}-{key[1]}", source, lang, plain(item.title),
                  excerpt, article_label(url), date, url)


def wp_posts(base, size, since=None, pages=1, params=""):
    url = f"{base}/wp-json/wp/v2/posts?per_page={size}{params}"
    if since:
        url += f"&after={since}T23:59:59"
    last_id = None
    for page in count(1):
        try:
            posts = json.loads(get(f"{url}&page={page}"))
        except requests.HTTPError as exc:
            # A full final page can be followed by WordPress's out-of-range response.
            if (page > 1 and exc.response.status_code == 400
                    and exc.response.json().get("code") == "rest_post_invalid_page_number"):
                break
            raise
        if not posts or posts[-1]["id"] == last_id:
            break  # Some installations ignore the page parameter.
        last_id = posts[-1]["id"]
        for post in posts:
            if since and post["date"][:10] <= since:
                continue
            link = urlsplit(post["link"])
            if link.scheme == "https" and link.netloc == urlsplit(base).netloc:
                yield post
        # WordPress lists newest first. Stop at the cutoff even if it ignored "after".
        done = posts[-1]["date"][:10] <= since if since else page >= pages
        if len(posts) < size or done:
            break


def wp_row(post, prefix, source, lang, fallback=""):
    title = plain(html(post["title"]["rendered"]))
    excerpt = paragraph(html(post["content"]["rendered"]))
    label = article_label(post["link"]) or fallback
    return row(f"{prefix}-{lang}-{post['id']}", source, lang, title, excerpt,
               label, post["date"], post["link"])


def crescendo(lang, since=None):
    # Each edition has its own WordPress post IDs. Never use a topic as a rating.
    base = f"https://{EDITIONS[lang]}.factcrescendo.com"
    categories = ("False", "Misleading", "Altered", "Missing Context", "True", "Partly False")
    for post in wp_posts(base, 35, since, pages=2 if lang in EXTENDED else 1):
        classes = post.get("class_list", [])
        if "category-insight" in classes:
            continue
        fallback = single_label(name for name in categories
                                if "category-" + name.lower().replace(" ", "-") in classes)
        item = wp_row(post, "fc", "Fact Crescendo", lang, fallback)
        if item["verdict"]:  # The general posts feed also contains news and explainers.
            yield item


def factly(since=None):
    # Category 308 is Telugu. "Fake News" is the section, not a specific verdict.
    for post in wp_posts("https://factly.in", 35, since, params="&categories=308"):
        if "category-fake-news" not in post.get("class_list", []):
            continue
        review = html(post["content"]["rendered"]).blockquote
        # The publisher highlights the finding at the end of the claim/fact box.
        verdict = re.search(r"(తప్పు|ఫేక్|తప్పుదోవ పట్టిస్తుంది|తప్పుదోవ పట్టించే విధంగా ఉంది)\.?$",
                            plain(review))
        yield wp_row(post, "factly", "Factly", "te", verdict[1] if verdict else "")


def nepal(since=None):
    base = "https://nepalfactcheck.org"
    categories = json.loads(get(base + "/wp-json/wp/v2/categories?per_page=100"))
    labels = {c["id"]: c["name"] for c in categories
              if c["slug"] in ("fake-news", "deceptive-news", "correct-news", "unverified-news")}
    for post in wp_posts(base, 50, since):
        classes = post.get("class_list", [])
        if "category-factcheck" not in classes or "category-explainer" in classes:
            continue
        fallback = single_label(labels.get(c) for c in post["categories"])
        yield wp_row(post, "nfc", "Nepal Factcheck", "ne", fallback)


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


def pib(since=None):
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
    for _ in range(2 if since else 12):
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


def sources(include_original, since=None):
    # The original sample quotas must not truncate a refresh.
    def limit(count):
        return None if since else count

    if include_original:
        for lang in ("hi", "en"):
            yield f"Newschecker {lang}", newschecker(lang, since), limit(160)
        for lang in ("hi", "en"):
            yield f"BOOM {lang}", boom(lang, since), limit(24)
        yield "PIB", pib(since), limit(50)
    for lang in NEWS_CHECKER:
        yield f"Newschecker {lang}", newschecker(lang, since), limit(100 if lang in EXTENDED else 30)
    yield "BOOM bn", regional_feed("BOOM", "bn", since), limit(5)
    for lang in EDITIONS:
        if lang != "kn":
            quota = 8 if lang in ("te", "or") else 3
            yield f"Vishvas News {lang}", regional_feed("Vishvas News", lang, since), limit(quota)
    for lang in CRESCENDO:
        yield f"Fact Crescendo {lang}", crescendo(lang, since), limit(70 if lang in EXTENDED else 4)
    yield "Factly te", factly(since), limit(25)
    yield "Nepal Factcheck ne", nepal(since), limit(30)


def print_counts(rows):
    counts = Counter((r["lang"], r["source"]) for r in rows)
    names = sorted({r["source"] for r in rows})
    print("Language", *names, "Total", "With verdict", sep=" | ")
    for lang in sorted({r["lang"] for r in rows}):
        values = [counts[lang, name] for name in names]
        filled = sum(bool(r["verdict"]) for r in rows if r["lang"] == lang)
        print(lang, *values, sum(values), f"{filled} ({filled / sum(values):.1%})", sep=" | ")
    print(f"Total: {len(rows)} checks")


def main():
    # Keep published IDs, text and row order stable for the index and evaluation.
    existing = OUT.read_text(encoding="utf-8").splitlines() if OUT.exists() else []
    items = {r["id"]: r for r in map(json.loads, existing)}
    urls = {r["url"] for r in items.values()}
    for name, stream, limit in sources(include_original=not items):
        try:
            for item in islice(stream, limit):
                if item["id"] not in items and item["url"] not in urls and item["title"]:
                    items[item["id"]] = item
                    urls.add(item["url"])
        except (requests.RequestException, PermissionError, ValueError, KeyError) as exc:
            print(f"Skipping remaining {name} articles: {exc}")
    if not items:
        raise RuntimeError("No fact-checks collected")
    OUT.parent.mkdir(exist_ok=True)
    with OUT.with_suffix(".tmp").open("w", encoding="utf-8") as out:
        for item in items.values():
            out.write(json.dumps(item, ensure_ascii=False) + "\n")
    OUT.with_suffix(".tmp").replace(OUT)
    print_counts(items.values())


if __name__ == "__main__":
    main()
