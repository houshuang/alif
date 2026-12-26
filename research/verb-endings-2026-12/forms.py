"""The verb table: every doer × receiver of the builder."""
from content import PRONOUN, RECEIVERS, SAME_PERSON, VERBS


def spec(verb: str) -> dict:
    from explain import EXTRA_VERBS
    return VERBS.get(verb) or EXTRA_VERBS[verb]


def form(verb: str, tense: str, doer: str, receiver: str) -> str | None:
    if receiver in SAME_PERSON.get(doer, ()):
        return None
    stem = spec(verb)[tense][doer]
    alone, joined = stem if isinstance(stem, tuple) else (stem, stem)
    if receiver == "nobody":
        return alone
    pronoun = PRONOUN[receiver]
    if joined.rstrip("}").endswith("\u0650"):  # سَمِعْتِ + ـهُ → ـهِ
        pronoun = {"هُ": "هِ", "هُمْ": "هِمْ"}.get(pronoun, pronoun)
    return f"{joined}{{r|{pronoun}}}"


def english(verb: str, tense: str, doer: str, receiver: str) -> str:
    v = spec(verb)
    word = v["past_en"] if tense == "past" else v["s_en"] if doer in ("he", "she") else v["base_en"]
    return f"{doer} {word}" + ("" if receiver == "nobody" else f" {receiver}")


def table() -> dict[str, str]:
    return {f"{v}|{t}|{d}|{r}": f for v in VERBS for t in ("past", "present") for d in VERBS[v][t]
            for r in RECEIVERS if (f := form(v, t, d, r))}
