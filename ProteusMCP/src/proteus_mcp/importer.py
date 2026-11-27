"""File-level import of single-unit devices into Proteus 8.6 projects.

The 8.6 DSN stores a project-local copy of the symbols it uses.  This module
imports a device and its required glyphs from the installed library, then adds
an unconnected instance to ROOT.DSN.  The project is never opened for editing;
Proteus itself remains the authority for netlist compilation and simulation.
"""
from __future__ import annotations

import copy
import re
import struct
import zipfile
from pathlib import Path

from . import dsn, paths, pdsprj, schematic
from .devices import pin_table


def _definition_groups(data: bytes) -> dict:
    """Read the two length-delimited symbol and device groups before the root sheet."""
    root = data.find(dsn.SIGNATURE)
    if root <= 0:
        raise dsn.DsnError("missing root circuit section")
    for marker in (m.start() for m in re.finditer(b"\xfe\xff", data[:root])):
        try:
            pos, groups = marker, []
            for _ in range(2):
                if data[pos:pos + 2] != b"\xfe\xff":
                    raise ValueError
                pos += 2
                entries = {}
                while data[pos] != 0:
                    start, length = pos, data[pos]
                    if not length:
                        raise ValueError
                    name = data[pos + 1:pos + 1 + length].decode("ascii")
                    body = pos + 1 + length + 4
                    size = struct.unpack_from("<I", data, body)[0]
                    end = body + size
                    if size < 4 or end > root - 4 or name in entries:
                        raise ValueError
                    entries[name] = {"entry": data[start:end], "body": data[body:end]}
                    pos = end
                pos += 1
                groups.append(entries)
            if pos == root - 4:
                return {"start": marker, "end": pos, "graphics": groups[0], "devices": groups[1]}
        except (UnicodeDecodeError, struct.error, IndexError, ValueError):
            continue
    raise dsn.DsnError("unsupported embedded library directory")


def _lib_definition(name: str, library_name: str | None = None) -> tuple[dict, bytes]:
    """Return one exact v400 device record from Proteus's installed LIB files."""
    root = paths.PROTEUS_DIR / "LIBRARY"
    wanted = name.casefold()
    hits = []
    for path in sorted(root.glob("*.LIB")):
        if library_name and path.stem.casefold() != Path(library_name).stem.casefold():
            continue
        try:
            with path.open("rb") as stream:
                header = stream.read(32)
                if len(header) != 32 or not header.startswith(b"DEVICE LIBRARY\x1a\0"):
                    continue
                version, capacity = struct.unpack_from("<II", header, 16)
                count = struct.unpack_from("<H", header, 24)[0]
                if version != 400 or not 0 < count <= capacity <= 65535:
                    continue
                directory = stream.read(capacity * 80)
                if len(directory) != capacity * 80:
                    continue
                for index in range(count):
                    record = directory[index * 80:(index + 1) * 80]
                    device = record[:64].split(b"\0", 1)[0].decode("latin-1")
                    if device.casefold() != wanted:
                        continue
                    offset, timestamp = struct.unpack_from("<II", record, 64)
                    stream.seek(offset)
                    length_raw = stream.read(4)
                    if len(length_raw) != 4:
                        continue
                    size = struct.unpack("<I", length_raw)[0]
                    if size < 24 or size > 32 * 1024 * 1024:
                        continue
                    body = length_raw + stream.read(size - 4)
                    if len(body) == size:
                        hits.append(({"device": device, "library": path.stem,
                                      "timestamp": timestamp}, body))
        except (OSError, ValueError, struct.error):
            continue
    if len(hits) != 1:
        options = sorted({entry["library"] for entry, _ in hits})
        raise dsn.DsnError(f"expected one installed definition for {name!r}; matching libraries: {options}; "
                           "pass library= from library_search")
    return hits[0]


