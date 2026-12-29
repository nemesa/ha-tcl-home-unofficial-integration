"""Switch setup for our Integration."""

import logging
from typing import Any

# import asyncio>
from homeassistant.components.climate import (
    PRESET_BOOST,
    PRESET_ECO,
    PRESET_NONE,
    PRESET_SLEEP,
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .config_entry import New_NameConfigEntry
from .coordinator import IotDeviceCoordinator
from .device import Device
from .device_enums import (
    LeftAndRightAirSupplyVectorEnum,
    ModeEnum,
    PortableWind4ValueSeedEnum,
    TemperatureTypeEnum,
    UpAndDownAirSupplyVectorEnum,
    WindowAcWindSeedEnum,
    WindSeed7GearEnum,
    WindSeedEnum,
    getLeftAndRightAirSupplyVector,
    getPortableWind4ValueSeed,
    getTemperatureType,
    getUpAndDownAirSupplyVector,
    getWindowAcWindSeed,
    getWindSeed7Gear,
    getWindSpeed,
)
from .device_features import DeviceFeatureEnum
from .device_types import DeviceTypeEnum
from .number import DesiredStateHandlerForNumber
from .select import DesiredStateHandlerForSelect
from .switch import DesiredStateHandlerForSwitch
from .tcl_entity_base import TclEntityBase
from .data_storage import safe_get_value

_LOGGER = logging.getLogger(__name__)


def get_fan_speed_feature(device: Device) -> str:
    if DeviceFeatureEnum.SELECT_WIND_SPEED_7_GEAR in device.supported_features:
        return DeviceFeatureEnum.SELECT_WIND_SPEED_7_GEAR

    if DeviceFeatureEnum.SELECT_WINDOW_AS_WIND_SPEED in device.supported_features:
        return DeviceFeatureEnum.SELECT_WINDOW_AS_WIND_SPEED

    if DeviceFeatureEnum.SELECT_PORTABLE_WIND_4VALUE_SPEED in device.supported_features:
        return DeviceFeatureEnum.SELECT_PORTABLE_WIND_4VALUE_SPEED
    return DeviceFeatureEnum.SELECT_WIND_SPEED


def get_current_fan_speed_fn(device: Device) -> str:
    if DeviceFeatureEnum.SELECT_WIND_SPEED_7_GEAR in device.supported_features:
        return getWindSeed7Gear(device.data.wind_speed_7_gear)
    if DeviceFeatureEnum.SELECT_WINDOW_AS_WIND_SPEED in device.supported_features:
        return getWindowAcWindSeed(device.data.wind_speed)
    if DeviceFeatureEnum.SELECT_PORTABLE_WIND_4VALUE_SPEED in device.supported_features:
        return getPortableWind4ValueSeed(device.data.wind_speed)
    return getWindSpeed(
        wind_speed=device.data.wind_speed,
        turbo=device.data.turbo,
        silence_switch=device.data.silence_switch,
    )


def get_options_fan_speed(device: Device) -> list[str]:
    if DeviceFeatureEnum.SELECT_WIND_SPEED_7_GEAR in device.supported_features:
        return [e.value for e in WindSeed7GearEnum]
    if DeviceFeatureEnum.SELECT_WINDOW_AS_WIND_SPEED in device.supported_features:
        return [e.value for e in WindowAcWindSeedEnum]
    if DeviceFeatureEnum.SELECT_PORTABLE_WIND_4VALUE_SPEED in device.supported_features:
        return [e.value for e in PortableWind4ValueSeedEnum]
    return [e.value for e in WindSeedEnum]


def get_vertical_air_direction_feature(device: Device) -> str:
    if DeviceFeatureEnum.SELECT_VERTICAL_DIRECTION in device.supported_features:
        return DeviceFeatureEnum.SELECT_VERTICAL_DIRECTION
    return None


def get_horizonta_air_direction_feature(device: Device) -> str:
    if DeviceFeatureEnum.SELECT_HORIZONTAL_DIRECTION in device.supported_features:
        return DeviceFeatureEnum.SELECT_HORIZONTAL_DIRECTION
    return None


def get_current_mode_fn(device: Device) -> str:
    if device and device.data and device.data.power_switch == 0:
        return "OFF"
    return device.mode_value_to_enum_mapp.get(device.data.work_mode, ModeEnum.AUTO)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: New_NameConfigEntry,
    async_add_entities: AddEntitiesCallback,
):
    """Set up the Binary Sensors."""
    coordinator = config_entry.runtime_data.coordinator

    climates = []
    for device in config_entry.devices:
        if DeviceFeatureEnum.CLIMATE in device.supported_features:
            climates.append(
                ClimateHandler(
                    hass=hass,
                    coordinator=coordinator,
                    device=device,
                    type="SplitAc"
                    if device.device_type == DeviceTypeEnum.SPLIT_AC
                    or device.device_type == DeviceTypeEnum.CYLINDRICAL_AC
                    else "ClimateControll",
                    name="Climate",
                    power_switch_feature=DeviceFeatureEnum.SWITCH_POWER,
                    mode_select_feature=DeviceFeatureEnum.SELECT_MODE,
                    temperature_set_feature=DeviceFeatureEnum.NUMBER_TARGET_TEMPERATURE,
                    vertical_air_direction_select_feature=get_vertical_air_direction_feature(
                        device
                    ),
                    horizontal_air_direction_select_feature=get_horizonta_air_direction_feature(
                        device
                    ),
                    fan_speed_select_feature=get_fan_speed_feature(device),
                    current_fan_speed_fn=lambda device: get_current_fan_speed_fn(
                        device
                    ),
                    current_mode_fn=lambda device: map_mode_to_hvac_mode(
                        get_current_mode_fn(device)
                    ),
                    current_vertical_air_direction_fn=lambda device: getUpAndDownAirSupplyVector(
                        device.data.vertical_direction
                    ),
                    current_horizontal_air_direction_fn=lambda device: getLeftAndRightAirSupplyVector(
                        device.data.horizontal_direction
                    ),
                    options_fan_speed=get_options_fan_speed(device),
                    options_mode=[
                        map_mode_to_hvac_mode(e) for e in device.get_supported_modes()
                    ],
                    options_vertical_air_direction=[
                        e.value for e in UpAndDownAirSupplyVectorEnum
                    ],
                    options_horizontal_air_direction=[
                        e.value for e in LeftAndRightAirSupplyVectorEnum
                    ],
                    current_target_temp_fn=lambda device: device.data.target_temperature,
                    current_temp_fn=lambda device: device.data.current_temperature,
                )
            )

    async_add_entities(climates)


