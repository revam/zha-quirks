"""Namron panel heaters 540139X (400-1000 W, white and black): their own settings, slower power reporting.

The heaters are built by Sunricher and keep their settings as manufacturer-specific attributes
(code 0x1224) on the Thermostat cluster, which ZHA doesn't expose. This adds power-up state,
display brightness and auto-off, open window detection, hysteresis and a window-open sensor.
Attribute ids, types and scaling follow Zigbee2MQTT's Namron definitions
(zigbee-herdsman-converters, src/devices/namron.ts and src/lib/namron.ts).
The lights are in namron_lights.py.
"""

from __future__ import annotations

import logging

import zigpy.types as t
from zigpy.quirks import CustomCluster
from zigpy.zcl.clusters.homeautomation import ElectricalMeasurement
from zigpy.zcl.clusters.hvac import Thermostat
from zigpy.zcl.foundation import ZCLAttributeDef
from zigpy.zcl.helpers import ReportingConfig
from zhaquirks.builder import EntityType, QuirkBuilder

_LOGGER = logging.getLogger(__name__)

MIN_S, MAX_S = 60, 900
# attribute id: (change in real units, multiplier id, divisor id, min s, max s)
SLOW = {
    0x0505: (5.0, 0x0600, 0x0601, MIN_S, MAX_S),  # rms_voltage: 5 V
    0x0508: (0.01, 0x0602, 0x0603, MIN_S, MAX_S),  # rms_current: 0.01 A
    0x050B: (2.0, 0x0604, 0x0605, MIN_S, MAX_S),  # active_power: 2 W
    0x0300: (0.5, 0x0400, 0x0401, 900, 3600),  # ac_frequency: 0.5 Hz, at most every 15 min
}
# Used when a heater won't tell its multiplier/divisor; they report power in 0.1 W.
FALLBACKS = {0x0601: 10, 0x0603: 1000, 0x0605: 10, 0x0401: 100}


class SlowReportingElectricalMeasurement(CustomCluster, ElectricalMeasurement):
    """Electrical measurement that reports at most once a minute, on coarse changes.

    ZHA asks mains devices to report on almost any change, so each one sends 10-35 reports a
    minute. Thresholds are given in real units and scaled by the device's own multiplier and
    divisor. Applies when ZHA configures the device: pairing, or "Reconfigure".
    """

    FALLBACKS = FALLBACKS

    async def configure_reporting_multiple(self, config, *args, **kwargs):
        wanted = {a.id for a in config}
        scale_ids = sorted({i for attr_id, (_, m, d, *_) in SLOW.items() if attr_id in wanted for i in (m, d)})
        found = {}
        for scale_id in scale_ids:
            try:
                got, _ = await self.read_attributes([scale_id], allow_cache=True)
                value = got.get(scale_id)
            except Exception as exc:  # noqa: BLE001
                _LOGGER.debug("[%s] reading 0x%04X failed: %r", self.endpoint.device.ieee, scale_id, exc)
                value = None
            if value is None:
                value = self.get(scale_id)
            if value is not None:
                found[scale_id] = int(value)
        missing = [f"0x{i:04X}" for i in scale_ids if i not in found]
        if missing:
            _LOGGER.warning("[%s] no multiplier/divisor %s, using fallbacks", self.endpoint.device.ieee, missing)
        new = {}
        for attr, cfg in config.items():
            slow = SLOW.get(attr.id)
            if slow:
                real, mul_id, div_id, lo, hi = slow
                mul = found.get(mul_id) or 1
                div = found.get(div_id) or self.FALLBACKS.get(div_id, 1)
                cfg = ReportingConfig(lo, hi, max(1, round(real * div / mul)))
            new[attr] = cfg
        _LOGGER.info(
            "[%s] electrical measurement reporting: %s (scale %s)",
            self.endpoint.device.ieee,
            {a.name: (c.min_interval, c.max_interval, c.reportable_change) for a, c in new.items() if a.id in SLOW},
            found,
        )
        return await super().configure_reporting_multiple(new, *args, **kwargs)


