"""Tremor is off. This step records that and does not score anything."""


def forecast(state: dict) -> dict:
    trace = list(state.get("trace") or [])
    trace.append("forecast")
    return {"tremor": None, "trace": trace}
