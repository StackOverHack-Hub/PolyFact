"""Remove forwarding noise without dropping dates or amounts."""
import re
import unicodedata

URL = re.compile(r"(?i)(?:https?://|www\.|wa\.me/|t\.me/)\S+")
EMOJI = re.compile(
    r"[0-9#*]\ufe0f?\u20e3|[\U0001F000-\U0001FAFF\u2600-\u27bf"
    r"\u2190-\u21ff\u2300-\u23ff\ufe0e\ufe0f\u200d\u200b\u2060]"
)
# Limit separators to common phone groupings. "9-11-2025 300 km" is not a phone.
PHONE = re.compile(
    r"(?<!\d)(?:(?:\+?91|0091|0)[ .-]?)?[6-9६-९]"
    r"(?:\d{9}|\d{4}[ .-]\d{5}|\d{2}[ .-]\d{3}[ .-]\d{4}|\d{3}[ .-]\d{3}[ .-]\d{3})(?!\d)"
    r"|(?<!\d)0(?:\d{2}[ -]\d{8}|\d{3}[ -]\d{7})(?!\d)"
    r"|(?<!\d)\+\d{1,3}[- (]*\d{2,4}\)?[- ]*\d{3,4}[- ]*\d{3,4}(?!\d)"
)
BOILERPLATE = re.compile(
    r"(?i)\b(?:forwarded(?:\s+many\s+times)?|(?:please\s+)?(?:share|forward)\s+this"
    r"(?:\s+message)?(?:\s+with\s+everyone)?|a+ge\s+bhejo|jaldi\s+share\s+karo)\b"
    r"|आगे भेजें|आगे भेजो|जल्दी शेयर करो|कई बार फ़ॉरवर्ड किया गया"
)


def clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    for pattern in (URL, EMOJI, PHONE, BOILERPLATE):
        text = pattern.sub(" ", text)
    return " ".join(text.split()).strip(" *~|:!,-–—")
