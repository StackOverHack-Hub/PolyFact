"""Similarity bands describe the match. Verdicts come only from publishers."""
import json
import re
import unicodedata

from src.clean import WORD_END, WORD_START, clean
from src.index import DATA

file = DATA / "thresholds.json"
thresholds = json.loads(file.read_text()) if file.exists() else {}
HIGH = thresholds.get("HIGH", 0.80)
LOW = thresholds.get("LOW", 0.65)
MARGIN = 0.0  # hi/en copies of one fact-check score almost equal, so a margin rule wrongly hid true matches


def band(top_score: float, second_score: float) -> str:
    if top_score >= HIGH and top_score - second_score >= MARGIN:
        return "Fact-check found"
    if top_score >= LOW:
        return "Possibly related"
    return "No fact-check found"


# Rule-based mismatch cues inspired by BahuBhasha-Claim-Match:
# https://github.com/AARAV-git/BahuBhasha-Claim-Match
NEGATION = re.compile(
    rf"(?:{WORD_START}(?:not|no|never|fake|false|nahin?|nhi|nai|jhooth|farzi"
    r"|नहीं|नही|झूठ|फर्जी|फ़र्ज़ी|फेक|फ़ेक|गलत|ग़लत"
    r"|না|নয়|মিথ্যা|নহয়|ভুৱা|नाही|खोटे|होइन|छैन"
    r"|નથી|ખોટું|ਨਹੀਂ|ਝੂਠ|ନୁହେଁ|ମିଥ୍ୟା|نہیں|جھوٹ"
    r"|இல்லை|பொய்|కాదు|లేదు|అబద్ధం|ಇಲ್ಲ|ಸುಳ್ಳು|അല്ല|ഇല്ല|വ്യാജ"
    rf")|n['’]t){WORD_END}"
)
MONTHS = (
    "jan january जनवरी", "feb february फरवरी फ़रवरी", "mar march मार्च",
    "apr april अप्रैल", "may मई", "jun june जून", "jul july जुलाई",
    "aug august अगस्त", "sep sept september सितंबर सितम्बर", "oct october अक्टूबर",
    "nov november नवंबर नवम्बर", "dec december दिसंबर दिसम्बर",
)
MONTH = {name: i for i, names in enumerate(MONTHS, 1) for name in names.split()}
MONTH_WORD = "|".join(sorted(MONTH, key=len, reverse=True))
DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
NAMED_DATE = re.compile(
    rf"(?<!\w)(?:{DAY}\s+({MONTH_WORD})|({MONTH_WORD})\s+{DAY})(?!\w)(?:,?\s+(\d{{4}}))?"
)
DATE = re.compile(r"(?<!\d)(\d{1,4})[-/.](\d{1,2})[-/.](\d{2,4})(?!\d)")


def cues(text):
    text = "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in clean(text).casefold())
    # Compare day-month-year dates with their ISO and cross-script equivalents.
    dates = {(int(d1 or d2), MONTH[m1 or m2], int(y or 0))
             for d1, m1, m2, d2, y in NAMED_DATE.findall(text)}
    text = NAMED_DATE.sub(" ", text)
    for first, month, last in DATE.findall(text):
        day, year = (last, first) if len(first) == 4 else (first, last)
        dates.add((int(day), int(month), int(year)))
    months = {MONTH[t] for t in re.findall(r"[a-z]+|[\u0900-\u0963]+", text) if t in MONTH}
    text = re.sub(r"(?<=\d),(?=\d)", "", DATE.sub(" ", text))
    years = set(re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", text))
    numbers = set(re.findall(r"\d+(?:\.\d+)?", text)) - years
    return numbers, (dates, months, years), bool(NEGATION.search(text))


def warnings(query, claim):
    a, b = cues(query), cues(claim)
    messages = ["Numbers differ", "Dates or years differ", "Negation differs"]
    return [label for label, x, y in zip(messages, a, b) if x != y]


def match(engine, query):
    hits = engine.search([query])[0]
    top = hits[0][1] if hits else -1
    status = band(top, hits[1][1] if len(hits) > 1 else -1)
    cards = []
    for i, score in hits:
        if score < LOW:
            break
        row = engine.rows[i]
        cards.append({**row, "score": round(score, 4),
                      "band": status if not cards else "Possibly related",
                      "warnings": warnings(query, row["title"])})
    return {"band": status, "results": cards}
