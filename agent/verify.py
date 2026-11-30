"""Anti-hallucination check: does every number in the answer come from a tool result?

After the agent answers, we pull the numbers out of its text and look for each one
among the numbers in this conversation's evidence (tool results). A number that
matches nothing is flagged, so the user knows to treat it with care.

What we match:
- "1,530,714.32", "-2,192.86", "+110.6%", "30.44%" against raw values, allowing for
  rounding to the number of decimals shown (110.6 matches 110.62).
- Short forms "1.53M", "466K" against raw values with the matching precision.
- A number matches its absolute value too ("fell by 2,192.86" vs -2192.86).

What we skip (not business figures): evidence ids like [E3], dates and years,
small whole numbers below 100 ("top 5", "3 actions"), and "4K"-style names.
"""

import re
from dataclasses import dataclass, field

NUMBER = re.compile(
    r"(?<![\w.\-/])([+\-−]?\d{1,3}(?:,\d{3})+(?:\.\d+)?|[+\-−]?\d+(?:\.\d+)?)(\s*%|[KMB]\b)?",
)
DATE = re.compile(r"\b\d{4}-\d{2}(?:-\d{2})?\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b")
EVIDENCE_ID = re.compile(r"\[E(\d+)\]")
SCALE = {"K": 1e3, "M": 1e6, "B": 1e9}


@dataclass
class Verification:
    checked: int = 0                                  # numbers we looked at
    unverified: list[str] = field(default_factory=list)  # numbers not found in any evidence
    unknown_citations: list[str] = field(default_factory=list)  # [E#] that do not exist

    @property
    def ok(self) -> bool:
        return not self.unverified and not self.unknown_citations


def evidence_numbers(evidence: dict) -> list[float]:
    """Every number inside the tool results (nested dicts and lists)."""
    found: list[float] = []

    def walk(value):
        if isinstance(value, bool):
            return
        if isinstance(value, (int, float)):
            found.append(float(value))
        elif isinstance(value, dict):
            for v in value.values():
                walk(v)
        elif isinstance(value, (list, tuple)):
            for v in value:
                walk(v)

    for item in evidence.values():
        walk(item.get("result"))
    return found


def extract_numbers(text: str) -> list[tuple[str, float, float]]:
    """(original text, value, tolerance) for every business number in the text."""
    text = EVIDENCE_ID.sub(" ", DATE.sub(" ", text))
    out = []
    for match in NUMBER.finditer(text):
        raw, unit = match.group(1), (match.group(2) or "").strip()
        clean = raw.replace(",", "").replace("−", "-").lstrip("+")
        value = float(clean)
        decimals = len(clean.split(".")[1]) if "." in clean else 0
        tolerance = 0.5 * 10 ** -decimals + 1e-9
        small_whole = decimals == 0 and abs(value) < 100
        if unit in SCALE and small_whole:
            continue  # "4K Monitor", "5M" are too ambiguous to check
        if unit in SCALE:
            value, tolerance = value * SCALE[unit], tolerance * SCALE[unit]
        elif not unit and (small_whole or (decimals == 0 and 1900 <= abs(value) <= 2100)):
            continue  # counts like "top 5" and years like 2026
        out.append((match.group(0).strip(), value, tolerance))
    return out


def verify_answer(answer: str, evidence: dict) -> Verification:
    known = evidence_numbers(evidence)
    result = Verification()
    for shown, value, tolerance in extract_numbers(answer):
        result.checked += 1
        if not any(abs(abs(value) - abs(k)) <= tolerance for k in known):
            result.unverified.append(shown)
    result.unknown_citations = sorted({f"E{i}" for i in EVIDENCE_ID.findall(answer)} - set(evidence),
                                      key=lambda e: int(e[1:]))
    return result
