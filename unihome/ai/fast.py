"""Fast path: simple commands on allowed devices without calling the language model.

Handled (Chinese and English), on one device named in the text:

* on / off: ``打开客厅灯``, ``把风扇关掉``, ``turn on the desk lamp``, ``turn the fan off``
* brightness: ``把台灯亮度调到 50``, ``set the desk lamp brightness to 50%``
* temperature: ``空调调到 26 度``, ``set the heater to 24 degrees``

The text must be exactly such a command, plus polite filler. Anything else (questions,
several devices, "all lights", "a bit brighter", extra clauses) returns ``None`` and goes to the
model. The step is checked by the same :func:`~unihome.ai.plan.validate_plan` as a model reply, so
allowed devices, value ranges, risk confirms and the lock rule apply unchanged; a step the
validator rejects also returns ``None`` (the model then answers instead).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from .catalog import AiDevice, AiProp, Catalog, clean_text
from .plan import Plan, PlanError, validate_plan

MAX_TEXT = 120               # a spoken command is short; longer text is for the model
KIND_ON, KIND_OFF, KIND_BRIGHTNESS, KIND_TEMPERATURE = "on", "off", "brightness", "temperature"
_MARK = "\ue000"             # stands for the device in the text (a private-use character)

_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6,
           "七": 7, "八": 8, "九": 9}
_ZH_NUM = re.compile(r"[零〇一二两三四五六七八九十百]+")
_PERCENT_ZH = re.compile(r"百分之\s*([0-9零〇一二两三四五六七八九十百]+)")
_FILLER_ZH = re.compile(r"请|麻烦|帮我|帮忙|给我|替我|把|将|的|吧|一下|下|啊|呀|了|哦|呢")
_FILLER_EN = re.compile(r"\b(?:please|kindly|could you|can you|would you|will you|hey|ok|okay|"
                        r"now|the|my|for me|to be)\b")
_PUNCT = re.compile(r"[,;:!?，。；：！？、\"'“”‘’()（）\[\]]|(?<!\d)\.|\.(?!\d)")

_ON = r"(?:turn on|switch on|power on|打开|开启|开)"
_OFF = r"(?:turn off|switch off|power off|shut off|关闭|关掉|关)"
_NUM = r"(\d+(?:\.\d+)?)"
_TO = r"(?:调到|调至|调成|设为|设置为|设成|设到|调整到|改成|改为|到|to|at)"
_KEY = r"(?P<key>亮度|brightness|温度|temperature|temp)"
_UNIT = r"\s*(?P<unit>%|percent|pct|度|°c|°|℃|degrees?|celsius)?"
_D = _MARK

_PAT_ON = [re.compile(rf"^{_D}\s*{_ON}$"), re.compile(rf"^{_ON}\s*{_D}$"),
           re.compile(rf"^turn\s+{_D}\s+on$"), re.compile(rf"^switch\s+{_D}\s+on$"),
           re.compile(rf"^{_D}\s+on$")]
_PAT_OFF = [re.compile(rf"^{_D}\s*{_OFF}$"), re.compile(rf"^{_OFF}\s*{_D}$"),
            re.compile(rf"^turn\s+{_D}\s+off$"), re.compile(rf"^switch\s+{_D}\s+off$"),
            re.compile(rf"^{_D}\s+off$")]
# "set a number": the keyword (brightness / temperature) or the unit (% / degrees) says which
_PAT_SET = [
    re.compile(rf"^(?:set\s+)?{_D}\s*{_KEY}\s*(?:{_TO}\s*)?{_NUM}{_UNIT}$"),
    re.compile(rf"^(?:set\s+|dim\s+|brighten\s+)?{_D}\s*(?:{_KEY}\s*)?{_TO}\s*{_NUM}{_UNIT}$"),
    re.compile(rf"^(?:set\s+)?{_KEY}\s+(?:of\s+)?{_D}\s*{_TO}\s*{_NUM}{_UNIT}$"),
]
_BRIGHT_WORDS = ("亮度", "brightness")
_PCT_UNITS = ("%", "percent", "pct")
_DEG_UNITS = ("度", "°c", "°", "℃", "degree", "degrees", "celsius")


@dataclass(slots=True)
class FastPlan:
    plan: Plan
    kind: str
    name: str
    value: Any = None

    def answer(self, lang: str | None) -> str:
        zh = str(lang or "").lower().startswith("zh")
        n, v = self.name, self.value
        if self.kind == KIND_ON:
            return f"好的，{n}已打开。" if zh else f"Okay, {n} is on."
        if self.kind == KIND_OFF:
            return f"好的，{n}已关闭。" if zh else f"Okay, {n} is off."
        if self.kind == KIND_BRIGHTNESS:
            return f"好的，{n}亮度已调到 {v}。" if zh else f"Okay, {n} brightness is {v}."
        return f"好的，{n}已调到 {v} 度。" if zh else f"Okay, {n} is set to {v} degrees."


def zh_int(s: str) -> int | None:
    """Chinese numerals up to a few hundred: 五, 十五, 二十, 二十五, 一百."""
    total, cur = 0, None
    for ch in s:
        if ch in _DIGITS:
            cur = _DIGITS[ch] if cur is None else cur * 10 + _DIGITS[ch]
        elif ch == "十":
            total += (1 if cur is None else cur) * 10
            cur = None
        elif ch == "百":
            total += (1 if cur is None else cur) * 100
            cur = None
        else:
            return None
    return total + (cur or 0) if s else None


def normalize(text: str) -> str:
    s = unicodedata.normalize("NFKC", str(text or "")).lower()
    s = _PUNCT.sub(" ", s)
    return " ".join(s.split())


def _numerals(s: str) -> str:
    """Spoken numbers to digits: ``百分之五十`` -> ``50%``, ``二十六度`` -> ``26度``."""
    def pct(m: re.Match[str]) -> str:
        raw = m.group(1)
        n = int(raw) if raw.isdigit() else zh_int(raw)
        return f"{n}%" if n is not None else m.group(0)

    def num(m: re.Match[str]) -> str:
        n = zh_int(m.group(0))
        return str(n) if n is not None else m.group(0)

    return _ZH_NUM.sub(num, _PERCENT_ZH.sub(pct, s))


def _name_pattern(name: str) -> str:
    chars = [re.escape(c) for c in normalize(name).replace(" ", "")]
    pat = r"\s*".join(chars)
    if chars and chars[0].isalnum() and chars[0].isascii():
        pat = r"(?<![a-z0-9])" + pat
    if chars and chars[-1].isalnum() and chars[-1].isascii():
        pat = pat + r"(?![a-z0-9])"
    return pat


def _find_device(text: str, cat: Catalog) -> tuple[str, AiDevice, int, int] | None:
    """The one device the text is about (alias, device, start, end), or ``None``."""
    hits: list[tuple[int, int, str, AiDevice, bool]] = []
    for alias, d in cat.devices.items():
        base = _name_pattern(d.name)
        if not base or not normalize(d.name):
            continue
        room = _name_pattern(d.room) if d.room else ""
        if room:
            rp = re.compile(rf"(?:{room}\s*(?:的|'s)?\s*)?(?:{base})")
            for m in rp.finditer(text):
                with_room = normalize(d.room).replace(" ", "") in m.group(0).replace(" ", "")
                hits.append((m.start(), m.end(), alias, d, with_room))
        else:
            for m in re.finditer(base, text):
                hits.append((m.start(), m.end(), alias, d, False))
    if not hits:
        return None
    # longest spans first; a span inside a longer one (a name inside another name) is dropped
    hits.sort(key=lambda h: (-(h[1] - h[0]), h[0]))
    kept: list[tuple[int, int, str, AiDevice, bool]] = []
    for h in hits:
        if not any(h[0] < k[1] and k[0] < h[1] for k in kept if (k[0], k[1]) != (h[0], h[1])):
            kept.append(h)
    spans = {(k[0], k[1]) for k in kept}
    if len(spans) != 1:
        return None                          # two places named: several devices, go to the model
    span = next(iter(spans))
    here = [k for k in kept if (k[0], k[1]) == span]
    if len({k[2] for k in here}) > 1:
        roomed = [k for k in here if k[4]]
        here = roomed if len({k[2] for k in roomed}) == 1 else here
    if len({k[2] for k in here}) != 1:
        return None                          # two devices with that name, and no room told them apart
    k = here[0]
    return k[2], k[3], k[0], k[1]


# services that are a side feature of a device (its LED, its screen), never "the device itself"
_SECONDARY = ("indicator", "night-light", "screen", "display", "led", "backlight", "ambient", "buzzer")


def _service(p: AiProp) -> str:
    return p.id.rsplit(".", 1)[0].rstrip("0123456789")


def _leaf(p: AiProp) -> str:
    return p.id.rsplit(".", 1)[-1]


def _pick(d: AiDevice, leaf: str, types: tuple[str, ...]) -> AiProp | None:
    """The one writable prop called ``leaf``: the only one, or the main service's one."""
    found = [p for p in d.props if p.writable and p.type in types and _leaf(p) == leaf]
    if len(found) == 1:
        return found[0]
    main = [p for p in found if not any(w in _service(p) for w in _SECONDARY)]
    if len(main) == 1:
        return main[0]
    same = [p for p in main if _service(p) == d.kind]
    return same[0] if len(same) == 1 else None


