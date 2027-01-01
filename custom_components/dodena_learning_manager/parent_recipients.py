"""Which parent gets a learning check: the leading one if at home, otherwise the other, or both if nobody is."""
from .notifications import parent_targets
from .providers.signal import parent_persons, parent_settings

HOME = 'zone.home'


def at_home(hass, person):
    """True or False, or None if Home Assistant does not know it. Only this is read, never a place."""
    state = hass.states.get(person) if person else None
    if state is None or state.state in ('unknown', 'unavailable'):
        return None
    # A person with a beacon has the name of a room as state while being at home.
    home = hass.states.get(HOME)
    return (state.state == 'home' or HOME in (state.attributes.get('in_zones') or [])
            or bool(home) and person in (home.attributes.get('persons') or []))


def check_targets(manager):
    """Recipients of a learning check at this moment."""
    persons = parent_persons(manager.config)
    if not persons or not all(persons.values()):
        # Without Signal numbers that belong to known persons everybody is told, as with every other message.
        return parent_targets(manager)
    presence = {target: at_home(manager.hass, person) for target, person in persons.items()}
    leading = parent_settings(manager.config).get('leading')
    if first := [target for target, home in presence.items() if home and persons[target] == leading]:
        return first
    if None in presence.values():
        return list(presence)
    return [target for target, home in presence.items() if home] or list(presence)
