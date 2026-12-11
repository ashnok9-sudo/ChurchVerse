"""Spoken operator commands. Deliberately strict: a command must be a short sentence of its own,
so a pastor saying "when we read the next verse we see..." never moves the screen."""
import re

LABELS = {"next": "next verse", "prev": "previous verse", "clear": "take it down"}

_LEAD = r"(?:(?:amen|okay|ok|alright|all right|now|so|and|please|brother|sister|let's|let us|can we|could we|can you|could you|will you|just)\s+)*"
_VERB = r"(?:read|show|put up|bring up|display|go to|go on to|move to|give us|give me|bring us)"
_TAIL = r"(?:\s+(?:please|now|for us|thank you|thanks))?"
_PATTERNS = {
    "next": re.compile(rf"^{_LEAD}(?:{_VERB}\s+(?:us\s+)?(?:the\s+)?next\s+verse|next\s+verse){_TAIL}$"),
    "prev": re.compile(rf"^{_LEAD}(?:{_VERB}\s+(?:the\s+)?(?:previous|prior)\s+verse|previous\s+verse|"
                       rf"go\s+back\s+(?:one\s+)?verse|back\s+one\s+verse|the\s+verse\s+before){_TAIL}$"),
    "clear": re.compile(rf"^{_LEAD}(?:(?:take|bring)\s+(?:it|that|this|the\s+verse|the\s+scripture|the\s+word)\s+(?:down|away)|"
                        rf"(?:clear|blank|hide|remove|close)\s+(?:the\s+)?(?:screen|verse|scripture)){_TAIL}$"),
}


def parse(text):
    """-> 'next' | 'prev' | 'clear' | None"""
    for part in re.split(r"[.!?;:,]+", text.lower()):
        part = re.sub(r"\s+", " ", re.sub(r"[^a-z' ]+", " ", part)).strip()
        for name, pattern in _PATTERNS.items():
            if part and pattern.match(part):
                return name
    return None
