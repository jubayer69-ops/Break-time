"""Rotating break tips: light exercises, hydration and posture nudges."""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Tip:
    """A single suggestion shown inside the break overlay."""

    title: str
    detail: str
    kind: str = "exercise"


#: Ten light, desk-friendly exercises - stress-free, no equipment needed.
EXERCISES: tuple[Tip, ...] = (
    Tip("Neck rolls", "Slowly roll your chin to your chest, then ear to shoulder. 5 each way."),
    Tip("Shoulder shrugs", "Lift both shoulders to your ears, hold 3 s, drop. Repeat 10 times."),
    Tip("Wrist stretch", "Extend one arm, gently pull the fingers back. 15 s per hand."),
    Tip("Finger spread", "Spread fingers wide, hold 5 s, then make a soft fist. 10 rounds."),
    Tip("Standing hip circles", "Hands on hips, draw 10 slow circles each direction."),
    Tip("Calf raises", "Rise onto your toes, pause, lower slowly. 15 reps while you sip water."),
    Tip("Side stretch", "Reach one arm overhead and lean away. 20 s per side, breathe out."),
    Tip("Gentle back twist", "Seated, twist from the ribs to the right, hold 15 s, then left."),
    Tip("Two-minute walk", "Walk to the far corridor and back - your legs will thank you."),
    Tip("4-7-8 breathing", "Inhale 4 s, hold 7 s, exhale 8 s. Four rounds, eyes soft."),
    Tip("20-20-20 eye rest", "Every 20 min look 20 feet away for 20 s. Double it now."),
)

#: A glass-of-milk emoji (U+1F95B) leads each hydration hint.
GLASS = chr(0x1F95B)

WATER_HINTS: tuple[str, ...] = (
    f"{GLASS} Drink water - one full glass, slowly.",
    f"{GLASS} Refill your bottle and sip while you stand.",
    f"{GLASS} Hydration check: finish the glass on your desk.",
)

POSTURE_HINTS: tuple[str, ...] = (
    "Posture nudge: feet flat, sit bones back, screen at eye level.",
    "Posture nudge: unclench your jaw, drop your shoulders, relax your hands.",
    "Posture nudge: roll your shoulders back and breathe into your belly.",
)

#: Show a posture reminder every N alerts.
POSTURE_EVERY = 4


class TipRotator:
    """Cycle through the exercise list so every tip eventually appears."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()
        self._queue: list[Tip] = []
        self._alerts = 0
        self._water = self._rng.randrange(len(WATER_HINTS))
        self._posture = self._rng.randrange(len(POSTURE_HINTS))

    def _refill(self) -> None:
        self._queue = list(EXERCISES)
        self._rng.shuffle(self._queue)

    def next_tip(self) -> tuple[Tip, str, str | None]:
        """Return ``(tip, water_hint, posture_hint_or_None)`` for the next alert."""
        if not self._queue:
            self._refill()
        tip = self._queue.pop()
        self._alerts += 1
        water = WATER_HINTS[self._water % len(WATER_HINTS)]
        self._water += 1
        posture: str | None = None
        if self._alerts % POSTURE_EVERY == 0:
            posture = POSTURE_HINTS[self._posture % len(POSTURE_HINTS)]
            self._posture += 1
        return tip, water, posture

    @property
    def alerts_seen(self) -> int:
        """Number of alerts served so far by this rotator."""
        return self._alerts


def all_exercise_titles() -> list[str]:
    """Convenience helper used by tests and documentation."""
    return [tip.title for tip in EXERCISES]