def map_mode_to_hvac_mode(mode: ModeEnum) -> HVACMode:
    match mode:
        case "OFF":
            return HVACMode.OFF
        case ModeEnum.AUTO:
            return HVACMode.AUTO
        case ModeEnum.COOL:
            return HVACMode.COOL
        case ModeEnum.DEHUMIDIFICATION:
            return HVACMode.DRY
        case ModeEnum.FAN:
            return HVACMode.FAN_ONLY
        case ModeEnum.HEAT:
            return HVACMode.HEAT
        case _:
            return HVACMode.AUTO


def map_hvac_mode_tcl_mode(mode: HVACMode) -> ModeEnum:
    match mode:
        case HVACMode.AUTO:
            return ModeEnum.AUTO
        case HVACMode.COOL:
            return ModeEnum.COOL
        case HVACMode.DRY:
            return ModeEnum.DEHUMIDIFICATION
        case HVACMode.FAN_ONLY:
            return ModeEnum.FAN
        case HVACMode.HEAT:
            return ModeEnum.HEAT
        case _:
            return ModeEnum.AUTO


class ClimateHandler(TclEntityBase, ClimateEntity):
    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: IotDeviceCoordinator,
        device: Device,
        type: str,
        name: str,
        power_switch_feature: str,
        mode_select_feature: str,
        vertical_air_direction_select_feature: str,
        horizontal_air_direction_select_feature: str,
        fan_speed_select_feature: str,
        temperature_set_feature: str,
        current_target_temp_fn=lambda device: int | float,
        current_temp_fn=lambda device: int | float,
        current_fan_speed_fn=lambda device: str,
        current_mode_fn=lambda device: str,
        current_vertical_air_direction_fn=lambda device: str,
        current_horizontal_air_direction_fn=lambda device: str,
        options_fan_speed=list[str],
        options_vertical_air_direction=list[str],
        options_horizontal_air_direction=list[str],
        options_mode=list[str],
    ) -> None:
        TclEntityBase.__init__(self, coordinator, type, name, device)

        self.current_target_temp_fn = current_target_temp_fn
        self.current_temp_fn = current_temp_fn
        self.current_fan_speed_fn = current_fan_speed_fn
        self.current_mode_fn = current_mode_fn
        self.current_vertical_air_direction_fn = current_vertical_air_direction_fn
        self.current_horizontal_air_direction_fn = current_horizontal_air_direction_fn

        self.vertical_air_direction_select_feature = (
            vertical_air_direction_select_feature
        )
        self.horizontal_air_direction_select_feature = (
            horizontal_air_direction_select_feature
        )

        self.iot_handler_power = DesiredStateHandlerForSwitch(
            hass=hass,
            coordinator=coordinator,
            device=device,
            deviceFeature=power_switch_feature,
        )

        self.iot_handler_mode = DesiredStateHandlerForSelect(
            hass=hass,
            coordinator=coordinator,
            device=device,
            deviceFeature=mode_select_feature,
        )

        self.iot_handler_temp = DesiredStateHandlerForNumber(
            hass=hass,
            coordinator=coordinator,
            device=device,
            deviceFeature=temperature_set_feature,
        )

        self.iot_handler_wind_speed = DesiredStateHandlerForSelect(
            hass=hass,
            coordinator=coordinator,
            device=device,
            deviceFeature=fan_speed_select_feature,
        )

        self._attr_supported_features = ClimateEntityFeature(0)
        self._attr_supported_features |= ClimateEntityFeature.TARGET_TEMPERATURE
        self._attr_supported_features |= ClimateEntityFeature.FAN_MODE
        self._attr_supported_features |= ClimateEntityFeature.TURN_OFF
        self._attr_supported_features |= ClimateEntityFeature.TURN_ON

        if self.vertical_air_direction_select_feature is not None:
            self._attr_supported_features |= ClimateEntityFeature.SWING_MODE

            self.iot_handler_vertical_air_direction = DesiredStateHandlerForSelect(
                hass=hass,
                coordinator=coordinator,
                device=device,
                deviceFeature=vertical_air_direction_select_feature,
            )
            self._current_swing_mode = self.current_vertical_air_direction_fn(device)
            self._swing_modes = options_vertical_air_direction

        if self.horizontal_air_direction_select_feature is not None:
            self._attr_supported_features |= ClimateEntityFeature.SWING_HORIZONTAL_MODE

            self.iot_handler_horizontal_air_direction = DesiredStateHandlerForSelect(
                hass=hass,
                coordinator=coordinator,
                device=device,
                deviceFeature=horizontal_air_direction_select_feature,
            )

            self._current_swing_horizontal_mode = (
                self.current_horizontal_air_direction_fn(device)
            )
            self._swing_horizontal_modes = options_horizontal_air_direction

        self._target_humidity = None
        self._preset = None
        self._current_humidity = None

        has_eco = (
            DeviceFeatureEnum.SWITCH_ECO in device.supported_features
            or DeviceFeatureEnum.SWITCH_AI_ECO in device.supported_features
        )
        has_sleep = (
            DeviceFeatureEnum.SELECT_SLEEP_MODE in device.supported_features
            or DeviceFeatureEnum.SWITCH_SLEEP in device.supported_features
        )
        has_boost = (
            DeviceFeatureEnum.INTERNAL_HAS_TURBO_PROPERTY in device.supported_features
        )
        if has_eco or has_sleep or has_boost:
            self._attr_supported_features |= ClimateEntityFeature.PRESET_MODE
            self._preset_modes: list[str] | None = [PRESET_NONE]
            if has_eco:
                self._preset_modes.append(PRESET_ECO)
            if has_sleep:
                self._preset_modes.append(PRESET_SLEEP)
            if has_boost:
                self._preset_modes.append(PRESET_BOOST)
        else:
            self._preset_modes = None

        self._current_fan_mode = self.current_fan_speed_fn(device)
        self._fan_modes = options_fan_speed

        self._hvac_mode = self.current_mode_fn(device)
        self._hvac_modes = options_mode + [HVACMode.OFF]

        self._hvac_action = None

        self._target_temperature = self.current_target_temp_fn(device)

    def refresh_device(self) -> None:
        if self.device is None:
            return
        self.device = self.coordinator.get_device_by_id(self.device.device_id)
        self.iot_handler_mode.refreshDevice(self.device)
        self.iot_handler_temp.refreshDevice(self.device)
        self.iot_handler_wind_speed.refreshDevice(self.device)
        self.iot_handler_power.refreshDevice(self.device)
        if self.vertical_air_direction_select_feature is not None:
            self.iot_handler_vertical_air_direction.refreshDevice(self.device)
        if self.horizontal_air_direction_select_feature is not None:
            self.iot_handler_horizontal_air_direction.refreshDevice(self.device)

    @property
    def temperature_unit(self) -> str:
        self.refresh_device()
        if (
            self.device is not None
            and self.device.data is not None
            and DeviceFeatureEnum.SELECT_TEMPERATURE_TYPE
            in self.device.supported_features
            and getTemperatureType(getattr(self.device.data, "temperature_type", 0))
            == TemperatureTypeEnum.FAHRENHEIT
        ):
            return UnitOfTemperature.FAHRENHEIT
        return UnitOfTemperature.CELSIUS

    def _to_display_temp(self, temp_c: float, decimals: int = 0) -> float:
        if self.temperature_unit == UnitOfTemperature.FAHRENHEIT:
            temp_f = float(temp_c) * 9 / 5 + 32
            return round(temp_f, decimals) if decimals > 0 else float(round(temp_f))
        return float(temp_c)

    @property
    def min_temp(self) -> float:
        storage = self.device.storage if self.device is not None else None
        return self._to_display_temp(
            safe_get_value(storage, "user_config.settings.min_temp", 18)
        )

    @property
    def max_temp(self) -> float:
        storage = self.device.storage if self.device is not None else None
        return self._to_display_temp(
            safe_get_value(storage, "user_config.settings.max_temp", 36)
        )

    @property
    def target_temperature_step(self) -> float | None:
        if self.temperature_unit == UnitOfTemperature.FAHRENHEIT:
            return 1.0
        storage = self.device.storage if self.device is not None else None
        return safe_get_value(storage, "user_config.settings.native_temp_step", 1)

    @property
    def current_temperature(self) -> float:
        self.refresh_device()
        return self._to_display_temp(self.current_temp_fn(self.device), decimals=1)

    @property
    def target_temperature(self) -> float | None:
        self.refresh_device()
        temp = self.current_target_temp_fn(self.device)
        if temp is None:
            return None
        return self._to_display_temp(temp)

    @property
    def hvac_mode(self) -> HVACMode:
        self.refresh_device()
        return self.current_mode_fn(self.device)

    @property
    def hvac_modes(self) -> list[HVACMode]:
        return self._hvac_modes

    @property
    def hvac_action(self) -> HVACAction | None:
        self.refresh_device()
        if self.device is None or self.device.data is None:
            return None
        if self.device.data.power_switch == 0:
            return HVACAction.OFF

        mode = self.device.mode_value_to_enum_mapp.get(self.device.data.work_mode)
        match mode:
            case ModeEnum.COOL:
                return HVACAction.COOLING
            case ModeEnum.HEAT:
                return HVACAction.HEATING
            case ModeEnum.DEHUMIDIFICATION:
                return HVACAction.DRYING
            case ModeEnum.FAN:
                return HVACAction.FAN
            case ModeEnum.AUTO:
                current_temp = self.device.data.current_temperature
                target_temp = self.device.data.target_temperature
                if (
                    current_temp is not None
                    and target_temp is not None
                    and current_temp != -1
                    and target_temp != -1
                ):
                    if current_temp > target_temp:
                        return HVACAction.COOLING
                    if current_temp < target_temp:
                        return HVACAction.HEATING
                return HVACAction.IDLE
            case _:
                return HVACAction.IDLE

    @property
    def preset_modes(self) -> list[str] | None:
        return self._preset_modes

    @property
    def preset_mode(self) -> str | None:
        if self._preset_modes is None:
            return None
        self.refresh_device()
        if self.device is None or self.device.data is None:
            return None

        if PRESET_ECO in self._preset_modes:
            if (
                DeviceFeatureEnum.SWITCH_ECO in self.device.supported_features
                and getattr(self.device.data, "eco", 0) == 1
            ) or (
                DeviceFeatureEnum.SWITCH_AI_ECO in self.device.supported_features
                and getattr(self.device.data, "ai_eco", 0) == 1
            ):
                return PRESET_ECO

        if PRESET_SLEEP in self._preset_modes:
            if getattr(self.device.data, "sleep", 0) > 0:
                return PRESET_SLEEP

        if PRESET_BOOST in self._preset_modes:
            if getattr(self.device.data, "turbo", 0) == 1:
                return PRESET_BOOST

        return PRESET_NONE

    @property
    def fan_mode(self) -> str | None:
        self.refresh_device()
        return self.current_fan_speed_fn(self.device)

    @property
    def fan_modes(self) -> list[str]:
        return self._fan_modes

    @property
    def swing_mode(self) -> str | None:
        self.refresh_device()
        return self.current_vertical_air_direction_fn(self.device)

    @property
    def swing_modes(self) -> list[str]:
        return self._swing_modes

    @property
    def swing_horizontal_mode(self) -> str | None:
        self.refresh_device()
        return self.current_horizontal_air_direction_fn(self.device)

    @property
    def swing_horizontal_modes(self) -> list[str]:
        return self._swing_horizontal_modes

    async def async_set_temperature(self, **kwargs: Any) -> None:
        self.refresh_device()

        value = kwargs.get(ATTR_TEMPERATURE)
        if value is None:
            return

        if self.temperature_unit == UnitOfTemperature.FAHRENHEIT:
            storage = self.device.storage if self.device is not None else None
            native_step = safe_get_value(
                storage, "user_config.settings.native_temp_step", 1
            )
            temp_c = (float(value) - 32) * 5 / 9
            value = round(temp_c, 1) if native_step < 1 else round(temp_c)

        await self.iot_handler_temp.call_set_number(value)
        await self.iot_handler_temp.store_target_temp(value)
        await self.coordinator.async_refresh()
        self.async_write_ha_state()

    async def async_set_swing_mode(self, swing_mode: str) -> None:
        if self.vertical_air_direction_select_feature is not None:
            await self.iot_handler_vertical_air_direction.call_select_option(swing_mode)
            await self.coordinator.async_refresh()

    async def async_set_swing_horizontal_mode(self, swing_horizontal_mode: str) -> None:
        if self.horizontal_air_direction_select_feature is not None:
            await self.iot_handler_horizontal_air_direction.call_select_option(
                swing_horizontal_mode
            )
            await self.coordinator.async_refresh()

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        await self.iot_handler_wind_speed.call_select_option(fan_mode)
        await self.coordinator.async_refresh()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.OFF:
            await self.iot_handler_power.call_switch(0)
        else:
            await self.iot_handler_power.call_switch(1)
            await self.iot_handler_mode.call_select_option(
                map_hvac_mode_tcl_mode(hvac_mode)
            )
        await self.coordinator.async_refresh()

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if self._preset_modes is None or preset_mode not in self._preset_modes:
            _LOGGER.warning("Unsupported preset mode: %s", preset_mode)
            return

        self.refresh_device()
        if self.device is None:
            return

        desired_state: dict[str, Any] = {}
        supported = self.device.supported_features

        if DeviceFeatureEnum.SWITCH_ECO in supported:
            desired_state["ECO"] = 1 if preset_mode == PRESET_ECO else 0

        if DeviceFeatureEnum.SWITCH_AI_ECO in supported:
            desired_state["AIECOSwitch"] = 1 if preset_mode == PRESET_ECO else 0
            if preset_mode == PRESET_ECO:
                desired_state["eightAddHot"] = 0

        if (
            DeviceFeatureEnum.SELECT_SLEEP_MODE in supported
            or DeviceFeatureEnum.SWITCH_SLEEP in supported
        ):
            desired_state["sleep"] = 1 if preset_mode == PRESET_SLEEP else 0

        if DeviceFeatureEnum.INTERNAL_HAS_TURBO_PROPERTY in supported:
            if preset_mode == PRESET_BOOST:
                desired_state["turbo"] = 1
                desired_state["windSpeed"] = 6
                if DeviceFeatureEnum.INTERNAL_HAS_HIGHTEMPERATUREWIND_PROPERTY in supported:
                    desired_state["highTemperatureWind"] = 0
                if DeviceFeatureEnum.INTERNAL_HAS_SILENCESWITCH_PROPERTY in supported:
                    desired_state["silenceSwitch"] = 0
            else:
                desired_state["turbo"] = 0
                if (
                    preset_mode == PRESET_ECO
                    and DeviceFeatureEnum.SWITCH_ECO in supported
                    and DeviceFeatureEnum.INTERNAL_HAS_HIGHTEMPERATUREWIND_PROPERTY
                    in supported
                    and DeviceFeatureEnum.INTERNAL_HAS_SILENCESWITCH_PROPERTY
                    in supported
                ):
                    desired_state["highTemperatureWind"] = 0
                    desired_state["silenceSwitch"] = 0
                    desired_state["windSpeed"] = 0

        if desired_state:
            await self.coordinator.get_aws_iot().async_set_desired_state(
                self.device.device_id, desired_state
            )
            await self.coordinator.async_refresh()
            self.async_write_ha_state()

    async def async_turn_on(self) -> None:
        await self.iot_handler_power.call_switch(1)
        await self.coordinator.async_refresh()

    async def async_turn_off(self) -> None:
        await self.iot_handler_power.call_switch(0)
        await self.coordinator.async_refresh()
