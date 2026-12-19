"""Eva Meter Reader (HAN port): no bogus 0 kWh totals.

After a restart the reader reports 0 until the meter's hourly cumulative telegram arrives; the
zero is dropped. Its reporting is left alone: it is the live consumption of the whole house.
"""

from __future__ import annotations

import logging

from zigpy.quirks import CustomCluster
from zigpy.zcl.clusters.smartenergy import Metering
from zigpy.zcl.foundation import ZCLAttributeDef
from zhaquirks.builder import QuirkBuilder

_LOGGER = logging.getLogger(__name__)

SUMM_DELIVERED = Metering.AttributeDefs.current_summ_delivered.id



class ZeroFilterMetering(CustomCluster, Metering):
    """Metering that drops an energy total of exactly 0.

    Some meters report their total as 0 for a moment (now and then, or after a restart). Home
    Assistant reads that as a meter reset and counts the whole total again when it comes back,
    which puts thousands of phantom kWh into the energy statistics. A running meter never totals 0.
    """

    def _update_attribute(self, attrid, value) -> None:
        attr_id = attrid.id if isinstance(attrid, ZCLAttributeDef) else int(attrid)
        if attr_id == SUMM_DELIVERED and value is not None and int(value) == 0:
            _LOGGER.debug("%s: ignoring a zero current_summ_delivered", self.endpoint.device.ieee)
            return
        super()._update_attribute(attrid, value)



QuirkBuilder("Eva", "Meter Reader").replaces(ZeroFilterMetering).add_to_registry()
