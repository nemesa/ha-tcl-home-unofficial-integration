"""Fan platform for TCL Home - Unofficial."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util.percentage import (
    ordered_list_item_to_percentage,
    percentage_to_ordered_list_item,
)

from .config_entry import New_NameConfigEntry
from .coordinator import IotDeviceCoordinator
from .device import Device
from .device_enums import (
    AirPurifierFanWindSpeedStrEnum,
    AirPurifierWorkModeStrEnum,
    getAirPurifierFanWindSpeed,
    getAirPurifierWorkMode,
)
from .device_features import DeviceFeatureEnum
from .tcl_entity_base import TclEntityBase

_LOGGER = logging.getLogger(__name__)

ORDERED_NAMED_FAN_SPEEDS = [
    AirPurifierFanWindSpeedStrEnum.LOW,
    AirPurifierFanWindSpeedStrEnum.MEDIUM,
    AirPurifierFanWindSpeedStrEnum.HIGH,
]

_SPEED_TO_VALUE = {
    AirPurifierFanWindSpeedStrEnum.LOW: 1,
    AirPurifierFanWindSpeedStrEnum.MEDIUM: 2,
    AirPurifierFanWindSpeedStrEnum.HIGH: 3,
}

_PRESET_TO_DESIRED_STATE = {
    AirPurifierWorkModeStrEnum.AUTO: {"workMode": 0},
    AirPurifierWorkModeStrEnum.SLEEP: {"windSpeed": 0, "workMode": 1},
    AirPurifierWorkModeStrEnum.FAN: {"windSpeed": 1, "workMode": 2},
}


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: New_NameConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up TCL Breeva fan entities."""
    coordinator = config_entry.runtime_data.coordinator
    fans: list[TclBreevaFanEntity] = []
    for device in config_entry.devices:
        if DeviceFeatureEnum.FAN in device.supported_features:
            fans.append(TclBreevaFanEntity(coordinator=coordinator, device=device))
    async_add_entities(fans)


class TclBreevaFanEntity(TclEntityBase, FanEntity):
    """Representation of a TCL Breeva air purifier as a Home Assistant FanEntity."""

    _attr_preset_modes = [
        AirPurifierWorkModeStrEnum.AUTO,
        AirPurifierWorkModeStrEnum.SLEEP,
        AirPurifierWorkModeStrEnum.FAN,
    ]
    _attr_speed_count = len(ORDERED_NAMED_FAN_SPEEDS)
    _attr_supported_features = (
        FanEntityFeature.SET_SPEED
        | FanEntityFeature.PRESET_MODE
        | getattr(FanEntityFeature, "TURN_ON", 0)
        | getattr(FanEntityFeature, "TURN_OFF", 0)
    )

    def __init__(self, coordinator: IotDeviceCoordinator, device: Device) -> None:
        """Initialize the Breeva fan entity."""
        TclEntityBase.__init__(self, coordinator, "Fan", "Fan", device)

    def _refresh_device(self) -> Device | None:
        """Refresh the cached device reference from the coordinator."""
        self.device = self.coordinator.get_device_by_id(self.device.device_id)
        return self.device

    @property
    def is_on(self) -> bool | None:
        """Return true if the fan is on."""
        device = self._refresh_device()
        if device is None or device.data is None:
            return None
        return device.data.power_switch == 1

    @property
    def percentage(self) -> int | None:
        """Return the current speed percentage."""
        device = self._refresh_device()
        if device is None or device.data is None:
            return None
        if device.data.power_switch == 0:
            return 0
        if device.data.wind_speed not in (1, 2, 3):
            return None
        speed_enum = getAirPurifierFanWindSpeed(device.data.wind_speed)
        return ordered_list_item_to_percentage(ORDERED_NAMED_FAN_SPEEDS, speed_enum)

    @property
    def preset_mode(self) -> str | None:
        """Return the current preset mode."""
        device = self._refresh_device()
        if device is None or device.data is None:
            return None
        return getAirPurifierWorkMode(device.data.work_mode)

    async def async_turn_on(
        self,
        percentage: int | None = None,
        preset_mode: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Turn on the fan, optionally setting percentage or preset mode."""
        if percentage == 0:
            await self.async_turn_off()
            return

        desired_state: dict[str, Any] = {"powerSwitch": 1}
        if preset_mode is not None:
            if preset_mode not in _PRESET_TO_DESIRED_STATE:
                raise ValueError(f"Unsupported preset mode: {preset_mode}")
            desired_state.update(_PRESET_TO_DESIRED_STATE[preset_mode])

        if percentage is not None:
            speed_enum = percentage_to_ordered_list_item(
                ORDERED_NAMED_FAN_SPEEDS, percentage
            )
            desired_state["windSpeed"] = _SPEED_TO_VALUE[speed_enum]
            desired_state["workMode"] = 2

        await self.coordinator.get_aws_iot().async_set_desired_state(
            self.device.device_id, desired_state
        )
        await self.coordinator.async_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the fan off."""
        await self.coordinator.get_aws_iot().async_set_desired_state(
            self.device.device_id, {"powerSwitch": 0}
        )
        await self.coordinator.async_refresh()

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed percentage of the fan."""
        if percentage == 0:
            await self.async_turn_off()
            return
        speed_enum = percentage_to_ordered_list_item(
            ORDERED_NAMED_FAN_SPEEDS, percentage
        )
        desired_state = {
            "windSpeed": _SPEED_TO_VALUE[speed_enum],
            "workMode": 2,
        }
        await self.coordinator.get_aws_iot().async_set_desired_state(
            self.device.device_id, desired_state
        )
        await self.coordinator.async_refresh()

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan."""
        if preset_mode not in _PRESET_TO_DESIRED_STATE:
            raise ValueError(f"Unsupported preset mode: {preset_mode}")
        desired_state = dict(_PRESET_TO_DESIRED_STATE[preset_mode])
        await self.coordinator.get_aws_iot().async_set_desired_state(
            self.device.device_id, desired_state
        )
        await self.coordinator.async_refresh()