HEATERS = ("5401392", "5401393", "5401394", "5401395", "5401396", "5401397", "5401398", "5401399")
SUNRICHER = 0x1224


class DisplayBrightness(t.enum8):
    """Brightness of the heater's own display, 1 (low) to 7 (high)."""

    Level_1 = 1
    Level_2 = 2
    Level_3 = 3
    Level_4 = 4
    Level_5 = 5
    Level_6 = 6
    Level_7 = 7


class DisplayAutoOff(t.enum8):
    """Whether the display turns itself off after a while."""

    Deactivated = 0
    Activated = 1


class PowerUpStatus(t.enum8):
    """What the heater does after a power cut."""

    Manual = 0
    Last_state = 1


class NamronHeaterThermostat(CustomCluster, Thermostat):
    """Thermostat cluster with Namron's private settings."""

    class AttributeDefs(Thermostat.AttributeDefs):
        """Standard attributes plus the Sunricher ones."""

        display_brightness = ZCLAttributeDef(id=0x1000, type=DisplayBrightness, manufacturer_code=SUNRICHER)
        display_auto_off = ZCLAttributeDef(id=0x1001, type=DisplayAutoOff, manufacturer_code=SUNRICHER)
        power_up_status = ZCLAttributeDef(id=0x1004, type=PowerUpStatus, manufacturer_code=SUNRICHER)
        window_open_detection = ZCLAttributeDef(id=0x1009, type=t.uint8_t, manufacturer_code=SUNRICHER)
        hysteresis = ZCLAttributeDef(id=0x100A, type=t.uint8_t, manufacturer_code=SUNRICHER)
        window_open = ZCLAttributeDef(id=0x100B, type=t.uint8_t, manufacturer_code=SUNRICHER)


Defs = NamronHeaterThermostat.AttributeDefs

for model in HEATERS:
    (
        QuirkBuilder("NAMRON AS", model)
        .replaces(NamronHeaterThermostat)
        .replaces(SlowReportingElectricalMeasurement)
        .enum(
            attribute_name=Defs.power_up_status.name,
            enum_class=PowerUpStatus,
            cluster_id=Thermostat.cluster_id,
            translation_key="power_up_status",
            fallback_name="Power-up state",
            entity_type=EntityType.CONFIG,
        )
        .enum(
            attribute_name=Defs.display_brightness.name,
            enum_class=DisplayBrightness,
            cluster_id=Thermostat.cluster_id,
            translation_key="display_brightness",
            fallback_name="Display brightness",
            entity_type=EntityType.CONFIG,
        )
        .enum(
            attribute_name=Defs.display_auto_off.name,
            enum_class=DisplayAutoOff,
            cluster_id=Thermostat.cluster_id,
            translation_key="display_auto_off",
            fallback_name="Display auto-off",
            entity_type=EntityType.CONFIG,
        )
        .switch(
            attribute_name=Defs.window_open_detection.name,
            cluster_id=Thermostat.cluster_id,
            translation_key="window_open_detection",
            fallback_name="Open window detection",
            entity_type=EntityType.CONFIG,
        )
        .number(
            attribute_name=Defs.hysteresis.name,
            cluster_id=Thermostat.cluster_id,
            min_value=0.5,
            max_value=2.0,
            step=0.1,
            multiplier=0.1,
            unit="°C",
            translation_key="hysteresis",
            fallback_name="Hysteresis",
            entity_type=EntityType.CONFIG,
        )
        .binary_sensor(
            attribute_name=Defs.window_open.name,
            cluster_id=Thermostat.cluster_id,
            attribute_converter=lambda value: bool(value),
            translation_key="window_open",
            fallback_name="Window open",
            entity_type=EntityType.STANDARD,
        )
        .add_to_registry()
    )
