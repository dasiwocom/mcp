"""Connectivity checks for editable Proteus schematics."""
from __future__ import annotations

import re

from . import dsn
from .devices import pins


class _Groups:
    def __init__(self, keys):
        self.parent = {key: key for key in keys}

    def root(self, key):
        if key not in self.parent:
            return None
        while self.parent[key] != key:
            self.parent[key] = self.parent[self.parent[key]]
            key = self.parent[key]
        return key

    def join(self, keys):
        roots = [self.root(key) for key in keys if key in self.parent]
        if roots:
            for root in roots[1:]:
                self.parent[root] = roots[0]


def _terminal_name(terminal):
    raw = terminal["label"]["text"].strip().upper()
    if terminal["device"] == "$TERGROUND":
        return "GND"
    if terminal["device"] == "$TERPOWER":
        return raw if raw not in ("", "POWER") else "VCC"
    if terminal["device"] == "$TERDEFAULT":
        return raw
    return ""


def _positive_rail(label):
    return label in {"VCC", "VDD", "VBAT", "V+"} or bool(
        re.fullmatch(r"\+?(?:[1-9]\d*(?:\.\d+)?|0\.\d*[1-9]\d*)V", label)
    )


def inspect(sheet: dsn.Sheet, required_connections=None):
    """Distinguish drawn wire chains from connections through matching labels.

    A flyback check is reported only for a diode across a relay coil with one
    identifiable positive supply and a grounded or low-side switch return.
    """
    wires = [wire for wire in sheet.wires() if wire["flags"] == 0]
    physical = _Groups(wire["start"] for wire in wires)
    named = {}
    positive_wires = []
    for obj in sheet.objects:
        if obj["type"] == "junction":
            physical.join(obj["pointers"])
        elif obj["type"] == "terminal":
            name = _terminal_name(obj)
            if name:
                pointer = obj["pointers"][0]
                named.setdefault(name, []).append(pointer)
                if obj["device"] == "$TERPOWER" and _positive_rail(name):
                    positive_wires.append(pointer)
        elif obj["type"] == "wire" and obj["flags"] == 0:
            for label in obj["labels"]:
                name = label["text"].strip().upper()
                if name:
                    named.setdefault(name, []).append(obj["start"])

    electrical = _Groups(physical.parent)
    electrical.parent.update(physical.parent)
    for pointers in named.values():
        electrical.join(pointers)
    positive_nets = {electrical.root(key) for key in positive_wires} - {None}
    grounded_nets = {electrical.root(key) for key in named.get("GND", ())} - {None}

    endpoints = {}
    relays = []
    diodes = []
    low_side_returns = set(grounded_nets)
    for component in sheet.components():
        ref = sheet.name_of(component)
        try:
            pin_table = pins(sheet, component)
        except dsn.DsnError:
            continue
        by_name = {pin["name"].upper(): ptr for pin, ptr in zip(pin_table, component["pointers"])}
        endpoints.update({f"{ref.upper()}.{name}": ptr for name, ptr in by_name.items()})
        device = component["device"].upper()
        if device.startswith("RELAY") and {"C1", "C2"} <= by_name.keys():
            relays.append((ref, electrical.root(by_name["C1"]), electrical.root(by_name["C2"])))
        if by_name.keys() == {"A", "K"} and not device.startswith(("LED", "TVS", "BIDIR")):
            diodes.append((ref, electrical.root(by_name["A"]), electrical.root(by_name["K"])))
        for control, load, ground in (("B", "C", "E"), ("G", "D", "S")):
            if {control, load, ground} == by_name.keys() and electrical.root(by_name[ground]) in grounded_nets:
                low_side_returns.add(electrical.root(by_name[load]))

    result = {}
    if required_connections is not None:
        checks = []
        for item in required_connections:
            if not item.get("a") or not item.get("b"):
                raise ValueError('Each required connection needs non-empty "a" and "b" pin names')
            a, b = item["a"], item["b"]
            left, right = a.upper(), b.upper()
            if left not in endpoints or right not in endpoints:
                checks.append({"a": a, "b": b, "status": "pin_not_found",
                               "pins_not_found": [pin for pin in (a, b) if pin.upper() not in endpoints]})
                continue
            if left == right:
                checks.append({"a": a, "b": b, "status": "same_pin"})
                continue
            ap, bp = endpoints[left], endpoints[right]
            a_net, b_net = electrical.root(ap), electrical.root(bp)
            if a_net is None or a_net != b_net:
                status = "disconnected"
            elif physical.root(ap) == physical.root(bp):
                status = "drawn"
            else:
                status = "labels_only"
            checks.append({"a": a, "b": b, "status": status})
        result["required_connections"] = checks

    flyback = []
    for relay, c1, c2 in relays:
        coil = {c1, c2}
        supply = coil & positive_nets
        if None in coil or len(coil) != 2 or len(supply) != 1:
            continue
        high = next(iter(supply))
        if not (coil - {high}) <= low_side_returns:
            continue
        high_pin, low_pin = ("C1", "C2") if c1 == high else ("C2", "C1")
        for diode, anode, cathode in diodes:
            if {anode, cathode} == coil:
                flyback.append({"relay": relay, "diode": diode,
                                "status": "ok" if cathode == high else "reversed",
                                "expected": {"cathode": f"{relay}.{high_pin}", "anode": f"{relay}.{low_pin}"}})
    if flyback:
        result["relay_flyback"] = flyback
    return result
