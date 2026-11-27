"""The .pdsprj container: a ZIP with ROOT.DSN, ROOT.CDB, firmware sources and the built EXE."""
from __future__ import annotations

import re
import struct
import shutil
import zipfile
from pathlib import Path, PureWindowsPath


def entries(path: str | Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as z:
        return {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}


def write(path: str | Path, files: dict[str, bytes]) -> None:
    """Write a project ZIP atomically (deflate, entry order kept)."""
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    tmp.replace(path)


def replace(path: str | Path, changes: dict[str, bytes | None]) -> None:
    """Replace, add (bytes) or delete (None) entries in place."""
    files = entries(path)
    for name, data in changes.items():
        if data is None:
            files.pop(name, None)
        else:
            files[name] = data
    write(path, files)


def _cct_model_table(root_dsn: bytes) -> tuple[int, int, list[str]]:
    """Return (dependency count offset, settings offset, existing MDF names)."""
    tag = b"CCT000"
    start = root_dsn.find(tag)
    if start < 0 or root_dsn.find(tag, start + len(tag)) >= 0:
        raise ValueError("unsupported ROOT.DSN: expected one CCT000 simulation configuration")
    pos = start + len(tag)
    if root_dsn[pos:pos + 2] != b"\0\0":
        raise ValueError("unsupported CCT000 header")
    pos += 2 + 4                         # per-sheet offset / opaque 8.6 header
    if struct.unpack_from("<I", root_dsn, pos)[0] != 2:
        raise ValueError("unsupported CCT000 version")
    pos += 4
    default_len = root_dsn[pos]
    pos += 1
    if root_dsn[pos:pos + default_len] != b"__DEFAULT__":
        raise ValueError("unsupported CCT000 configuration name")
    pos += default_len
    if root_dsn[pos:pos + 2] != b"\0\0" or pos + 6 > len(root_dsn):
        raise ValueError("unsupported CCT000 model table header")
    pos += 6                              # opaque per-project 8.6 flags (observed: nd / FY)
    count_at = pos
    count = struct.unpack_from("<I", root_dsn, pos)[0]
    pos += 4
    existing: list[str] = []
    for _ in range(count):
        if pos + 4 > len(root_dsn):
            raise ValueError("truncated CCT000 model table")
        size = struct.unpack_from("<I", root_dsn, pos)[0]
        pos += 4
        raw = root_dsn[pos:pos + size]
        if size < 3 or len(raw) != size or not raw.endswith(b"\0\0"):
            raise ValueError("invalid CCT000 model dependency entry")
        try:
            name = raw[:-2].decode("ascii")
        except UnicodeDecodeError as exc:
            raise ValueError("non-ASCII CCT000 model dependency") from exc
        if not name or "\0" in name:
            raise ValueError("invalid CCT000 model dependency name")
        existing.append(name)
        pos += size
    if root_dsn[pos:pos + 4] != struct.pack("<I", 20):
        raise ValueError("CCT000 model table is not followed by the expected 8.6 settings record")
    return count_at, pos, existing


def cct_model_files(root_dsn: bytes) -> list[str]:
    """List the external MDF names registered in the Proteus 8.6 CCT000 table."""
    return _cct_model_table(root_dsn)[2]


def ensure_model_dependencies(root_dsn: bytes, model_files: list[str]) -> bytes:
    """Add component MODFILEs to the Proteus 8.6 CCT000 model dependency table.

    Proteus stores this table after the schematic object data in ROOT.DSN.  A design can
    contain correct MODFILE properties and still fail to link when a file-level edit adds
    devices without updating this separate table. Keep existing entries and only add
    missing MDF names; fail closed if the known 8.6 record shape is not present.
    """
    wanted: list[str] = []
    seen: set[str] = set()
    for value in model_files:
        name = str(value).strip()
        if not name:
            continue
        if "." not in Path(name).name:
            name += ".MDF"
        if not name.upper().endswith(".MDF") or "/" in name or "\\" in name or "\0" in name:
            raise ValueError(f"unsupported simulator model file name: {name!r}")
        try:
            name.encode("ascii")
        except UnicodeEncodeError as exc:
            raise ValueError(f"simulator model file name is not ASCII: {name!r}") from exc
        key = name.casefold()
        if key not in seen:
            seen.add(key)
            wanted.append(name)

    count_at, pos, existing = _cct_model_table(root_dsn)
    count = len(existing)

    current = {name.casefold() for name in existing}
    additions = [name for name in wanted if name.casefold() not in current]
    if not additions:
        return root_dsn
    encoded = b"".join(struct.pack("<I", len(name.encode("ascii")) + 2)
                       + name.encode("ascii") + b"\0\0" for name in additions)
    return (root_dsn[:count_at] + struct.pack("<I", count + len(additions))
            + root_dsn[count_at + 4:pos] + encoded + root_dsn[pos:])


def copy(src: str | Path, dst: str | Path) -> Path:
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    return dst


def firmware_name(files: dict[str, bytes]) -> str | None:
    """Name of the firmware project (FIRMWARE/<name>.XML), e.g. '8086' or '8086_'."""
    xml = files.get("FIRMWARE.XML", b"").decode("utf-8", "replace")
    m = re.search(r"<STRING>([^<]+)</STRING>", xml)
    if m:
        return m.group(1)
    for n in files:
        m = re.fullmatch(r"FIRMWARE/([^/]+)/main\.asm", n)
        if m:
            return m.group(1)
    return None


def firmware_paths(files: dict[str, bytes]) -> tuple[str, str] | None:
    name = firmware_name(files)
    if not name:
        return None
    return f"FIRMWARE/{name}/main.asm", f"FIRMWARE/{name}/Debug/Debug.exe"


def register_firmware(files: dict[str, bytes]) -> dict[str, bytes]:
    """Changes that list main.asm and Debug.exe in the firmware project's XML when it lists no files (the 2024
    lab 5 template ships `<FILES ATTACH="1"/>`, so Proteus ignores a stored Debug.exe and falls back to the
    8086's stale PROGRAM path).  Written the way Proteus writes it in the labs' solutions; {} if not needed."""
    name = firmware_name(files)
    key = f"FIRMWARE/{name}.XML" if name else None
    if not key or key not in files:
        return {}
    xml = files[key].decode("utf-8")
    if not re.search(r"<FILES ATTACH=\"1\"\s*/>", xml):
        return {}
    nl = "\r\n" if "\r\n" in xml else "\n"
    asm, exe, obj = f"{name}/main.asm", f"{name}/Debug/Debug.exe", f"{name}/Debug/main.obj"
    file_list = nl.join([' <FILES ATTACH="1">',
                         f'  <FILE ATTACH="1" GROUP="Source Files" NAME="{asm}"/>',
                         f'  <FILE ATTACH="1" GROUP="Firmware Files" NAME="{exe}" FIRMWARE="1"/>',
                         ' </FILES>'])
    xml = re.sub(r" <FILES ATTACH=\"1\"\s*/>", lambda m: file_list, xml, count=1)

    def tree(target: str) -> str:
        if target == "Debug":
            lines = [f'  <FILE TOOL="LD" NAME="{exe}">', f'   <FILE TOOL="ASM" NAME="{obj}">']
        else:
            lines = ['  <FILE TOOL="LD">', '   <FILE TOOL="ASM">']
        return nl.join(lines + [f'    <FILE NAME="{asm}"/>', "   </FILE>", "  </FILE>"]) + nl

    def add_tree(m: re.Match) -> str:
        return m.group(0) + tree(m.group("target"))
    xml = re.sub(r"<CONFIGURATION [^>]*TARGET=\"(?P<target>\w+)\"[^>]*>\s*<CONTROLLER [^>]*/>" + re.escape(nl),
                 add_tree, xml)
    return {key: xml.encode("utf-8")}


def referenced_files(project: str | Path) -> list[Path]:
    """Find files referenced inside the project directory, including firmware in subdirectories."""
    project = Path(project)
    root = project.parent.resolve()
    blobs = [v for k, v in entries(project).items() if k.upper().endswith((".DSN", ".CDB"))]
    excluded = {".pdsprj", ".pdf", ".workspace", ".sdf", ".source"}
    found = set()

    def add(candidate: Path) -> None:
        if (candidate.suffix.lower() not in excluded and candidate.is_file()
                and candidate.resolve().is_relative_to(root)):
            found.add(candidate)

    for blob in blobs:
        for value in re.findall(rb"\{(?:PROGRAM|FILE)=([^}\r\n\x00]+)\}", blob, re.I):
            try:
                name = value.decode("utf-8")
            except UnicodeDecodeError:
                name = value.decode("latin-1")
            relative = PureWindowsPath(name.strip().strip('"'))
            if relative.parts and not relative.anchor and ".." not in relative.parts:
                add(project.parent.joinpath(*relative.parts))

    # Older CDB records can contain a bare filename without a textual property wrapper.
    for candidate in project.parent.iterdir():
        if candidate.suffix.lower() in excluded or not candidate.is_file():
            continue
        basename = re.escape(candidate.name.encode("utf-8"))
        pattern = rb"(?<![\w./\\-])" + basename + rb"(?![\w./\\-])"
        if any(re.search(pattern, blob, re.I) for blob in blobs):
            add(candidate)
    return sorted(found)


def copy_referenced_files(project: Path, destination: Path) -> list[str]:
    """Copy each dependency without changing the path stored in the schematic."""
    copied = []
    for source in referenced_files(project):
        relative = source.relative_to(project.parent)
        target = destination / relative
        if source.resolve() != target.resolve():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        copied.append(relative.as_posix())
    return copied
