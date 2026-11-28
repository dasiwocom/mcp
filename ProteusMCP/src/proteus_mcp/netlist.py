"""Reader for logical SDF exports produced by Proteus."""
from dataclasses import dataclass, field


@dataclass
class Part:
    ref: str
    device: str
    value: str
    properties: dict[str, str] = field(default_factory=dict)


def _pin_key(ref, pin):
    return ref.upper(), pin.replace("$", "").upper()


@dataclass
class Netlist:
    parts: dict[str, Part]
    nets: dict[str, list[tuple[str, str]]]
    power: set[str]
    _by_pin: dict = field(init=False, repr=False, compare=False)
    _by_part: dict = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        self._by_pin = {}
        self._by_part = {}
        for net, endpoints in self.nets.items():
            for ref, pin in endpoints:
                self._by_pin.setdefault(_pin_key(ref, pin), net)
                self._by_part.setdefault(ref.upper(), {})[pin] = net

    def net_of(self, ref, pin):
        return self._by_pin.get(_pin_key(ref, pin))

    def connected(self, a, b):
        first = self.net_of(*a)
        return first is not None and first == self.net_of(*b)

    def pins_of(self, ref):
        return self._by_part.get(ref.upper(), {}).copy()

    def summary(self, include_single=False):
        parts = {name: {"device": part.device, "value": part.value} for name, part in self.parts.items()}
        groups = {name: [f"{ref}.{pin}" for ref, pin in pins]
                  for name, pins in self.nets.items() if include_single or len(pins) > 1 or name in self.power}
        return {"parts": parts, "nets": groups}


def _fields(line):
    fields, start, quoted = [], 0, False
    for cursor, char in enumerate(line):
        if char == '"':
            quoted = not quoted
        elif char == "," and not quoted:
            fields.append(line[start:cursor])
            start = cursor + 1
    fields.append(line[start:])
    return fields


class _SdfRows:
    def __init__(self, text):
        self.rows = iter((i, line.strip()) for i, line in enumerate(text.splitlines(), 1) if line.strip())

    def section(self, name):
        for number, text in self.rows:
            fields = _fields(text)
            if fields[0] == name:
                return self.count(fields, number)
        raise ValueError(f"Missing {name} section in Proteus SDF")

    @staticmethod
    def count(fields, number):
        try:
            size = int(fields[1])
            if size >= 0:
                return size
        except (ValueError, IndexError):
            pass
        raise ValueError(f"Invalid SDF record count on line {number}")

    def take(self, section):
        row = next(self.rows, None)
        if row is None or row[1].startswith("*"):
            raise ValueError(f"Unexpected end of {section} in Proteus SDF")
        return row[0], _fields(row[1])


def parse(text: str) -> Netlist:
    rows = _SdfRows(text)
    parts, nets, power = {}, {}, set()
    for _ in range(rows.section("*PARTLIST")):
        number, record = rows.take("PARTLIST")
        if len(record) < 3 or not record[0] or record[0] in parts:
            raise ValueError(f"Invalid SDF part on line {number}")
        ref, device, value = record[:3]
        props = dict(item.split("=", 1) for item in record[3:] if "=" in item)
        parts[ref] = Part(ref, device, value, props)
    for _ in range(rows.section("*NETLIST")):
        number, record = rows.take("NETLIST")
        name = record[0]
        if not name or name in nets:
            raise ValueError(f"Invalid SDF net on line {number}")
        members = []
        for _ in range(rows.count(record, number)):
            member_line, member = rows.take(f"net {name}")
            if len(member) < 2:
                raise ValueError(f"Invalid SDF net member on line {member_line}")
            if len(member) > 2:
                members.append((member[0], ",".join(member[2:])))
        nets[name] = members
        if any(field.strip().upper() == "CLASS=POWER" for field in record[2:]):
            power.add(name)
    return Netlist(parts, nets, power)