def _properties_and_pin_count(body: bytes) -> tuple[dict[str, str], int]:
    if len(body) < 24:
        raise dsn.DsnError("truncated library device definition")
    count, variants, first, second = struct.unpack_from("<4H", body, 8)
    geometry_end = struct.unpack_from("<I", body, 4)[0]
    if not (0 < count <= 256 and variants <= 256 and first == second == 1
            and 20 <= geometry_end <= len(body) - 4):
        raise dsn.DsnError("device is multi-unit or uses an unsupported pin layout")
    prop_size = struct.unpack_from("<I", body, geometry_end)[0]
    end = geometry_end + 4 + prop_size
    if end != len(body) or not body.endswith(b"\0"):
        raise dsn.DsnError("invalid device property block")
    try:
        raw = body[geometry_end + 4:-1].decode("latin-1")
    except UnicodeDecodeError as exc:
        raise dsn.DsnError("unsupported library property encoding") from exc
    section, defaults = "", {}
    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("{*") and line.endswith("}"):
            section = line[2:-1]
        elif line.startswith("*PINOUT "):
            section = line
        elif section == "COMPONENT":
            match = re.fullmatch(r"\{([^={}]+)=(.*)\}", line)
            if match:
                defaults[match.group(1)] = match.group(2)
    return defaults, count


def _device_prefix(body: bytes) -> str | None:
    geometry_end = struct.unpack_from("<I", body, 4)[0]
    size = struct.unpack_from("<I", body, geometry_end)[0]
    text = body[geometry_end + 4:geometry_end + 4 + size - 1].decode("latin-1")
    section = ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("{*") and line.endswith("}"):
            section = line[2:-1]
        elif section == "DEVICE":
            match = re.fullmatch(r"\{PREFIX=([^{}]+)\}", line)
            if match and re.fullmatch(r"[A-Za-z]+", match.group(1)):
                return match.group(1)
    return None


def _next_reference(sheet: dsn.Sheet, prefix: str) -> str:
    used = set()
    for component in sheet.components():
        match = re.fullmatch(r"([A-Za-z]+)([0-9]+)(?:[:.].*)?", component["labels"][0]["text"])
        if match and match.group(1).casefold() == prefix.casefold():
            used.add(int(match.group(2)))
    number = 1
    while number in used:
        number += 1
    return f"{prefix}{number}"


def _graphic_references(data: bytes, offset: int = 0, end: int | None = None) -> set[str]:
    end = len(data) if end is None else end
    if not 0 <= offset <= end - 12:
        raise dsn.DsnError("truncated symbol graphic list")
    size, count, reserved = struct.unpack_from("<3I", data, offset)
    limit = offset + size
    if size < 12 or limit > end or count > 65535 or reserved != 1:
        raise dsn.DsnError("invalid symbol graphic list")
    cursor, names = offset + 12, set()
    for _ in range(count):
        if cursor > limit - 12:
            raise dsn.DsnError("truncated symbol graphic record")
        length = struct.unpack_from("<I", data, cursor)[0]
        stop = cursor + length
        if length < 12 or stop > limit:
            raise dsn.DsnError("invalid symbol graphic record")
        if data[cursor + 8:cursor + 10] in (b"\x06\x02", b"\x08\x02"):
            start = cursor + 28
            terminator = data.find(b"\0", start, stop)
            if terminator <= start or terminator - start >= 255:
                raise dsn.DsnError("invalid child symbol reference")
            raw = data[start:terminator]
            if not all(32 <= char < 127 for char in raw):
                raise dsn.DsnError("non-ASCII child symbol reference")
            names.add(raw.decode("ascii"))
        cursor = stop
    if cursor != limit:
        raise dsn.DsnError("symbol record count/length mismatch")
    return names


def _device_graphic_references(body: bytes, device_pins: list[dict]) -> set[str]:
    names = _graphic_references(body, 16)
    names.update(pin["glyph"] for pin in device_pins)
    cursor = 16 + struct.unpack_from("<I", body, 16)[0]
    for _ in device_pins:
        if cursor + 16 > len(body):
            raise dsn.DsnError("truncated device pin record")
        cursor += 16
        for _field in range(3):
            end = body.find(b"\0", cursor)
            if end < cursor:
                raise dsn.DsnError("unterminated device pin string")
            cursor = end + 1
    geometry_end = struct.unpack_from("<I", body, 4)[0]
    variants = struct.unpack_from("<H", body, 10)[0]
    for _ in range(variants):
        terminator = body.find(b"\0", cursor, geometry_end)
        if terminator < cursor:
            raise dsn.DsnError("truncated animation name")
        cursor = terminator + 1
        names.update(_graphic_references(body, cursor, geometry_end))
        cursor += struct.unpack_from("<I", body, cursor)[0]
    if cursor != geometry_end:
        raise dsn.DsnError("unparsed device graphics")
    return names


