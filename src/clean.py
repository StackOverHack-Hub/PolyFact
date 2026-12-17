"""Remove forwarding noise without dropping dates or amounts."""
import re
import string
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
# Python's \b can split an Indic word at a vowel sign. Use actual separators.
SEPARATOR = r"[\s" + re.escape(string.punctuation + "।॥…–—“”‘’«»،؛؟۔") + "]"
WORD_START = rf"(?:^|(?<={SEPARATOR}))"
WORD_END = rf"(?=$|{SEPARATOR})"
BOILERPLATE = re.compile(
    rf"{WORD_START}(?:forwarded(?:\s+many\s+times)?|(?:please\s+)?(?:share|forward)\s+this"
    r"(?:\s+message)?(?:\s+with\s+everyone)?|a+ge\s+bhejo"
    r"|(?:jaldi\s+)?(?:share|forward)\s+(?:karo|pannunga)"
    r"|आगे भेजें|आगे भेजो|जल्दी शेयर करो|कई बार फ़ॉरवर्ड किया गया"
    r"|ফরওয়ার্ড(?:\s+করুন)?|শেয়ার\s+করুন|শ্বেয়াৰ\s+কৰক"
    r"|शेअर\s+करा|शेयर\s+गर्नुहोस्|શેર\s+કરો|ਸ਼ੇਅਰ\s+ਕਰੋ"
    r"|பகிரவும்|ஷேர்\s+செய்யுங்கள்|షేర్\s+చేయండి|ಶೇರ್\s+ಮಾಡಿ"
    r"|ഷെയർ\s+ചെയ്യുക|ସେୟାର\s+କରନ୍ତୁ|(?:شیئر|فارورڈ)\s+کریں"
    rf"){WORD_END}[।۔]?", re.IGNORECASE
)


def clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    for pattern in (URL, EMOJI, PHONE, BOILERPLATE):
        text = pattern.sub(" ", text)
    return " ".join(text.split()).strip(" *~|:!,-–—")
