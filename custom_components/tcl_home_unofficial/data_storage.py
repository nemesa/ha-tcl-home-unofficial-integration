"""."""

from homeassistant.core import HomeAssistant
import logging
from homeassistant.helpers import storage
from .const import DOMAIN, get_device_data_storege_key, get_internal_settings_storege_key
from .device_enums import ModeEnum
from .device_features import DeviceFeatureEnum


_LOGGER = logging.getLogger(__name__)

async def get_internal_settings(hass: HomeAssistant) -> dict[str, any] | None:
    
    key = get_internal_settings_storege_key()
    data_storage: storage.Store[dict] = storage.Store(hass=hass, version=1, key=key)
    
    data = await data_storage.async_load()
    _LOGGER.debug("device_data_storage.get_internal_settings %s - %s", key, data)

    return data

async def delete_internal_settings_file(hass: HomeAssistant) -> None:
    key = get_internal_settings_storege_key()
    data_storage: storage.Store[dict] = storage.Store(hass=hass, version=1, key=key)    
    await data_storage.async_remove()

async def delete_session_storage_file(hass: HomeAssistant) -> None:    
    data_storage: storage.Store[dict] = storage.Store(hass=hass, version=1, key=DOMAIN)    
    await data_storage.async_remove()

async def set_internal_settings(
    hass: HomeAssistant, data_to_set: dict[str, any]
) -> dict[str, any] | None:
    key = get_internal_settings_storege_key()
    data_storage: storage.Store[dict] = storage.Store(hass=hass, version=1, key=key)
    data = await data_storage.async_load()

    data_to_store = {**data, **data_to_set} if data is not None else data_to_set

    _LOGGER.debug(
        "device_data_storage.set_stored_data %s - %s + %s", key, data, data_to_set
    )
    await data_storage.async_save(data=data_to_store)

    return data_to_store

async def get_stored_data(hass: HomeAssistant, device_id: str) -> dict[str, any] | None:
    """Get stored data for a device."""
    key = get_device_data_storege_key(device_id)
    data_storage: storage.Store[dict] = storage.Store(hass=hass, version=1, key=key)
    
    data = await data_storage.async_load()
    _LOGGER.debug("device_data_storage.get_stored_data %s - %s", key, data)

    return data


async def set_stored_data(
    hass: HomeAssistant, device_id: str, data_to_set: dict[str, any]
) -> dict[str, any] | None:
    """Set the stored data for a device. This will merge the values with the existing data."""
    key = get_device_data_storege_key(device_id)
    data_storage: storage.Store[dict] = storage.Store(hass=hass, version=1, key=key)
    data = await data_storage.async_load()

    data_to_store = {**data, **data_to_set} if data is not None else data_to_set

    _LOGGER.debug(
        "device_data_storage.set_stored_data %s - %s + %s", key, data, data_to_set
    )
    await data_storage.async_save(data=data_to_store)

    return data_to_store


async def delete_stored_data(hass: HomeAssistant, device_id: str) -> None:
    """Delete the stored data for a device."""
    key = get_device_data_storege_key(device_id)
    data_storage: storage.Store[dict] = storage.Store(hass=hass, version=1, key=key)

    _LOGGER.debug("device_data_storage.delete_stored_data %s", key)
    await data_storage.async_save(data=None)

async def delete_device_stored_file(hass: HomeAssistant, device_id: str) -> None:
    """Delete the stored data file for a device."""
    key = get_device_data_storege_key(device_id)
    data_storage: storage.Store[dict] = storage.Store(hass=hass, version=1, key=key)
    await data_storage.async_remove()

def safe_setup_path(data: dict[str, any] | None, path: str):
    needs_save = False
    if data is None:
        data = {}
        needs_save = True

    keys = path.split(".")
    current = data

    for key in keys[:-1]:
        if key not in current or not isinstance(current[key], dict):
            current[key] = {}
            needs_save = True
        current = current[key]

    last_key = keys[-1]
    if last_key not in current:
        current[last_key] = {}
        needs_save = True
    if current[last_key] != current.get(last_key, {}):
        needs_save = True
    current[last_key] = current.get(last_key, {})

    return data, needs_save