def _check_graphics(body: bytes, device_pins: list[dict], graphics: dict) -> None:
    pending = list(_device_graphic_references(body, device_pins))
    visited, missing = set(), set()
    while pending:
        name = pending.pop()
        if name in visited:
            continue
        visited.add(name)
        if name not in graphics:
            missing.add(name)
        else:
            pending.extend(_graphic_references(graphics[name]["body"]) - visited)
    if missing:
        raise dsn.DsnError(f"device needs unavailable symbol graphics: {sorted(missing)}")


def _insert_definitions(data: bytes, device_name: str, device: dict, graphics_to_add: dict) -> bytes:
    base = _definition_groups(data)
    graphics = dict(base["graphics"])
    for name, item in graphics_to_add.items():
        graphics.setdefault(name, item)
    devices = dict(base["devices"])
    current = devices.get(device_name)
    if current is not None and current["entry"] != device["entry"]:
        raise dsn.DsnError(f"project already embeds a different definition for {device_name}")
    devices.setdefault(device_name, device)
    payload = (b"\xfe\xff" + b"".join(graphics[key]["entry"] for key in sorted(graphics)) + b"\0"
               + b"\xfe\xff" + b"".join(devices[key]["entry"] for key in sorted(devices)) + b"\0")
    delta = len(payload) - (base["end"] - base["start"])
    out = bytearray(data[:base["start"]] + payload + data[base["end"]:])
    root = out.find(dsn.SIGNATURE)
    default = out.find(dsn.SIGNATURE, root + 1)
    if root < 4 or default < 0:
        raise dsn.DsnError("unsupported 8.6 sheet directory")
    directory = struct.unpack_from("<I", out, root - 4)[0]
    struct.pack_into("<I", out, root - 4, directory + delta)
    pos = directory + delta + 2
    old_sheets = (root - delta, default - delta)
    for old_sheet in old_sheets:
        pos += 4
        if pos >= len(out):
            raise dsn.DsnError("truncated sheet directory")
        name_size = out[pos]
        pos += 1 + name_size
        if out[pos:pos + 2] != b"\0\0":
            raise dsn.DsnError("unsupported sheet directory entry")
        pointer = struct.unpack_from("<I", out, pos + 2)[0]
        if pointer != old_sheet:
            raise dsn.DsnError("sheet directory target mismatch")
        struct.pack_into("<I", out, pos + 2, pointer + delta)
        pos += 6
    return bytes(out)


def _first_component(seed: bytes) -> dict:
    """Read the template record without decoding unrelated objects in the vendor sample."""
    circuit = seed.find(dsn.SIGNATURE)
    start = seed.find(dsn.OBJECTS, circuit) if circuit >= 0 else -1
    if start < 0:
        raise dsn.DsnError("Rescap sample has no root object section")
    reader = dsn.Reader(seed, start + len(dsn.OBJECTS))
    while reader.offset < len(seed) and seed[reader.offset] != 0xff:
        obj = dsn.read_object(seed, reader)
        if obj["type"] == "component":
            return obj
    raise dsn.DsnError("Rescap sample contains no component instance template")