def _on_prop(d: AiDevice) -> AiProp | None:
    return _pick(d, "on", ("bool",))


def _bright_prop(d: AiDevice) -> AiProp | None:
    return _pick(d, "brightness", ("int", "float"))


def _temp_prop(d: AiDevice) -> AiProp | None:
    return _pick(d, "target-temperature", ("int", "float"))


def _number_kind(d: AiDevice, key: str, unit: str) -> str | None:
    """Brightness or temperature: by the word said, else the unit, else what the device has."""
    if key in _BRIGHT_WORDS:
        return KIND_BRIGHTNESS
    if key:
        return KIND_TEMPERATURE
    if unit in _PCT_UNITS:
        return KIND_BRIGHTNESS
    if unit in _DEG_UNITS:
        return KIND_TEMPERATURE
    has_b, has_t = _bright_prop(d) is not None, _temp_prop(d) is not None
    if has_b != has_t:
        return KIND_BRIGHTNESS if has_b else KIND_TEMPERATURE
    return None


def _clean(s: str) -> str:
    s = _FILLER_EN.sub(" ", _FILLER_ZH.sub(" ", s))
    return " ".join(s.split())


def _intent(rest: str) -> tuple[str, float | None, str, str] | None:
    """(kind, number, key, unit) of a command whose device is already replaced by the marker."""
    if any(p.match(rest) for p in _PAT_ON):
        return KIND_ON, None, "", ""
    if any(p.match(rest) for p in _PAT_OFF):
        return KIND_OFF, None, "", ""
    for p in _PAT_SET:
        m = p.match(rest)
        if m:
            return "set", float(m.group(2)), m.group("key") or "", m.group("unit") or ""
    return None


