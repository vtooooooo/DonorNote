"""Free, offline extraction engine: keyword lexicons, regular expressions and simple rules.

No model, no API, no cost. It is transparent (every field can be traced to a matched
phrase) but it misses indirect phrasing, which is why low-confidence results go to a
human reviewer.
"""
from __future__ import annotations

import re
from datetime import date

from .dates import find_follow_up, strip_dates
from .schema import ContactReportExtraction

INTEREST_CUES = {
    "financial_aid": [r"financial aid", r"scholarship", r"first-generation", r"need-based", r"tuition"],
    "athletics": [r"athletic", r"\bcrew\b", r"rowing", r"boathouse", r"football", r"hockey", r"varsity"],
    "arts": [r"art gallery", r"\bthe arts\b", r"\barts\b", r"theat(?:er|re)", r"music festival", r"concert", r"a cappella", r"\bMFA\b", r"School of Art"],
    "research": [r"research", r"\blab\b", r"professorship"],
    "global_programs": [r"\bglobal\b", r"international", r"abroad"],
    "sustainability": [r"climate", r"clean energy", r"sustainab", r"conservation", r"environmental"],
    "medicine_health": [r"cancer research", r"oncology", r"medical", r"medicine", r"\bhealth\b"],
    "entrepreneurship": [r"entrepreneur", r"start-?up", r"venture", r"founders?\b", r"Tsai CITY", r"accelerator"],
    "library": [r"librar(?:y|ies)", r"Beinecke", r"rare books", r"Sterling"],
    "reunion_events": [r"reunion", r"homecoming"],
    "mentoring": [r"mentor", r"career advice", r"advis(?:e|ing) students"],
}
NEGATION = re.compile(r"\b(?:not|no longer|never|isn't|aren't)\b(?:\W+\w+){0,4}\W*$", re.I)

SCHOOL_CUES = [
    ("School of Engineering & Applied Science", r"School of Engineering(?: & Applied Science)?|\bSEAS\b"),
    ("School of Management", r"School of Management|\bSOM\b"),
    ("School of Medicine", r"School of Medicine"),
    ("School of Public Health", r"School of Public Health"),
    ("School of the Environment", r"School of the Environment"),
    ("School of Music", r"School of Music"),
    ("School of Art", r"School of Art\b"),
    ("Divinity School", r"Divinity School"),
    ("Law School", r"Law School"),
    ("Yale College", r"Yale College|\bYC\b"),
]

DECLINED = [r"will not be giving", r"not (?:going|planning) to give", r"does not plan to give", r"not giving", r"won't give", r"declined to give"]
READY = [r"(?<!not )ready to (?:make|give|commit|lead|pledge)", r"asked (?:us )?(?:for|to (?:send|put together)) (?:a |an )?(?:written |formal )?(?:\w+ )?(?:proposal|pledge)",
         r"committed", r"pledge form", r"make a gift [\w ]*now", r"wants? to (?:fund|endow)", r"asked for the link"]
EXPLORATORY = [r"open to", r"possibl[ey]", r"maybe", r"might (?:consider|revisit)", r"exploring", r"undecided",
               r"talk about a gift", r"not ready to commit yet", r"follow-up meeting in the fall", r"asked about endowed",
               r"(?:may|might|could) (?:revisit|reconsider|consider|think about) (?:a |her |his |their |making a )?(?:gift|giving|pledge)",
               r"revisit (?:a |her |his |their )?(?:gift|giving)"]

NO_CONTACT = [r"do not contact", r"stop calling", r"not reach out", r"no outreach", r"no next step", r"only contact"]
STEP_CUES = [  # checked in this priority order inside one sentence
    ("proposal", r"proposal|pledge form"),
    ("event_invite", r"\binvit(?:e|ation)"),
    ("meeting", r"\bmeet\b|\bmeeting\b|lab visit"),
    ("stewardship_call", r"will call|call (?:him|her|them)|stewardship call|thank-you call|check in"),
]

SENSITIVE = [r"passed away", r"\bdied\b", r"condolence", r"chemotherapy", r"hospice", r"assisted living", r"divorce",
             r"lost (?:his|her|their) job", r"money is tight", r"do not contact", r"stop calling", r"not reach out",
             r"no outreach", r"only contact", r"illness", r"surgery"]

NEGATIVE = [r"frustrat", r"upset", r"disappoint", r"done with", r"lukewarm", r"not sure (?:his|her|their) gift matters", r"plenty of money"]
NEUTRAL = [r"neutral", r"polite but firm", r"undecided"]
POSITIVE = [r"lit up", r"warmly", r"excited", r"enthusiastic", r"\blov(?:e|es|ed)\b", r"enjoy", r"happy", r"passionate", r"pleasant", r"treasure",
            r"interested in", r"wants? to (?:support|fund|mentor|help|endow|make)", r"asked about"]


