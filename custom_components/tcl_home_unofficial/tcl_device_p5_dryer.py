"""Read the TCL P5 dryer's reported program state."""

from dataclasses import dataclass


@dataclass(frozen=True)
class P5DryerState:
    program: str | None
    remaining_minutes: int | None = None

    @classmethod
    def from_shadow(cls, shadow: dict | None) -> "P5DryerState":
        state = (shadow or {}).get("state")
        reported = state.get("reported") if isinstance(state, dict) else None
        if not isinstance(reported, dict):
            return cls(None)

        power = reported.get("powerSwitch")
        run_status = reported.get("washShellRunStatus")
        if type(power) is int and power == 0:
            return cls("off")
        if type(power) is int and power == 1 and type(run_status) is int:
            if run_status == 2:
                remaining = reported.get("washShellRunningTime")
                if type(remaining) is not int or remaining < 0:
                    remaining = None
                return cls("running", remaining)
            cycle_status = reported.get("lowerShellWashingStatus")
            if run_status == 0 and type(cycle_status) is int and cycle_status == 0:
                return cls("ready")
        return cls(None)
