# GeoDrops for Home Assistant

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/geodrops-logo-dark.svg">
    <img src="assets/geodrops-logo-light.svg" alt="GeoDrops" width="300">
  </picture>
</p>

Home Assistant integration for GeoDrops soil moisture sensors, backed by GeoDrops' public BigQuery table (they have no official HA integration or REST API — BigQuery is what they point developers to).

Each configured sensor becomes its own HA Device with entities for moisture, moisture index, soil temperature, battery, data age, and more. The per-depth moisture/temperature breakdown and a handful of diagnostic entities are disabled by default and can be turned on per-device if wanted.

## Irrigation decision

Every device gets a **Needs Water** binary sensor, and the integration adds one hub-level **GeoDrops → Irrigation Needed** binary sensor that ORs those votes together.

A spot votes "needs water" when:

- its GeoDrops **moisture index** (0–5, calibrated overall dryness — fleet averages: 1 ≈ 65% moisture, 3 ≈ 79%, 5 ≈ 95%) has dropped **to or below the needs-water threshold** (default index ≤ 1),
- and it has not yet recovered to the **watered-enough threshold** (default index ≥ 3) — the gap is hysteresis so a spot hovering on the line doesn't chatter the sprinklers,
- and the reading is trustworthy (calibrated, `qcn` ≥ 1, not mid-recalibration or faulted),
- and it isn't currently raining there.

> The `DW_M_LOW*` `nextAction` flag is **not** used for this — across the fleet it fires even on soil at index 4 (~88% moisture); it's a per-depth "one layer reads low" note, not a root-zone dryness signal. The depths it names are still shown on the *Low Moisture Depths* sensor for context.

Both thresholds are set in the integration's options (Settings → Devices & services → GeoDrops → Configure), on the same screen as the device serials.

`Irrigation Needed` exposes attributes for automations/debugging: `dry_serials`, `dry_but_raining_serials`, `not_reporting_serials`, `evaluated_serials`, `dry_index_threshold`, `wet_index_threshold`.

Wire it to OpenSprinkler yourself, e.g. an automation that starts a program/zone when `binary_sensor.geodrops_irrigation_needed` turns `on` (and, if you like, stops it when it turns `off`). This keeps GeoDrops and OpenSprinkler decoupled.

GeoDrops readings update roughly every 3-6 hours on their end, so this integration polls BigQuery every 20 minutes but won't see new values more often than the sensors actually report.

# Requirements

Before installing, you need:

1. A Google Cloud project with the BigQuery API enabled
2. A service account (scoped to BigQuery Job User + BigQuery Data Viewer) with a downloaded JSON key, placed somewhere Home Assistant can read it (e.g. `/config/geodrops-service-account.json`)
3. The serial number(s) (`mfgSn`) of your GeoDrops device(s)

<!-- ha-marketplace:exclude-start -->
# Installation

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=theOrakle&repository=geodrops&category=integration)

The button above opens this repository in your Home Assistant. On Home Assistant 2026.10 or older it opens HACS instead, if you have it installed.

## Marketplace (Home Assistant 2026.11 and newer)

Home Assistant 2026.11 replaced HACS with the built-in Marketplace. This integration is not in the Marketplace catalog, so you add it from its GitHub link first.

1. Go to **Settings** → **Marketplace**. The first time, accept the community-content warning (**I understand the risks and agree** → **Continue**).
2. Select **Add from link** in the upper-right corner.
3. Enter `theOrakle/geodrops` under **GitHub link** and select **Add**. If you haven't connected GitHub yet, Home Assistant asks you to connect it first.
4. Open **GeoDrops** and select **Install**.
5. Check the version and select **Install** again.
6. Select **Restart Home Assistant**, then continue with [Configuration](#configuration).

Already installed through HACS? You don't need to do anything. Home Assistant moved it to the Marketplace when you updated to 2026.11, and it keeps receiving updates.

<details>
<summary>HACS (Home Assistant 2026.10 and older)</summary>

1. Open **HACS**.
2. Click the three-dot menu (⋮) in the top right corner and select **Custom repositories**.
3. Enter `https://github.com/theOrakle/geodrops` under _Add custom repository URL_, select **Integration** as the _Type_, and click **Add**.
4. Close the _Custom repositories_ window.
5. Search for **GeoDrops**, open it, and click **Download**.
6. Restart Home Assistant, then continue with [Configuration](#configuration).

</details>

## Manual installation

1. Download or clone this repository.
2. Copy the **custom_components/geodrops** folder into the **custom_components** folder of your Home Assistant configuration directory.
   - An easy way to do this is using the [Samba add-on](https://www.home-assistant.io/getting-started/configuration/#editing-configuration-via-sambawindows-networking), but feel free to do so however you want.
3. Restart Home Assistant, then continue with [Configuration](#configuration).

A manual install doesn't tell you when a new version is out, and you repeat these steps for every update. Installing through the Marketplace gives you an update entity, so new versions show up under **Settings** → **Updates**.
<!-- ha-marketplace:exclude-end -->

# Configuration

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=geodrops)

There is a config flow for this integration. After installing the custom component:

1. Go to **Settings** → **Devices & services**
2. Click **+ Add integration** (bottom right) to set up a new integration
3. Search for **GeoDrops** and click on it
4. Enter the path to your service account JSON key and your device serial number(s), comma-separated
5. You will be guided through the rest of the setup process via the config flow

# Updating

New versions show up under **Settings** → **Updates**. Install the update and restart Home Assistant.

# Actions

This integration does not provide any actions. Control devices through the entities it creates (for example with the standard `switch`, `light`, `select` or `climate` actions).

# Removing the integration

1. Go to **Settings** → **Devices & services**, open **GeoDrops**, click the three-dot menu (⋮) next to the entry and choose **Delete**. The GeoDrops sensor entry, its devices and its entities are removed.
2. Remove the integration's files:
   - **Marketplace:** Home Assistant asks _Also uninstall GeoDrops?_ right after the delete. Select **Uninstall**. If you chose **Keep**, go to **Settings** → **Marketplace**, open **GeoDrops**, click the three-dot menu (⋮) and choose **Uninstall**.
   - **HACS (Home Assistant 2026.10 and older):** open **HACS**, find **GeoDrops**, click the three-dot menu (⋮) and choose **Remove**.
   - **Manual install:** delete the **custom_components/geodrops** folder.
3. Restart Home Assistant.

---
