from types import SimpleNamespace

from proteus_mcp import dsn, importer, wiring_checks


def part(ref, device, pins, wires):
    return {"ref": ref, "type": "component", "device": device, "pins": pins, "pointers": wires}


def wire(key):
    return {"type": "wire", "start": key, "flags": 0, "labels": []}


def rail(device, key, label=""):
    return {"type": "terminal", "device": device, "pointers": [key], "label": {"text": label}}


def sheet(parts, other):
    return SimpleNamespace(objects=other, components=lambda: parts, name_of=lambda p: p["ref"],
                           wires=lambda: [o for o in other if o["type"] == "wire"])


def fake_pins(monkeypatch):
    monkeypatch.setattr(wiring_checks, "pins", lambda _, p: [{"name": n} for n in p["pins"]])


def test_checks_direct_wire_and_same_labels_separately(monkeypatch):
    fake_pins(monkeypatch)
    design = sheet(
        [part("U1", "MCU", ["PA0", "PB1", "PB2"], [1, 4, 0]),
         part("RV1", "POT", ["3"], [2]), part("R1", "RES", ["1"], [5])],
        [wire(1), wire(2), wire(4), wire(5),
         {"type": "junction", "pointers": [1, 2, 0, 0]},
         rail("$TERDEFAULT", 4, "WARN"), rail("$TERDEFAULT", 5, "warn")],
    )
    pairs = [{"a": "U1.PA0", "b": "RV1.3"}, {"a": "U1.PB1", "b": "R1.1"},
             {"a": "U1.PB2", "b": "R1.1"}, {"a": "U1.PB2", "b": "R3.5"}]
    assert [r["status"] for r in wiring_checks.inspect(design, pairs)["required_connections"]] == [
        "drawn", "labels_only", "disconnected", "pin_not_found"
    ]


def test_relay_checks_order_of_cathode_and_anode(monkeypatch):
    fake_pins(monkeypatch)
    shared = [wire(1), wire(2), wire(3), wire(4), wire(5), wire(6), wire(7),
              {"type": "junction", "pointers": [1, 3, 5, 0]},
              {"type": "junction", "pointers": [2, 4, 6, 0]},
              rail("$TERGROUND", 7),
              rail("$TERPOWER", 5, "+5V")]
    relay = part("RL1", "RELAY", ["C1", "C2"], [1, 2])
    diode = part("D1", "1N4148", ["A", "K"], [4, 3])
    switch = part("Q1", "2N2222", ["B", "C", "E"], [0, 6, 7])
    design = sheet([relay, diode, switch], shared)
    assert wiring_checks.inspect(design)["relay_flyback"] == [
        {"relay": "RL1", "diode": "D1", "status": "ok",
         "expected": {"cathode": "RL1.C1", "anode": "RL1.C2"}}]
    diode["pointers"].reverse()
    assert wiring_checks.inspect(design)["relay_flyback"][0]["status"] == "reversed"
    assert "relay_flyback" not in wiring_checks.inspect(sheet([relay, diode], shared))
    assert "relay_flyback" not in wiring_checks.inspect(sheet([relay, diode], shared[:-1]))


def test_template_ignores_unsupported_records_after_first_part(monkeypatch):
    seed = b"hdr" + dsn.SIGNATURE + dsn.OBJECTS + b"AB?"
    body = {"type": "component", "device": "RES"}

    def decode(data, reader):
        value = reader.read(1)
        if value == b"A":
            return {"type": "graphic"}
        if value == b"B":
            return body
        raise AssertionError("later unrelated object should not be read")

    monkeypatch.setattr(dsn, "read_object", decode)
    assert importer._first_component(seed) == body
