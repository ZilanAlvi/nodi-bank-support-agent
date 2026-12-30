from __future__ import annotations

import re
from typing import Literal

Language = Literal["en", "bn", "banglish"]
LANGUAGE_NAMES = {
    "en": "English",
    "bn": "Bangla (Bengali script)",
    "banglish": "Banglish (Bangla written in English letters)",
}

_BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_SEPARATORS = str.maketrans({**{c: "-" for c in "\u2010\u2011\u2012\u2013\u2014\u2212"},
                             **{c: " " for c in "\u00a0\u2007\u2009\u202f"}})


def ascii_digits(text: str) -> str:
    return plain_separators(text).translate(_BANGLA_DIGITS)


def plain_separators(text: str) -> str:
    return text.translate(_SEPARATORS)


def compact_digits(text: str) -> str:
    return re.sub(r"(?<=\d)[ \-](?=\d)", "", ascii_digits(text))


_MULTIPLIERS = {
    "lakh": 100_000, "lac": 100_000, "লাখ": 100_000, "লক্ষ": 100_000,
    "hajar": 1_000, "hazar": 1_000, "thousand": 1_000, "হাজার": 1_000,
}
_NUMBER = re.compile(r"(\d+(?:\.\d+)?)(?:\s*(" + "|".join(_MULTIPLIERS) + r"))?", re.IGNORECASE)

AMOUNT = re.compile(r"(?<![A-Za-z\d.])\d[\d,]*(?:\.\d+)?(?:\s*(?:" + "|".join(_MULTIPLIERS) + r"))?", re.IGNORECASE)


def numbers_in(text: str) -> set[float]:
    text = ascii_digits(text)
    text = re.sub(r"\[F\d+\]", " ", text)
    text = re.sub(r"(?m)^\s*\d{1,2}[.)]\s+", " ", text)
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    return {float(value) * _MULTIPLIERS.get(unit.lower(), 1) for value, unit in _NUMBER.findall(text)}


_BANGLISH = set("""
ami amar amake amr apni apnar apnader apnara tumi tomar amra amader ki kii koto kto kobe kokhon kothay kivabe kibhabe
kemne kemon keno kon kake korbo korte korbe koren korun koro kore korsi korchi korechi korlam korar kora hobe hoy hoye
hoyeche hoise hoyna lagbe lage chai chacchi parbo parben pari parchi parbe parina nai nei ache ase asen achen achi
geche gese gesi hariye haraiya theke jonno jonne diye dite dibo diben den dien dorkar bolen bolun bolben bolte janan
jante jante lekha taka-r tk-r thik bhai apu vai accha acha dhonnobad obosshoi ekta ekti ekjon shathe sathe sob shob
khub onek ekhon ekhoni aj kal ajke kalke khulbo khulte khule khola bondho din dine shomoy somoy matro porjonto joma
tola tulte pathano pathate ashte aste ashbe asbe hae hya haa jee na nah kichu keu tar er eta seta oita ota sahajjo
dekhao dekhan dekhaben dekhte dekhi kete keteche niyeche niyechi niye nite nibo niben chara taka pathao pathabo
bolo bolchi bolte shunun ashol tara apnader ektu shudhu ba ebong kintu jodio beshi kom parina parben hocche hochhe
rin sud shud mashik nijer noshto churi joto jodi tahole tarpor age pore moddhe modhye bujhte bujhlam
""".split())
_WEAK = {"den", "age", "taka", "ba", "tara", "niye", "pore", "er", "na", "ache", "kal", "tar", "pari", "kon", "shob", "sob"}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower())


def _bangla_share(text: str) -> float:
    bangla = len(re.findall(r"[\u0980-\u09FF]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    return bangla / (bangla + latin) if bangla + latin else 0.0


def detect_language(text: str, previous: Language | None = None) -> Language:
    if _bangla_share(text) >= 0.3:
        return "bn"
    words = _words(text)
    hits = [word for word in words if word in _BANGLISH]
    strong = [word for word in hits if word not in _WEAK]
    if strong or len(hits) >= 2 or (hits and len(words) <= 2):
        return "banglish"
    if previous and len(words) <= 2:
        return previous
    return "en"


def reply_language_ok(reply: str, expected: Language) -> bool:
    text = re.sub(r"\[F\d+\]", "", reply)
    share = _bangla_share(text)
    if expected == "bn":
        return share >= 0.5
    if share > 0.05:
        return False
    words = _words(text)
    ratio = sum(word in _BANGLISH for word in words) / max(len(words), 1)
    if expected == "banglish":
        return ratio >= 0.08 or len(words) <= 3
    return ratio < 0.08