def fast_plan(text: str, cat: Catalog) -> FastPlan | None:
    """A validated plan for ``text`` when it is a simple command, else ``None``."""
    raw = str(text or "")
    if not raw.strip() or len(raw) > MAX_TEXT or not cat.devices:
        return None
    norm = normalize(raw)
    hit = _find_device(norm, cat)
    if hit is None:
        return None
    alias, dev, a, b = hit
    rest = _clean(_numerals(norm[:a] + _MARK + norm[b:]))
    intent = _intent(rest)
    if intent is None:
        return None
    kind, num, key, unit = intent
    prop: AiProp | None
    value: Any
    if kind in (KIND_ON, KIND_OFF):
        prop = _on_prop(dev)
        value = kind == KIND_ON
    else:
        kind = _number_kind(dev, key, unit)
        if kind is None or num is None:
            return None
        prop = _bright_prop(dev) if kind == KIND_BRIGHTNESS else _temp_prop(dev)
        if prop is not None and prop.type == "int" and not float(num).is_integer():
            return None                      # "50.5" on a whole-number prop: let the model decide
        value = num
        if prop is not None and kind == KIND_BRIGHTNESS and unit in _PCT_UNITS \
                and prop.max is not None and prop.max > 100:
            lo = prop.min or 0.0
            value = lo + num / 100.0 * (prop.max - lo)       # "50 %" of a 0..255 scale
        if prop is not None and prop.type == "int":
            value = int(round(value))
        elif float(value).is_integer():
            value = int(value)
    if prop is None:
        return None
    obj = {"actions": [{"device": alias, "prop": prop.id, "value": value}], "reason": "fast path"}
    try:
        plan = validate_plan(obj, cat, max_actions=1)
    except PlanError:
        return None
    if len(plan.steps) != 1 or plan.rejected:
        return None
    return FastPlan(plan=plan, kind=kind, name=clean_text(dev.name), value=value)


__all__ = ["FastPlan", "KIND_BRIGHTNESS", "KIND_OFF", "KIND_ON", "KIND_TEMPERATURE", "fast_plan",
           "normalize", "zh_int"]
