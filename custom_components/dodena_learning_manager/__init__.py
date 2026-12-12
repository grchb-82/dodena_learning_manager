"""DODENA Learning Manager integration lifecycle."""
from homeassistant.exceptions import ConfigEntryNotReady
from .storage import LearningStore
from .coordinator import LearningManager
from .grades.actions import register, unregister
from .manual import register as register_manual, unregister as unregister_manual
from .providers.companion import migrate_profile
from .journal.actions import register as register_journal, unregister as unregister_journal

PLATFORMS = ["sensor", "button"]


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
    entry.async_on_unload(entry.add_update_listener(_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    register(hass, manager)
    register_manual(hass, manager)
    register_journal(hass, manager)
    manager.start()
    return True


async def _reload(hass,entry):
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass,entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    entry.runtime_data.stopping = True
    unregister_manual(hass)
    unregister_journal(hass)
    unregister(hass)
    await entry.runtime_data.stop()
    return True


async def async_remove_entry(hass,entry):
    # Never delete user To-dos on uninstallation. Remove local planning state.
    await LearningStore(hass,entry.entry_id).store.async_remove()