def _any(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text, re.I) for p in patterns)


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def extract_interests(text: str) -> list[str]:
    found = set()
    for interest, cues in INTEREST_CUES.items():
        for cue in cues:
            for m in re.finditer(cue, text, re.I):
                if not NEGATION.search(text[max(0, m.start() - 40):m.start()]):
                    found.add(interest)
    return sorted(found)


def extract_school(text: str) -> str | None:
    for school, cue in SCHOOL_CUES:
        if re.search(cue, text):
            return school
    return None


def extract_class_year(text: str) -> int | None:
    text = strip_dates(text)
    m = re.search(r"(?:class of\s+|\(|,\s*|\b(?:YC|SOM|crew)\s+)?['\u2019](\d{2})\b", text)
    if m:
        yy = int(m.group(1))
        return 1900 + yy if yy > 30 else 2000 + yy
    for m in re.finditer(r"\b(19[4-9]\d|20[0-2]\d)\b", text):
        return int(m.group(1))
    return None


def extract_gift_signal(text: str) -> tuple[str, bool]:
    for label, cues in (("declined", DECLINED), ("ready", READY), ("exploratory", EXPLORATORY)):
        if _any(cues, text):
            return label, True
    return "none", False


def extract_next_step(text: str) -> tuple[str, bool]:
    if _any(NO_CONTACT, text):
        return "none", True
    for sentence in reversed(_sentences(text)):
        for step, cue in STEP_CUES:
            if re.search(cue, sentence, re.I):
                return step, True
    return "none", False


def extract_sentiment(text: str) -> tuple[str, bool]:
    if _any(NEGATIVE, text):
        return "negative", True
    if _any(NEUTRAL, text):
        return "neutral", True
    if _any(POSITIVE, text):
        return "positive", True
    return "neutral", False


def extract(note: str, meeting_date: date) -> ContactReportExtraction:
    interests = extract_interests(note)
    gift, gift_cue = extract_gift_signal(note)
    step, step_cue = extract_next_step(note)
    sentiment, sent_cue = extract_sentiment(note)
    if not sent_cue and gift in ("ready", "exploratory"):
        sentiment = "positive"  # engaging about a gift without a negative cue reads as positive
    # Confidence = share of the four judgment fields backed by an explicit cue.
    cues = [bool(interests), gift_cue, step_cue, sent_cue]
    confidence = round(0.4 + 0.15 * sum(cues), 2)
    summary = (f"{sentiment.capitalize()} interaction. Interests: {', '.join(interests) or 'none noted'}. "
               f"Gift signal: {gift}. Next step: {step.replace('_', ' ')}.")
    return ContactReportExtraction(
        interests=interests,
        school=extract_school(note),
        class_year=extract_class_year(note),
        sentiment=sentiment,
        gift_signal=gift,
        next_step=step,
        follow_up_date=find_follow_up(note, meeting_date),
        sensitive=_any(SENSITIVE, note),
        summary=summary,
        confidence=confidence,
    )


# --- cue-gap checks -----------------------------------------------------------------------
# Language that *should* have produced a value. If the cue is present but the field came back
# empty, the record is sent to a person instead of being trusted.
FOLLOW_UP_CUES = [r"follow[- ]?up", r"check in", r"touch base", r"reconnect", r"circle back"]
GIFT_CUES = [r"\bgift", r"\bgiv(?:e|ing)\b", r"donat", r"pledge", r"revisit"]
VAGUE_TIMING = [r"\bnext (?:spring|summer|fall|autumn|winter|year|month|semester)\b",
                r"\bin the (?:spring|summer|fall|autumn|winter)\b", r"\bafter the (?:spring|summer|fall|holidays)\b",
                r"\blater (?:this|in the) year\b"]


def cue_gaps(note: str, x: ContactReportExtraction) -> list[str]:
    gaps = []
    follow_cue = _any(FOLLOW_UP_CUES, note)
    if follow_cue and x.follow_up_date is None:
        gaps.append("follow-up mentioned but no date was extracted")
    if follow_cue and x.next_step == "none" and not _any(NO_CONTACT, note):
        gaps.append("follow-up mentioned but no next step was extracted")
    if _any(GIFT_CUES, note) and x.gift_signal == "none":
        gaps.append("gift language found but no gift signal was set")
    if _any(VAGUE_TIMING, note) and x.follow_up_date is None:
        gaps.append("vague timing (e.g. 'next spring'): set a date")
    return gaps
