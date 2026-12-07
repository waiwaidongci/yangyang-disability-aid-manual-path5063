"""Apply source-backed business rules and produce an extractive decision."""
from . import sources


def _base_record(raw, required, optional=()):
    sources.object_(raw, ("title", "excerpt", *required), optional)
    return {"title": sources.text(raw["title"], 180), "excerpt": sources.text(raw["excerpt"], 1800)}


def _query(raw, required, optional=()):
    sources.object_(raw, ("words", *required), optional)
    if not isinstance(raw["words"], str):
        raise ValueError("words must be a string")
    words = sources.text(raw["words"], 160) if raw["words"].strip() else ""
    return {"words": words}


def _choice(value, choices):
    if value not in choices:
        raise ValueError(f"Expected one of {', '.join(choices)}")
    return value


def _list(raw, parser, minimum=1, maximum=24):
    if not isinstance(raw, list) or not minimum <= len(raw) <= maximum:
        raise ValueError(f"Supply between {minimum} and {maximum} list values")
    values = [parser(value) for value in raw]
    if len(set(values)) != len(values):
        raise ValueError("List entries must not be repeated")
    return sorted(values)


def _result(state, handoff, **fields):
    return {"state": state, "handoff": handoff} | fields


def _unavailable():
    return _result("evidence_unavailable", False), []


def _sorted_unique(rows):
    return list({row["source"]: row for row in rows}.values())


def adjudicate(question, candidates, channel, hidden, clock):
    """Reject oversized proofs and enforce provenance for all selected excerpts."""
    outcome, references = decide(question, candidates, channel, hidden, clock)
    if not isinstance(outcome["state"], str) or type(outcome["handoff"]) is not bool:
        raise RuntimeError("Decision state is invalid")
    selected = _sorted_unique(references)
    available = {item["source"]: item for _, item in candidates}
    if any(available.get(item["source"]) != item for item in selected):
        raise RuntimeError("Decision returned a citation outside the eligible sources")
    if len(selected) > 64:
        return _result("proof_too_broad", False, requested_refinement=True), []
    if outcome["handoff"] and not selected:
        raise RuntimeError("An issuable decision requires a source excerpt")
    return outcome, selected


def subject_tokens(record):
    """Return ranked fields with zero-length optional values omitted."""
    return [(value, weight) for value, weight in index_terms(record) if value]

CHANNELS = ("borrower-copy", "intake-desk")
PHASES = ("pickup", "renewal", "return")
STEPS = {
    "pickup": ("reservation", "counter", "receipt"),
    "renewal": ("eligibility", "booking", "confirmation"),
    "return": ("items", "counter", "receipt"),
}


def _locale(raw):
    import re

    value = sources.text(raw, 9).lower()
    if not re.fullmatch(r"[a-z]{2,3}(?:-[a-z]{2}|-[0-9]{3})?", value):
        raise ValueError("Locale uses a language and optional region")
    return value


def validate(raw):
    base = _base_record(raw, ("model", "aliases", "branch", "phase", "language", "step", "instruction", "frequency"))
    phase = _choice(raw["phase"], PHASES)
    return base | {"model": sources.ident(raw["model"]).casefold(),
                   "aliases": _list(raw["aliases"], lambda item: sources.ident(item).casefold(), 0),
                   "branch": sources.ident(raw["branch"]), "phase": phase, "language": _locale(raw["language"]),
                   "step": _choice(raw["step"], STEPS[phase]), "instruction": sources.text(raw["instruction"], 360),
                   "frequency": _choice(raw["frequency"], ("general", "specific"))}


def query(raw):
    value = _query(raw, ("model", "branch", "phase", "language", "fallback"))
    fallback = raw["fallback"]
    if type(fallback) is not bool:
        raise ValueError("Language fallback is a boolean choice")
    return value | {"model": sources.ident(raw["model"]).casefold(), "branch": sources.ident(raw["branch"]),
                    "phase": _choice(raw["phase"], PHASES), "language": _locale(raw["language"]), "fallback": fallback}


def index_terms(record):
    return [(record["model"], 5), (" ".join(record["aliases"]), 3), (record["branch"], 3),
            (record["phase"], 3), (record["step"], 2), (record["instruction"], 1)]


def _locality(question, record):
    wanted, offered = question["language"], record["language"]
    if offered == wanted:
        return 3
    if question["fallback"] and offered.split("-")[0] == wanted.split("-")[0]:
        return 2 if "-" not in offered else 1
    return 0


def match(question, record, clock):
    if (record["phase"], record["branch"]) != (question["phase"], question["branch"]):
        return None
    if question["model"] != record["model"] and question["model"] not in record["aliases"]:
        return None
    locality = _locality(question, record)
    if not locality:
        return None
    return 10 * locality + (record["frequency"] == "specific")


def _path(rows, phase):
    path, cited, gaps, conflicts = [], [], [], []
    for index, step in enumerate(STEPS[phase], 1):
        exact = [(score, item) for score, item in rows if item["record"]["step"] == step]
        if not exact:
            gaps.append(step)
            continue
        weight = max(score for score, _ in exact)
        principal = [item for score, item in exact if score == weight]
        cited.extend(principal)
        instructions = {item["record"]["instruction"] for item in principal}
        if len(instructions) > 1:
            conflicts.append(step)
            continue
        title = principal[0]["record"]["instruction"]
        path.append({"position": index, "step": step, "instruction": title})
    return path, cited, gaps, conflicts


def decide(question, candidates, channel, hidden, clock):
    if channel not in CHANNELS or hidden or not candidates:
        return _unavailable()
    direct = [item for item in candidates if item[1]["record"]["model"] == question["model"]]
    model_rows = direct if direct else candidates
    models = {item[1]["record"]["model"] for item in model_rows}
    if len(models) != 1:
        return _result("model_alias_ambiguous", False), []
    chosen_model = next(iter(models))
    phase = question["phase"]
    locales = sorted({item[1]["record"]["language"] for item in model_rows},
                     key=lambda lang: (-_locality(question, {"language": lang}), lang))
    partial = None
    for locale in locales:
        rows = [row for row in model_rows if row[1]["record"]["language"] == locale]
        path, used, gaps, conflicts = _path(rows, phase)
        if conflicts:
            return _result("instructions_conflict", False, locale=locale, steps=conflicts), _sorted_unique(used)
        if not gaps:
            return _result("guide_ready", True, model=chosen_model, locale=locale, fallback=locale != question["language"],
                           phase=phase, path=path), _sorted_unique(used)
        if partial is None:
            partial = (locale, gaps, used)
    locale, gaps, used = partial
    return _result("instructions_incomplete", False, locale=locale, missing_steps=gaps), _sorted_unique(used)