def safe_set_value(
    data: dict[str, any] | None,
    path: str,
    value: any,
    overwrite_if_exists: bool = False,
) -> tuple[dict[str, any], bool]:
    needs_save = False
    data_safe, needs_save = safe_setup_path(data, path)
    pointer = data_safe
    parts = path.split(".")
    for index, part in enumerate(parts):
        is_last_item = True if index == parts.__len__() - 1 else False
        if is_last_item:
            if pointer[part] == {}:
                pointer[part] = value
                needs_save = True
            else:
                if value != pointer[part] and overwrite_if_exists:
                    pointer[part] = value
                    needs_save = True
        else:
            pointer = pointer[part]
    return data_safe, needs_save


def safe_get_value(data: dict[str, any] | None, path: str, defaul_value: any) -> any:
    return_value = defaul_value
    if data is None:
        return defaul_value

    pointer = data
    parts = path.split(".")

    for index, part in enumerate(parts):
        is_last_item = True if index == parts.__len__() - 1 else False
        if part not in pointer:
            if is_last_item:
                return defaul_value
        else:
            if is_last_item:
                return_value = pointer[part]
            else:
                pointer = pointer[part]

    return return_value

def setup_common_init_values(stored_data):
    need_save = False
    for path, value in (
        ("non_user_config.power_consumption.init_done", False),
        ("non_user_config.power_consumption.enabled", True),
        ("non_user_config.power_consumption.polling_interval_in_minutes", 60),
        ("non_user_config.power_consumption.last_response.timestamp", 1759400000),
        ("non_user_config.power_consumption.last_response.data", {}),
        ("non_user_config.work_time.init_done", False),
        ("non_user_config.work_time.enabled", True),
        ("non_user_config.work_time.polling_interval_in_minute", 60),
        ("non_user_config.work_time.last_response.timestamp", 1759400000),
        ("non_user_config.work_time.last_response.data", {}),
    ):
        stored_data, changed = safe_set_value(stored_data, path, value)
        need_save = need_save or changed
    return stored_data, need_save


async def init_stored_device_data(
    hass: HomeAssistant,
    device_id: str,
    defaults: tuple[tuple[str, any], ...] | list[tuple[str, any]] | None = None,
) -> dict[str, any]:
    """Load device storage, apply common and device-specific defaults, and save if modified."""
    need_save = False
    stored_data = await get_stored_data(hass, device_id)
    if stored_data is None:
        stored_data = {}
        need_save = True

    stored_data, common_save = setup_common_init_values(stored_data)
    need_save = need_save or common_save

    if defaults:
        for path, value in defaults:
            stored_data, changed = safe_set_value(stored_data, path, value)
            need_save = need_save or changed

    if need_save:
        await set_stored_data(hass, device_id, stored_data)
    return stored_data


def apply_common_ac_mode_change(
    desired_state: dict,
    value: ModeEnum,
    supported_features: list[DeviceFeatureEnum],
    *,
    force_7_gear_auto: bool = False,
    check_eight_add_hot: bool = False,
    check_wind_speed: bool = False,
    check_turbo_eco: bool = False,
) -> dict:
    """Apply shared AC mode-change state defaults across AC device types."""
    if value not in (
        ModeEnum.AUTO,
        ModeEnum.COOL,
        ModeEnum.DEHUMIDIFICATION,
        ModeEnum.FAN,
        ModeEnum.HEAT,
    ):
        return desired_state

    if check_turbo_eco and DeviceFeatureEnum.INTERNAL_HAS_TURBO_PROPERTY in supported_features:
        desired_state["turbo"] = 0
        desired_state["ECO"] = 0
        if value == ModeEnum.COOL:
            desired_state["targetTemperature"] = 24
        elif value == ModeEnum.HEAT:
            desired_state["targetTemperature"] = 26

    if check_eight_add_hot and DeviceFeatureEnum.SWITCH_8_C_HEATING in supported_features:
        desired_state["eightAddHot"] = 0

    if force_7_gear_auto:
        desired_state["windSpeedAutoSwitch"] = 1
        desired_state["windSpeed7Gear"] = 0
    elif DeviceFeatureEnum.SELECT_WIND_SPEED_7_GEAR in supported_features:
        if value == ModeEnum.DEHUMIDIFICATION:
            desired_state["windSpeed7Gear"] = 2
            desired_state["windSpeedAutoSwitch"] = 0
        else:
            desired_state["windSpeedAutoSwitch"] = 1
            desired_state["windSpeed7Gear"] = 0

    if check_wind_speed and DeviceFeatureEnum.SELECT_WIND_SPEED in supported_features:
        desired_state["windSpeed"] = 2 if value == ModeEnum.DEHUMIDIFICATION else 0

    return desired_state