"""High precision topic routing for a small, bounded policy corpus."""

import re

from .data import NOW, load, normalize, pick

# Topic cues supplement exact questions. Never match on 'session' or 'coach' alone.
CUES = {
    "F001": r"what is (the )?alcovia|program(?:me)? overview|what (?:is|does) (?:the )?program(?:me)?|age (group|range|limit)|who can join|how old|about alcovia",
    "F004": r"duration|how long|length|how many minutes",
    "F005": r"miss(ed|ing|es)? (?:my |the |a |an |mentor )*sessions?|no show|absent",
    "F006": r"contact|reach|message|coach tab|reply|respond",
    "F007": r"progress reports?|parent reports?|updates? for parents|parents? (receive|get) (updates|progress)",
    "F008": r"download|install|app link",
    "F009": r"workshops?",
    "F010": r"(change|switch|replace|different|new|swap) (my |the |a )?mentors?|mentor (change|switch|replacement)",
    "F011": r"paus(e|ed|ing)|freeze|put on hold|exam break",
    "F012": r"roadmaps?|milestones?|personal plan",
    "F013": r"progress|tracking",
    "F014": r"payments?|pay|upi|instal+ments?|banking|cards?",
    "F015": r"siblings?|second child|family discount|two children",
    "F016": r"winter|holidays?|christmas|new year|december break|blackout",
    "F017": r"reschedul\w*|notice|postpone|move|shift|change (my |a |the )?(mentor )?(session|booking|appointment|time)",
    "F018": r"refund\w*|money back",
    "F019": r"privacy|data|personal information",
    "F020": r"retention|renewal|coach discount|discount can (a )?coach",
    "F021": r"escalat\w*|sla",
    "F022": r"whatsapp|support hours|support timings",
    "F023": r"certificat\w*|portfolio",
    "F024": r"universit\w*|college|admissions?|applications?",
}


def current(rows):
    by_question = {}
    for faq in sorted(rows, key=lambda f: f["updated_at"]):
        if faq["updated_at"] <= NOW.date().isoformat():
            by_question[normalize(faq["question"])] = faq
    return list(by_question.values())


FAQS = current(load("faqs"))


def search(query, role):
    q = " ".join(re.findall(r"\w+", normalize(query).replace("_", " ")))
    if not q:
        return []
    matches = []
    for faq in FAQS:
        if faq["audience"] != "all" and not (
            role == "coach" and faq["audience"] == "internal"
        ):
            continue
        key = faq["faq_id"]
        question = " ".join(re.findall(r"\w+", normalize(faq["question"])))
        if q == question:
            return [pick(faq, "faq_id question answer updated_at")]
        if not re.search(r"\b(?:" + CUES.get(key, r"(?!)") + r")\b", q):
            continue
        if key == "F004" and (
            not re.search(r"session|mentor|check in", q)
            or re.search(r"change|switch|reschedul|replace", q)
        ):
            continue
        if key == "F006" and "coach" not in q:
            continue
        if key == "F013" and "report" in q:
            continue
        if (
            key == "F017"
            and re.search(r"\b(move|shift|notice|postpone)\b", q)
            and not re.search(
                r"session|booking|appointment|reschedul|how much notice", q
            )
        ):
            continue
        score = len(set(q.split()) & set(question.split()))
        matches.append((score, faq))
    return [
        pick(f, "faq_id question answer updated_at")
        for _, f in sorted(matches, key=lambda pair: -pair[0])
    ][:3]
