# ZhongHong (中宏/中弘) VRF gateway platform

`unihome/platforms/zhonghong/` connects UniHome to a ZhongHong central air-conditioning
gateway. Each indoor unit on the gateway's RS-485 bus becomes one HA `climate` entity.

## Setup

Panel → Settings → **ZhongHong 空调网关**: type the gateway IP (port 9999 and gateway
number 1 are the defaults). It stays off until an address is entered. There is no
discovery and no LAN scan. Raw `options["platforms"]["zhonghong"]` (see the package
docstring) overrides the panel section.

The gateway accepts **one TCP client at a time**. If Home Assistant's own `zhong_hong`
integration is connected to the same gateway, turn that one off before enabling this
platform, or the two will take the socket from each other.

## Behaviour

* One persistent socket per gateway. On connect: one bus-list query and one
  status-of-all query. After that the gateway pushes a status frame whenever a unit
  changes; units are never polled.
* Idle health probe: when nothing arrived for 60 s, one status-of-all query; 3 unanswered
  probes in a row (10 s each) close the socket. Reconnects back off 1 s → 60 s
  (`unihome/net/backoff.py`), reset after a stable session.
* Writes are optimistic: the new value is published at once, the frame is sent, and the
  gateway's byte-for-byte echo confirms receipt (3 s). No echo → the old value is
  restored and the write returns code -2. A status push that still shows the old value
  within 8 s is ignored; after 8 s the reported value wins.
* Units stay available through short drops; they go unavailable 30 s after the socket is
  lost if it has not come back.
* Path Health: `miio_lan#zhonghong:<host>:<port>`, connected/error state, last error type,
  RTT from the probe and from write echoes.

## Protocol facts (clean room)

Learned by reading `zhong-hong-hvac` 1.0.21 (PyPI; repository crhan/ZhongHongHVAC and the
azureology fork) and Home Assistant's `zhong_hong` platform. All three are **Apache-2.0**,
not MIT, so nothing is vendored under `third_party/`: the code here is written from the
facts below only.

* Frame: `gateway, function, control, count, payload…, checksum`; checksum = sum of all
  previous bytes mod 256.
* Function 0x50 status. Control 0x01 one unit, 0x0F several, 0xFF all → `count` records of
  10 bytes: outdoor, indoor, power (bit 0), target °C, mode, fan, room °C, error, 2 spare.
  Control 0x02 → bus list, `count` records of 3 bytes: outdoor, indoor, online.
* Writes: 0x31 power (1/0), 0x32 target temperature, 0x33 mode, 0x34 fan; value in the
  control byte, count 1, payload = outdoor, indoor. The gateway echoes the frame back,
  then pushes a status frame once the unit changed.
* "Every unit" queries put 0xFF in count with payload `FF FF`.
* Mode: 0x01 cool, 0x02 dry, 0x04 fan only, 0x08 heat. Fan: 0x01 high, 0x02 medium,
  0x03 medium-high, 0x04 low, 0x05 medium-low. Target range 16–30 °C.
* Defaults: TCP port 9999, gateway address 1.

Unlike the reference driver (whose checksum check compares a value with itself), this
reader verifies every checksum and resynchronises byte by byte; a mismatch on the real
gateway would show up as `dropped_bytes` in the transport snapshot.

## Tests

`tests/zhong1/` runs everything against a loopback fake gateway (`fake_gateway.py`,
127.0.0.1, hand-written frames). Nothing connects to the real gateway or any LAN host.
