from homeassistant.core import HomeAssistant
import logging
from homeassistant.helpers import storage
from .const import get_device_self_dignose_storege_key

_LOGGER = logging.getLogger(__name__)


class SelfDiagnostics:
    def __init__(self, hass: HomeAssistant, device_id: str) -> None:
        self.hass = hass
        self.device_id = device_id
        self.init_state: dict[str, any] | None = None
        self.init_desc: str | None = None
        self.prev_state: dict[str, any] | None = None
        self.steps: list[any] = []
        self.ignored_properties = ["capabilities", "errorCode", "authFlag"]

    async def get_stored_data(self) -> dict[str, any] | None:
        key = get_device_self_dignose_storege_key(self.device_id)
        data_storage: storage.Store[dict] = storage.Store(
            hass=self.hass, version=1, key=key
        )
        data = await data_storage.async_load()
        return data

    async def set_stored_data(self, data: dict[str, any]) -> dict[str, any] | None:
        key = get_device_self_dignose_storege_key(self.device_id)
        data_storage: storage.Store[dict] = storage.Store(
            hass=self.hass, version=1, key=key
        )

        await data_storage.async_save(data=data)

    async def clearStorage(self):
        await self.set_stored_data(None)

    async def addState(
        self, action_description: str, aws_thing: dict[str, any]
    ) -> None:
        is_first = False
        if self.init_state is None:
            stored = await self.get_stored_data()
            if stored is not None:
                self.init_state = stored.get("initState", None)
                self.init_desc = stored.get("initDesc", None)
                self.prev_state = stored.get("prevState", None)
                self.steps = stored.get("steps") or []
            else:
                self.init_state = aws_thing
                self.init_desc = action_description
                is_first = True

        _LOGGER.info(
            "Adding self diagnostics state for action: %s (is_first:%s)",
            action_description,
            is_first,
        )
        if not is_first:
            metadata = aws_thing.get("metadata") or {}
            metadata_desired = metadata.get("desired") or {}
            metadata_reported = metadata.get("reported") or {}
            prev_metadata = (self.prev_state or {}).get("metadata") or {}
            prev_metadata_desired = prev_metadata.get("desired") or {}
            prev_metadata_reported = prev_metadata.get("reported") or {}
            changed_desired_keys = []
            changed_reported_keys = []
            all_keys = (
                metadata_desired.keys()
                | metadata_reported.keys()
                | prev_metadata_desired.keys()
                | prev_metadata_reported.keys()
            )
            for key in all_keys:
                if key not in self.ignored_properties:
                    ts_d = (metadata_desired.get(key) or {}).get("timestamp", None)
                    ts_r = (metadata_reported.get(key) or {}).get("timestamp", None)
                    prev_ts_d = (prev_metadata_desired.get(key) or {}).get("timestamp", None)
                    prev_ts_r = (prev_metadata_reported.get(key) or {}).get("timestamp", None)
                    if ts_d != prev_ts_d:
                        changed_desired_keys.append(key)
                    if ts_r != prev_ts_r:
                        changed_reported_keys.append(key)

            step_data = {
                "actionDescription": action_description,
                "changedDesiredKeys": changed_desired_keys,
                "changedReportedKeys": changed_reported_keys,
                "changedDesiredData": {},
                "changedReportedData": {},
            }

            aws_state = aws_thing.get("state") or {}
            aws_state_desired = aws_state.get("desired") or {}
            aws_state_reported = aws_state.get("reported") or {}
            prev_state = (self.prev_state or {}).get("state") or {}
            prev_state_desired = prev_state.get("desired") or {}
            prev_state_reported = prev_state.get("reported") or {}

            for key in changed_desired_keys:
                currentData = aws_state_desired.get(key)
                prevData = prev_state_desired.get(key)
                step_data["changedDesiredData"][key] = {
                    "from": prevData,
                    "to": currentData,
                }

            for key in changed_reported_keys:
                currentData = aws_state_reported.get(key)
                prevData = prev_state_reported.get(key)
                step_data["changedReportedData"][key] = {
                    "from": prevData,
                    "to": currentData,
                }

            if self.steps is None:
                self.steps = []
            self.steps.append(step_data)

        self.prev_state = aws_thing
        await self.set_stored_data(
            {
                "initState": self.init_state,
                "initDesc": self.init_desc,
                "prevState": aws_thing,
                "steps": self.steps,
            }
        )
