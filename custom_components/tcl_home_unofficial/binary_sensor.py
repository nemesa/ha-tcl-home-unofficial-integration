"""Interfaces with the Example api sensors."""

import logging

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .config_entry import New_NameConfigEntry
from .coordinator import IotDeviceCoordinator
from .device import Device, DeviceTypeEnum
from .device_features import DeviceFeatureEnum
from .tcl_entity_base import TclEntityBase

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: New_NameConfigEntry,
    async_add_entities: AddEntitiesCallback,
):
    """Set up the Binary Sensors."""

    coordinator = config_entry.runtime_data.coordinator

    sensors = []
    for device in config_entry.devices:
        sensors.append(
            DynamicBinarySensorHandlerNoAutoIsOnlineCheck(
                hass=hass,
                coordinator=coordinator,
                device=device,
                type="IsOnline",
                name="Is Online",
                icon_fn=lambda device: (
                    "mdi:cloud-check-outline"
                    if device.is_online == 1
                    else "mdi:cloud-cancel-outline"
                ),
                is_on_fn=lambda device: bool(device.is_online == 1),
                is_available_fn=lambda device: True,
                device_class=BinarySensorDeviceClass.CONNECTIVITY,
            )
        )
        if (
            DeviceFeatureEnum.SENSOR_DEHUMIDIFIER_WATER_BUCKET_FULL
            in device.supported_features
        ):
            sensors.append(
                BinarySensorHandlerOccupancy(
                    hass=hass,
                    coordinator=coordinator,
                    device=device,
                    type="IsDehumidifierWaterBucketFull",
                    name="Is Water Bucket Full",
                    icon_fn=lambda device: (
                        "mdi:bucket"
                        if 5 in device.data.error_code
                        else "mdi:bucket-outline"
                    ),
                    is_on_fn=lambda device: 5 in device.data.error_code,
                )
            )

    async_add_entities(sensors)


class BinarySensorHandler(TclEntityBase, BinarySensorEntity):
    def __init__(
        self,
        hass: HomeAssistant, 
        coordinator: IotDeviceCoordinator,
        device: Device,
        type: str,
        name: str,
        icon_fn: lambda device: str,
        is_on_fn: lambda device: bool,
        device_class: BinarySensorDeviceClass = BinarySensorDeviceClass.POWER,
    ) -> None:
        TclEntityBase.__init__(self, coordinator, type, name, device)
        self.hass=hass
        self.coordinator=coordinator
        self.type = type
        self.icon_fn = icon_fn
        self.is_on_fn = is_on_fn
        self._device_class = device_class

    @property
    def icon(self):
        return self.icon_fn(self.device)

    @property
    def device_class(self) -> str:
        return self._device_class

    @property
    def is_on(self) -> bool | None:
        self.device = self.coordinator.get_device_by_id(self.device.device_id)
        new_state = self.is_on_fn(self.device)
        return None if new_state is None else bool(new_state)


class BinarySensorHandlerOccupancy(TclEntityBase, BinarySensorEntity):
    def __init__(
        self,
        hass: HomeAssistant, 
        coordinator: IotDeviceCoordinator,
        device: Device,
        type: str,
        name: str,
        icon_fn: lambda device: str,
        is_on_fn: lambda device: bool,
    ) -> None:
        TclEntityBase.__init__(self, coordinator, type, name, device)
        self.icon_fn = icon_fn
        self.is_on_fn = is_on_fn

    @property
    def icon(self):
        return self.icon_fn(self.device)

    @property
    def device_class(self) -> str:
        return BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool | None:
        self.device = self.coordinator.get_device_by_id(self.device.device_id)
        val = self.is_on_fn(self.device)
        return None if val is None else bool(val)


class DynamicBinarySensorHandlerNoAutoIsOnlineCheck(
    BinarySensorHandler, BinarySensorEntity
):
    def __init__(
        self,
        hass: HomeAssistant, 
        coordinator: IotDeviceCoordinator,
        device: Device,
        type: str,
        name: str,
        icon_fn: lambda device: str,
        is_on_fn: lambda device: bool,
        is_available_fn: lambda device: bool,
        device_class: BinarySensorDeviceClass = BinarySensorDeviceClass.POWER,
    ) -> None:
        BinarySensorHandler.__init__(
            self,
            hass=hass,
            coordinator=coordinator,
            device=device,
            type=type,
            name=name,
            icon_fn=icon_fn,
            is_on_fn=is_on_fn,
            device_class=device_class,
        )
        self.is_available_fn = is_available_fn

    @property
    def available(self) -> bool:
        return self.is_available_fn(self.device)
