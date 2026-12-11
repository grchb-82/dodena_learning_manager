"""Resolve one notification target to its registered Companion App device.

Never derive a service name from the display name or expose webhook credentials
in the integration's configuration, feedback history or logs.
"""
from dataclasses import dataclass, field
import re
from hashlib import sha256


@dataclass(frozen=True)
class CompanionRoute:
    registration: str
    service: str
    webhook: str = field(repr=False)
    user: str = ""

    @property
    def fingerprint(self):
        """Bind pending replies to a registration without storing its webhook."""
        return sha256((self.registration + ":" + self.webhook).encode()).hexdigest()


def resolve(hass, target):
    """Return a verified unicast route, or None if unavailable or ambiguous."""
    if not isinstance(target, str) or not re.fullmatch(r"notify\.[a-z0-9_]+", target):
        return None
    if "mobile_app" not in getattr(hass, "data", {}):
        return None
    # Mobile App is optional. Its device-action implementation uses these
    # same registration utilities in HA 2025.12 and 2026.12.
    try:
        from homeassistant.components.mobile_app.util import (
            get_notify_service, supports_push, webhook_id_from_device_id,
        )
        from homeassistant.helpers import entity_registry
        entity = entity_registry.async_get(hass).async_get(target)
        if entity is not None:
            if entity.platform != "mobile_app" or not entity.device_id or not entity.config_entry_id or entity.disabled_by:
                return None
            entry = hass.config_entries.async_get_entry(entity.config_entry_id)
            if entry is None or entry.domain != "mobile_app":
                return None
            webhook = webhook_id_from_device_id(hass, entity.device_id)
            if not webhook or entry.data.get("webhook_id") != webhook:
                return None
            entries = [entry]
        else:
            if not target.startswith("notify.mobile_app_") or hass.states.get(target) is not None:
                return None
            entries = hass.config_entries.async_entries("mobile_app")
        matches = []
        for entry in entries:
            webhook = entry.data.get("webhook_id")
            if entry.domain != "mobile_app" or not webhook:
                continue
            try:
                if not supports_push(hass, webhook):
                    continue
                service = get_notify_service(hass, webhook)
            except (KeyError, AttributeError):
                continue  # Registration is not loaded yet.
            if (not service or not hass.services.has_service("notify", service)
                    or (entity is None and target != "notify." + service)):
                continue
            user = entry.data.get("user_id", "")
            user = user if isinstance(user, str) and re.fullmatch(r"[a-f0-9]{32}", user) else ""
            matches.append(CompanionRoute(entry.entry_id, service, webhook, user))
        return matches[0] if len(matches) == 1 else None
    except (ImportError, KeyError, AttributeError):
        return None


def same_target(hass, first, second):
    if not first or not second:
        return False
    if first == second:
        return True
    a, b = resolve(hass, first), resolve(hass, second)
    return bool(a and b and a.registration == b.registration)


def conflicts(hass, target, others, parents=()):
    return any(same_target(hass, target, other) for other in
               [*parents, *(p.get("notify", "") or p.get("feedback_notify", "") for p in others)])


def migrate_profile(hass, profile):
    """Collapse legacy fields without silently rerouting interactive feedback."""
    if "feedback_notify" not in profile:
        return profile
    result = dict(profile)
    legacy = result.pop("feedback_notify", "")
    primary = result.get("notify", "")
    if not primary:
        result["notify"] = legacy
    elif legacy and not same_target(hass, primary, legacy):
        result["feedback_enabled"] = False
        result["load_feedback"] = False
    return result


def feedback_route(hass, profile, others=(), parents=()):
    """Require a single device, distinct from all other configured recipients."""
    target = profile.get("notify", "")
    route = resolve(hass, target)
    if not route or conflicts(hass, target, others, parents):
        return None
    return route


def response_user(profile, route):
    """Keep an explicit binding; otherwise use the registered HA user."""
    return profile.get("feedback_user", "") or route.user