def add_library_device(project: str | Path, device_name: str, ref: str, x_grid: float, y_grid: float,
                       value: str | None = None, properties: dict[str, str] | None = None,
                       library_name: str | None = None, rotation: int = 0) -> dict:
    """Import a single-unit library device and place it using only 8.6 project-file operations.

    Uses the target project's own instance record as a neutral serialization template; if the sheet is empty,
    uses the installed Rescap sample. The instance is unconnected and has no ROOT.CDB row, matching how 8.6
    re-annotates newly added parts. Proteus's own netlist compiler must validate the result before simulation.
    """
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*[0-9]+", ref):
        raise dsn.DsnError("ref must be a conventional component reference such as LCD1 or D1")
    if rotation not in (0, 90, 180, 270):
        raise dsn.DsnError("rotation must be 0, 90, 180 or 270")
    if value is not None and (len(value) > 255 or any(ch in value for ch in "\r\n")):
        raise dsn.DsnError("value must be one line of at most 255 characters")
    properties = properties or {}
    for key, item in properties.items():
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) or any(ch in str(item) for ch in "{}\r\n"):
            raise dsn.DsnError(f"invalid component property {key!r}")
        try:
            str(item).encode("latin-1")
        except UnicodeEncodeError as exc:
            raise dsn.DsnError(f"property {key} is not representable in Proteus 8.6") from exc

    project = Path(project).resolve()
    sheet = schematic.load(project)
    if any(c["labels"][0]["text"].casefold() == ref.casefold() for c in sheet.components()):
        raise dsn.DsnError(f"reference {ref} is already used")
    groups = _definition_groups(sheet.data)
    if device_name in groups["devices"]:
        definition = groups["devices"][device_name]
        defaults, count = _properties_and_pin_count(definition["body"])
        prefix = _device_prefix(definition["body"])
        pins_in_body = pin_table(sheet, device_name, count)
        candidate_graphics = {}
    else:
        entry, body = _lib_definition(device_name, library_name)
        defaults, count = _properties_and_pin_count(body)
        prefix = _device_prefix(body)
        device_entry = (bytes([len(device_name)]) + device_name.encode("ascii")
                        + struct.pack("<I", entry["timestamp"]) + body)
        definition = {"entry": device_entry, "body": body}
        # Rescap contains Proteus's common pin glyphs and schematic markers. Keep project-local copies where
        # names coincide; only add definitions the target does not already have.
        sample = paths.PROTEUS_DIR / "SAMPLES" / "Graph Based Simulation" / "Rescap.pdsprj"
        if not sample.is_file():
            raise dsn.DsnError(f"Proteus symbol seed project not found: {sample}")
        try:
            seed = pdsprj.entries(sample)["ROOT.DSN"]
        except (OSError, KeyError, zipfile.BadZipFile) as exc:
            raise dsn.DsnError("cannot read the installed Rescap symbol seed") from exc
        candidate_graphics = _definition_groups(seed)["graphics"]
        # Read the device's exact pin order from its library body by embedding the definitions in-memory first.
        temp = dsn.parse(_insert_definitions(sheet.data, device_name, definition, candidate_graphics))
        pins_in_body = pin_table(temp, device_name, count)
        _check_graphics(body, pins_in_body, {**groups["graphics"], **candidate_graphics})
        sheet = temp

    if prefix:
        expected = _next_reference(sheet, prefix)
        if ref.casefold() != expected.casefold():
            raise dsn.DsnError(f"this file-level path relies on Proteus's native annotation; use {expected} for "
                               f"this device (it may rename a requested {ref})")
    if len({p["name"] for p in pins_in_body}) != len(pins_in_body):
        raise dsn.DsnError("multi-element or duplicate-name pin layouts are not supported by this importer")
    defaults.update({key: str(item) for key, item in properties.items()})
    if value is not None and "VALUE" in defaults:
        defaults["VALUE"] = value
    raw_props = "".join(f"{{{key}={item}}}\n" for key, item in defaults.items()).encode("latin-1")

    if sheet.components():
        template = sheet.components()[0]
    else:
        sample = paths.PROTEUS_DIR / "SAMPLES" / "Graph Based Simulation" / "Rescap.pdsprj"
        template = _first_component(pdsprj.entries(sample)["ROOT.DSN"])
    part = copy.deepcopy(template)
    animation_variants = struct.unpack_from("<H", definition["body"], 10)[0]
    part["kind"] = 8 if animation_variants else 0
    part["device"] = device_name
    part["identity"] = schematic._next_identity(sheet)
    half_grid = dsn.GRID // 2
    part["origin"] = [round(x_grid * dsn.GRID / half_grid) * half_grid,
                      round(y_grid * dsn.GRID / half_grid) * half_grid]
    part["transform"] = struct.pack("<hH", {0: 0, 90: 900, 180: 1800, 270: 2700}[rotation], 0)
    part["pointers"] = [0] * count
    part["pin_header"] = bytes(9)
    part["start"] = None
    part["labels"][0]["text"] = ref
    part["labels"][1]["text"] = value or device_name
    part["labels"][2]["text"] = ""
    part["labels"][3]["text"] = ""
    part["props"], part["props_n"], part["props_inline"] = raw_props, len(raw_props), False
    schematic._relabel(sheet, part)
    schematic._placement_check(sheet, part)
    sheet.objects.append(part)
    sheet.reschedule()
    schematic.save(project, sheet)
    return {"ref": ref, "device": device_name, "value": value or device_name,
            "grid": [part["origin"][0] / dsn.GRID, part["origin"][1] / dsn.GRID],
            "pins": [{"name": p["name"], "number": p["number"]} for p in pins_in_body],
            "properties": defaults, "validation": "8.6 DSN round-trip; compile with Proteus netlist before simulation"}
