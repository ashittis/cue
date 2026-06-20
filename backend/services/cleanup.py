"""
Transcript-driven cleanup analysis for the Pipeline B editor (Phases 5 & 6):
compute the time ranges that "remove silences" and "remove filler words" would
cut. These are pure analysis over the transcript's word timings — the actual cut
is applied client-side as a single EDL transform (deleteTimeRanges), so it lands in
the normal undo/autosave/proxy cycle and the user can preview/undo it.

Times are in source seconds, which for the continuous mine spine equal timeline
seconds (the auto-built spine starts at 0 with in_point 0).
"""

from __future__ import annotations

from typing import Optional

# Conservative single-word fillers. Aggressive ones ("like", "actually") are left
# out by default so we don't butcher meaning; the UI lets the user keep/drop each.
FILLER_WORDS = {
    "um", "umm", "uh", "uhh", "uhm", "er", "err", "ah", "ahh",
    "hmm", "mhm", "mm", "eh",
}
# Multi-word fillers matched on consecutive words.
FILLER_PHRASES = [("you", "know"), ("i", "mean"), ("sort", "of"), ("kind", "of")]

PAD = 0.04  # small pad around a filler so we don't clip the neighbouring word


def _norm(text: str) -> str:
    return "".join(c for c in text.lower().strip() if c.isalnum())


def _words(transcript: Optional[dict]) -> list[dict]:
    if not transcript:
        return []
    words = transcript.get("words") or []
    out = []
    for w in words:
        try:
            out.append({
                "text": w.get("text", ""),
                "start": float(w.get("start", 0) or 0),
                "end": float(w.get("end", 0) or 0),
            })
        except Exception:
            continue
    return [w for w in out if w["end"] > w["start"]]


def silence_ranges(transcript: Optional[dict], threshold: float = 0.6,
                   keep: float = 0.15) -> list[list[float]]:
    """Gaps between consecutive words longer than `threshold` seconds. `keep`
    leaves a little breathing room so speech doesn't butt together unnaturally."""
    words = _words(transcript)
    ranges: list[list[float]] = []
    for i in range(1, len(words)):
        gap_start = words[i - 1]["end"]
        gap_end = words[i]["start"]
        if gap_end - gap_start > threshold:
            a = gap_start + keep / 2
            b = gap_end - keep / 2
            if b - a > 0.05:
                ranges.append([round(a, 3), round(b, 3)])
    return ranges


def filler_ranges(transcript: Optional[dict]) -> list[dict]:
    """Time spans of filler words/phrases, each tagged with the matched word so the
    UI can present a keep/drop list."""
    words = _words(transcript)
    norms = [_norm(w["text"]) for w in words]
    out: list[dict] = []
    i = 0
    n = len(words)
    while i < n:
        matched = False
        # Try multi-word phrases first (longest match).
        for phrase in FILLER_PHRASES:
            L = len(phrase)
            if i + L <= n and tuple(norms[i:i + L]) == phrase:
                a = max(0.0, words[i]["start"] - PAD)
                b = words[i + L - 1]["end"] + PAD
                out.append({"start": round(a, 3), "end": round(b, 3),
                            "word": " ".join(phrase)})
                i += L
                matched = True
                break
        if matched:
            continue
        if norms[i] in FILLER_WORDS:
            a = max(0.0, words[i]["start"] - PAD)
            b = words[i]["end"] + PAD
            out.append({"start": round(a, 3), "end": round(b, 3), "word": norms[i]})
        i += 1
    return out
