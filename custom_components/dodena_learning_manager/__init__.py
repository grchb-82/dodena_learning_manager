"""DODENA MATHEMARCH integration lifecycle."""
import logging
from homeassistant.exceptions import ConfigEntryNotReady
from .storage import LearningStore
from .coordinator import LearningManager
from .grades.actions import register, unregister
from .manual import register as register_manual, unregister as unregister_manual
from .providers.companion import migrate_profile
from .journal.actions import register as register_journal, unregister as unregister_journal

PLATFORMS = ["sensor", "button"]
_LOGGER = logging.getLogger(__name__)
FORMER_TITLES = ("DODENA Learning Manager", "DODENA MATHEMARCH")     # of the entry up to 1.0.3


async def async_setup_entry(hass,entry):
    store=LearningStore(hass,entry.entry_id)
    try:
        await store.load()
    except Exception as exc:
        raise ConfigEntryNotReady("Learning Manager storage unavailable") from exc
    # Migrate before registering the reload listener. Only the active profile
    # configuration is changed; planning storage and all other settings survive.
    config = entry.options or entry.data
    children = [migrate_profile(hass, profile) for profile in config["children"]]
    if children != config["children"]:
        updated = {**config, "children": children}
        hass.config_entries.async_update_entry(entry, **({"options": updated} if entry.options else {"data": updated}))
    manager=LearningManager(hass,entry,store)
    entry.runtime_data=manager
    if getattr(entry,"title",None) in FORMER_TITLES:
        hass.config_entries.async_update_entry(entry,title="MATHEMARCH")
    entry.async_on_unload(entry.add_update_listener(_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    register(hass, manager)
    register_manual(hass, manager)
    register_journal(hass, manager)
    manager.start()
    try:
        from .panel import register as register_panel
        await register_panel(hass,manager)
    except Exception as exc:
        _LOGGER.warning("MATHEMARCH sidebar unavailable (%s)",type(exc).__name__)
    return True


async def _reload(hass,entry):
    # Configuration saves reload the manager and its profile-bound entities.
    # Keep the sidebar mounted while the old manager is being replaced.
    manager = entry.runtime_data
    manager.reloading = True
    try:
        await hass.config_entries.async_reload(entry.entry_id)
    finally:
        manager.reloading = False
        try:
            from .panel import remove_orphaned_panel
            remove_orphaned_panel(hass)
        except Exception as exc:
            _LOGGER.warning("MATHEMARCH sidebar cleanup interrupted (%s)",type(exc).__name__)


async def async_unload_entry(hass,entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    entry.runtime_data.stopping = True
    unregister_manual(hass)
    unregister_journal(hass)
    unregister(hass)
    try:
        from .panel import unregister as unregister_panel
        unregister_panel(hass,entry.runtime_data)
    except Exception as exc:
        _LOGGER.warning("MATHEMARCH sidebar cleanup interrupted (%s)",type(exc).__name__)
    await entry.runtime_data.stop()
    return True


async def async_remove_entry(hass,entry):
    # Never delete user To-dos on uninstallation. Remove local planning state.
    await LearningStore(hass,entry.entry_id).store.async_remove()
