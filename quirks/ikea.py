"""IKEA INSPELNING smart plug: slower power reporting.

Keeps everything the stock zhaquirks quirk (ikea/plug_g2.py) adds, since a device gets one quirk:
no LevelControl, plus the child lock and disable LED switches.
"""

from __future__ import annotations

import logging

from zigpy.quirks import CustomCluster
from zigpy.zcl.clusters.homeautomation import ElectricalMeasurement
from zigpy.zcl.helpers import ReportingConfig
from zigpy.zcl.clusters.general import LevelControl
from zhaquirks.builder import QuirkBuilder
from zhaquirks.ikea import IKEA
from zhaquirks.ikea.plug_g2 import IkeaSmartPlugCluster

_LOGGER = logging.getLogger(__name__)

MIN_S, MAX_S = 60, 900
# attribute id: (change in real units, multiplier id, divisor id, min s, max s)
SLOW = {
    0x0505: (5.0, 0x0600, 0x0601, MIN_S, MAX_S),  # rms_voltage: 5 V
    0x0508: (0.01, 0x0602, 0x0603, MIN_S, MAX_S),  # rms_current: 0.01 A
    0x050B: (2.0, 0x0604, 0x0605, MIN_S, MAX_S),  # active_power: 2 W
    0x0300: (0.5, 0x0400, 0x0401, 900, 3600),  # ac_frequency: 0.5 Hz, at most every 15 min
}
# Used when a device won't tell its multiplier/divisor; a subclass can override per device family.
FALLBACKS = {0x0601: 10, 0x0603: 1000, 0x0605: 1, 0x0401: 100}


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



(
    QuirkBuilder(IKEA, "INSPELNING Smart plug")
    .removes(LevelControl.cluster_id)
    .replaces(IkeaSmartPlugCluster)
    .replaces(SlowReportingElectricalMeasurement)
    .switch(
        IkeaSmartPlugCluster.AttributeDefs.child_lock.name,
        IkeaSmartPlugCluster.cluster_id,
        translation_key="child_lock",
        fallback_name="Child lock",
    )
    .switch(
        IkeaSmartPlugCluster.AttributeDefs.enable_led.name,
        IkeaSmartPlugCluster.cluster_id,
        off_value=1,
        on_value=0,
        translation_key="disable_led",
        fallback_name="Disable LED",
    )
    .add_to_registry()
)
