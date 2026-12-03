"""Round 13 canonical HA button trigger aliases alongside raw MIoT/BLE/Zigbee event types."""
from __future__ import annotations

import pytest

from custom_components.unihome import device_trigger as dt
from unihome.ble import catalog as ble_catalog
from unihome.core import bus as topics
from unihome.core.entities import EntityDesc, EventRef, Platform
from unihome.core.types import DeviceInfo, Event, TransportKind
from unihome.transports.gateway_root.converters import zigbee

from .conftest import DOMAIN

NS = "miot-spec-v2"
REMOTE_URN = f"urn:{NS}:device:remote-control:0000A021:fake-rc:1"
REMOTE_SPEC = {
    "type": REMOTE_URN,
    "description": "Wireless Switch",
    "services": [
        {
            "iid": 2,
            "type": f"urn:{NS}:service:switch-sensor:00007828:fake:1",
            "description": "Switch Sensor",
            "properties": [],
            "actions": [],
            "events": [
                {"iid": 1, "type": f"urn:{NS}:event:click:00005007:fake:1", "description": "Click", "arguments": []},
                {
                    "iid": 2,
                    "type": f"urn:{NS}:event:double-click:00005008:fake:1",
                    "description": "Double Click",
                    "arguments": [],
                },
                {
                    "iid": 3,
                    "type": f"urn:{NS}:event:long-press:00005009:fake:1",
                    "description": "Long Press",
                    "arguments": [],
                },
            ],
        }
    ],
}


def _device_id(hass, did: str) -> str:
    from homeassistant.helpers import device_registry as dr

    dev = dr.async_get(hass).async_get_device({(DOMAIN, did)})
    assert dev is not None
    return dev.id


@pytest.fixture
async def loaded_remote(hass, harness, spec_loader):
    spec_loader.add(REMOTE_SPEC)
    harness.add(
        TransportKind.XIAOMIHUB,
        [DeviceInfo(did="6001", model="fake.remote.v1", name="Wall Remote", urn=REMOTE_URN)],
    )
    harness.probe_open.add(("127.0.0.1", 1883))
    entry = await harness.setup()
    await hass.async_block_till_done()
    return entry, harness.transports[TransportKind.XIAOMIHUB]


async def test_miot_spec_events_expose_and_fire_canonical_button_aliases(hass, loaded_remote):
    _entry, t = loaded_remote
    dev_id = _device_id(hass, "6001")
    triggers = await dt.async_get_triggers(hass, dev_id)
    pairs = {(tr["subtype"], tr["type"]) for tr in triggers}

    # Raw triggers remain intact alongside canonical HA button aliases.
    assert ("event_2_1", "click") in pairs
    assert ("event_2_1", "button_short_press") in pairs
    assert ("event_2_2", "double-click") in pairs
    assert ("event_2_2", "button_double_press") in pairs
    assert ("event_2_3", "long-press") in pairs
    assert ("event_2_3", "button_long_press") in pairs

    # Mismatched alias on single-click-only subtype is rejected.
    with pytest.raises(dt.InvalidDeviceAutomationConfig):
        await dt.async_validate_trigger_config(
            hass,
            {
                "platform": "device",
                "domain": DOMAIN,
                "device_id": dev_id,
                "subtype": "event_2_1",
                "type": "button_double_press",
            },
        )

    alias_fired: list[dict] = []
    raw_fired: list[dict] = []
    cfg_alias = await dt.async_validate_trigger_config(
        hass,
        {
            "platform": "device",
            "domain": DOMAIN,
            "device_id": dev_id,
            "subtype": "event_2_2",
            "type": "button_double_press",
        },
    )
    cfg_raw = await dt.async_validate_trigger_config(
        hass,
        {
            "platform": "device",
            "domain": DOMAIN,
            "device_id": dev_id,
            "subtype": "event_2_2",
            "type": "double-click",
        },
    )
    unsub_a = await dt.async_attach_trigger(hass, cfg_alias, alias_fired.append, {"trigger_id": "canon"})
    unsub_r = await dt.async_attach_trigger(hass, cfg_raw, raw_fired.append, {"trigger_id": "raw"})

    # Single click on event_2_1 does not fire event_2_2 double-press listeners.
    t.bus.publish(topics.EVENT, Event("6001", 2, 1, []))
    # Double click on event_2_2 fires BOTH canonical and raw listeners.
    t.bus.publish(topics.EVENT, Event("6001", 2, 2, [{"piid": 1, "value": 2}]))
    await hass.async_block_till_done()

    assert len(alias_fired) == 1
    assert alias_fired[0]["trigger"]["type"] == "button_double_press"
    assert alias_fired[0]["trigger"]["subtype"] == "event_2_2"
    assert alias_fired[0]["trigger"]["event_type"] == "double-click"
    assert alias_fired[0]["trigger"]["arg_1"] == 2
    assert alias_fired[0]["trigger"]["trigger_id"] == "canon"

    assert len(raw_fired) == 1
    assert raw_fired[0]["trigger"]["type"] == "double-click"
    assert raw_fired[0]["trigger"]["arg_1"] == 2

    unsub_a()
    unsub_r()


