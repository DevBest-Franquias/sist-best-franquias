"""Cadência: a sequência de toques (canal + espera em dias) que cada lead recebe antes de ir
para nutrição. Configurada pelo admin; o padrão alterna ligação, WhatsApp e e-mail."""

import json
from dataclasses import dataclass
from datetime import date, timedelta

from .models import CHANNELS, AppSetting

KEY = "cadencia"
DEFAULT_STEPS = [("ligacao", 0), ("whatsapp", 0), ("ligacao", 2), ("email", 1), ("ligacao", 3), ("whatsapp", 3)]
MAX_STEPS = 12


def steps() -> list[tuple[str, int]]:
    try:
        saved = json.loads(AppSetting.get(KEY) or "null")
        parsed = [(str(c), max(0, int(w))) for c, w in saved if c in CHANNELS]
        if parsed:
            return parsed
    except (ValueError, TypeError):
        pass
    return list(DEFAULT_STEPS)


def save(new_steps: list[tuple[str, int]]) -> None:
    clean = [(c, max(0, min(int(w), 90))) for c, w in new_steps if c in CHANNELS][:MAX_STEPS]
    if not clean:
        raise ValueError("A cadência precisa de pelo menos um toque.")
    AppSetting.put(KEY, json.dumps(clean))


def max_attempts() -> int:
    return len(steps())


@dataclass
class NextTouch:
    number: int  # 1 = primeiro toque
    channel: str | None
    due: date | None
    nurture: bool  # passou da cadência: vai para nutrição

    @property
    def label(self) -> str:
        if self.nurture:
            return "Nutrição"
        return f"{self.number}º toque · {CHANNELS[self.channel]}"


def next_touch(attempts: int, last_contact: date | None, cadence=None) -> NextTouch:
    cadence = steps() if cadence is None else cadence
    if attempts >= len(cadence):
        return NextTouch(attempts + 1, None, None, True)
    channel, wait = cadence[attempts]
    due = (last_contact + timedelta(days=wait)) if last_contact and attempts else None
    return NextTouch(attempts + 1, channel, due, False)
