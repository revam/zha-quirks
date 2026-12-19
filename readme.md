# ZHA quirks (by revam)

Custom [ZHA](https://www.home-assistant.io/integrations/zha/) quirks for devices
in my house that ZHA either doesn't fully support or configures in a way that
floods the Zigbee network. Use them as is, or copy and change them.

## Installing

1. Set a custom quirks folder in `configuration.yaml`, if you don't have one:

   ```yaml
   zha:
     custom_quirks_path: /config/custom_zha_quirks/
   ```

2. Copy the files you want from `quirks/` into that folder.
3. Restart Home Assistant.
4. For the reporting changes, press **Reconfigure** on each device's page
   (Settings → Devices → the device → ⋮). Reporting is only set up when a device
   is paired or reconfigured.

One file per vendor, each complete on its own: copy only the ones you need. A
device can only have **one** quirk, so if you already use a custom quirk for one
of these models, merge them rather than copying both.

## Quirks

| File | Manufacturer | Models | What it does |
|---|---|---|---|
| `quirks/namron_lights.py` | Namron AS | 4512760, 4512761, 4512768 (in-wall lights) | slower power reporting |
| `quirks/namron_heaters.py` | Namron AS | 5401392–5401399 (panel heaters) | heater settings, slower power reporting |
| `quirks/ikea.py` | IKEA of Sweden | INSPELNING Smart plug | slower power reporting; keeps the stock child lock / disable LED |
| `quirks/shelly.py` | Shelly | EM Mini | slower power reporting, drops bogus 0 kWh totals |
| `quirks/sunricher.py` | Sunricher | HK-SL-DIM-A | slower power reporting |
| `quirks/eva.py` | Eva | Meter Reader | drops bogus 0 kWh totals; reporting untouched |

### Slower power reporting

ZHA asks mains devices with power metering to report on almost any change, so
each one sends 10–35 reports a minute. With a handful of them that is most of
the network's traffic. These quirks ask for reports at most once a minute
(frequency every 15 minutes) and only on changes of **2 W, 0.01 A, 5 V or
0.5 Hz**, scaled by each device's own multipliers and divisors. Energy totals
(kWh) and the energy dashboard are not affected. Adjust `SLOW`, `MIN_S` and
`MAX_S` near the top of a file to taste.

### Bogus 0 kWh totals

The Shelly EM Mini now and then reports its energy total as 0 for half a
minute, and the Eva reader does the same after a restart. Home Assistant reads
that as a meter reset and counts the whole total again when it comes back,
which puts thousands of phantom kWh into the energy statistics. A meter that has
been running never totals 0, so the zero is dropped before it reaches ZHA.

### Namron panel heaters

The Namron 400–1000 W panel heaters (built by Sunricher) keep their settings as
manufacturer-specific attributes on the Thermostat cluster, which ZHA doesn't
expose. `namron_heaters.py` adds:

- Power-up state (manual / last state)
- Display brightness (1–7) and display auto-off
- Open window detection, and a "window open" sensor
- Hysteresis (0.5–2.0 °C)

Attribute ids, types and scaling follow Zigbee2MQTT's Namron definitions.

## License

MIT, see [license.md](./license.md).