async def test_catalog_ble_and_zigbee_action_entities_support_all_three_button_aliases(hass, loaded_remote):
    entry, t = loaded_remote
    rt = entry.runtime_data
    dev_id = _device_id(hass, "6001")

    # 1. BLE catalog button (profile 5480: button_1_single, button_1_double, button_1_hold)
    ble_action = next(e for e in ble_catalog.ble_entities(5480) if e.key == "action")
    rt.manager.descs["6001"] = [ble_action]
    ble_types = [tr["type"] for tr in await dt.async_get_triggers(hass, dev_id)]
    assert {"button_1_single", "button_1_double", "button_1_hold"} <= set(ble_types)
    assert {"button_short_press", "button_double_press", "button_long_press"} <= set(ble_types)

    short_hits: list[dict] = []
    double_hits: list[dict] = []
    long_hits: list[dict] = []
    u1 = await dt.async_attach_trigger(
        hass,
        {"platform": "device", "domain": DOMAIN, "device_id": dev_id, "subtype": "action", "type": "button_short_press"},
        short_hits.append,
    )
    u2 = await dt.async_attach_trigger(
        hass,
        {"platform": "device", "domain": DOMAIN, "device_id": dev_id, "subtype": "action", "type": "button_double_press"},
        double_hits.append,
    )
    u3 = await dt.async_attach_trigger(
        hass,
        {"platform": "device", "domain": DOMAIN, "device_id": dev_id, "subtype": "action", "type": "button_long_press"},
        long_hits.append,
    )

    t.bus.publish(topics.EVENT, Event("6001", 2, 1, []))
    t.bus.publish(topics.EVENT, Event("6001", 2, 2, [{"action": "button_1_double"}]))
    t.bus.publish(topics.EVENT, Event("6001", 6, 2, [{"piid": 1, "value": "button_1_hold"}]))
    await hass.async_block_till_done()

    assert [h["trigger"]["event_type"] for h in short_hits] == ["button_1_single"]
    assert [h["trigger"]["event_type"] for h in double_hits] == ["button_1_double"]
    assert [h["trigger"]["event_type"] for h in long_hits] == ["button_1_hold"]
    u1()
    u2()
    u3()

    # 2. Zigbee button with multiple raw synonyms (single/double/double_click/hold/both_click)
    multi_desc = EntityDesc(
        platform=Platform.EVENT,
        key="action",
        name="Action",
        siid=2,
        events={"e": EventRef(2, 1)},
        options={
            "event_types": ["single", "double", "double_click", "hold", "long_press", "both_click", "button_short_press"],
        },
    )
    rt.manager.descs["6001"] = [multi_desc]
    tr_list = await dt.async_get_triggers(hass, dev_id)
    type_list = [tr["type"] for tr in tr_list]
    # Pre-existing button_short_press is not duplicated.
    assert type_list.count("button_short_press") == 1
    assert type_list.count("button_double_press") == 1
    assert type_list.count("button_long_press") == 1
    assert "both_click" in type_list

    dbl_synonym_hits: list[dict] = []
    u_dbl = await dt.async_attach_trigger(
        hass,
        {"platform": "device", "domain": DOMAIN, "device_id": dev_id, "subtype": "action", "type": "button_double_press"},
        dbl_synonym_hits.append,
    )
    t.bus.publish(topics.EVENT, Event("6001", 2, 1, [{"action": "double"}]))
    t.bus.publish(topics.EVENT, Event("6001", 2, 1, [{"action": "double_click"}]))
    t.bus.publish(topics.EVENT, Event("6001", 2, 1, [{"action": "both_click"}]))
    await hass.async_block_till_done()
    assert [h["trigger"]["event_type"] for h in dbl_synonym_hits] == ["double", "double_click"]
    u_dbl()

    # 3. Non-button action entities (cube) do not get button_*_press aliases and reject them on attach.
    cube_action = next(e for e in zigbee.entities_for("lumi.sensor_cube") if e.key == "action")
    rt.manager.descs["6001"] = [cube_action]
    cube_types = {tr["type"] for tr in await dt.async_get_triggers(hass, dev_id)}
    assert cube_types.isdisjoint({"button_short_press", "button_double_press", "button_long_press"})
    with pytest.raises(dt.InvalidDeviceAutomationConfig):
        await dt.async_attach_trigger(
            hass,
            {"platform": "device", "domain": DOMAIN, "device_id": dev_id, "subtype": "action", "type": "button_short_press"},
            lambda _: None,
        )
