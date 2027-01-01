"""Explicit Signal recipients; no fallback to the notifier's default recipients."""
import re

MODES = ("app", "signal", "both")
PREFIX = "signal:"
PERSON = re.compile(r"person\.[a-z0-9_]+")
PHONE = re.compile(r"\+[1-9][0-9]{6,14}\Z")


def number(value):
    """Normalize spaces in an international phone number, reject all other IDs."""
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError("Invalid Signal phone number")
    value = value.strip().replace(" ", "")
    if not PHONE.fullmatch(value):
        raise ValueError("Use an international Signal phone number")
    return value


def child_settings(profile):
    raw = profile.get("signal", {})
    return raw if isinstance(raw, dict) else {"mode": "invalid"}


def parent_settings(config):
    raw = config.get("signal_parents", {})
    return raw if isinstance(raw, dict) else {"mode": "invalid"}


def mode(settings):
    value = settings.get("mode", "app")
    return value if value in MODES else "invalid"


def uses_app(settings):
    return mode(settings) in ("app", "both")


def uses_signal(settings):
    return mode(settings) in ("signal", "both")


def configured_numbers(config):
    """Map private numbers to owning slots, including inactive configured slots."""
    entries = {}
    for profile in config.get("children", []):
        raw = child_settings(profile).get("phone")
        if raw:
            try:
                entries["signal:child:" + profile["id"]] = number(raw)
            except (ValueError, KeyError, TypeError):
                continue
    raw = parent_settings(config).get("phones", [])
    if isinstance(raw, list):
        for index, value in enumerate(raw[:20]):
            try:
                entries[f"signal:parent:{index}"] = number(value)
            except ValueError:
                continue
    return entries


def unique_number(config, target):
    entries = configured_numbers(config)
    result = entries.get(target)
    return result if result and sum(n == result for n in entries.values()) == 1 else None


def child_signal_target(config, profile):
    target = PREFIX + "child:" + profile["id"]
    return target if uses_signal(child_settings(profile)) and unique_number(config, target) else None


def parent_signal_targets(config):
    if not uses_signal(parent_settings(config)):
        return []
    return [t for t in configured_numbers(config)
            if t.startswith(PREFIX + "parent:") and unique_number(config, t)]


def parent_persons(config):
    """Signal target of every parent -> person entity; empty if nobody was assigned."""
    people = parent_settings(config).get("people", [])
    return {t: people[index] if (index := int(t.rsplit(":", 1)[1])) < len(people) else ""
            for t in parent_signal_targets(config)}


def validated_child(data):
    if not isinstance(data, dict) or set(data) != {"mode", "phone"} or data["mode"] not in MODES:
        raise ValueError("Invalid Signal settings")
    raw = data["phone"]
    if not isinstance(raw, str):
        raise ValueError("Invalid Signal phone number")
    phone = number(raw) if raw.strip() else ""
    if data["mode"] != "app" and not phone:
        raise ValueError("Signal recipient is required")
    return {"mode": data["mode"], "phone": phone}


def validated_parents(data):
    if (not isinstance(data, dict) or set(data) - {"people", "leading"} != {"mode", "phones"}
            or data["mode"] not in MODES or not isinstance(data["phones"], list)
            or len(data["phones"]) > 20):
        raise ValueError("Invalid Signal parent settings")
    phones = [number(value) for value in data["phones"]]
    if len(set(phones)) != len(phones) or (data["mode"] != "app" and not phones):
        raise ValueError("Signal parent recipients must be distinct and explicit")
    return {"mode": data["mode"], "phones": phones, **validated_people(data, len(phones))}


def validated_people(data, count):
    """Person of every number, in the same order, and the leading one of them."""
    people, leading = data.get("people", []), data.get("leading", "")
    if (not isinstance(people, list) or people and len(people) != count
            or not all(isinstance(p, str) and (not p or PERSON.fullmatch(p)) for p in people)):
        raise ValueError("Invalid persons of the parents")
    known = [p for p in people if p]
    if len(set(known)) != len(known) or leading and leading not in known:
        raise ValueError("Every parent needs an own person, and the leading one a number")
    return {"people": people, "leading": leading}


def validate_unique(config):
    phones = list(configured_numbers(config).values())
    if len(phones) != len(set(phones)):
        raise ValueError("Signal recipients must be unique across the family")


async def notify(manager, target, title, message):
    """Resolve at send time. Internal receipt keys never contain phone numbers."""
    if target == "notify.signal":
        raise ValueError("Explicit Signal recipient required")
    if not target.startswith(PREFIX):
        return await manager.api.notify(target, title, message)
    allowed = parent_signal_targets(manager.config)
    allowed.extend(t for p in manager.config.get("children", [])
                   if (t := child_signal_target(manager.config, p)))
    if target not in allowed:
        raise ValueError("Signal recipient unavailable")
    phone = unique_number(manager.config, target)
    if not phone:
        raise ValueError("Signal recipient unavailable")
    # Legacy notify service: the explicit recipient list belongs in action data.
    await manager.api.call("notify", "signal", {"message": title + "\n" + message,
                                              "target": [phone]})
