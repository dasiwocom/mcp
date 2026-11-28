"""Read and atomically replace the ZIP container used by Proteus projects."""
from pathlib import Path
from shutil import copyfile
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile


def entries(path: str | Path) -> dict[str, bytes]:
    contents = {}
    with ZipFile(path, mode="r") as archive:
        for record in archive.infolist():
            if record.is_dir():
                continue
            contents[record.filename] = archive.read(record)
    return contents


def write(path: str | Path, files: dict[str, bytes]) -> None:
    path = Path(path)
    with NamedTemporaryFile(prefix=path.name + "-", suffix=".tmp", dir=path.parent, delete=False) as temporary:
        candidate = Path(temporary.name)
    try:
        with ZipFile(candidate, mode="w", compression=ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        candidate.replace(path)
    finally:
        candidate.unlink(missing_ok=True)


def replace(path: str | Path, changes: dict[str, bytes | None]) -> None:
    contents = entries(path)
    for name, payload in changes.items():
        if payload is None:
            contents.pop(name, None)
        else:
            contents[name] = payload
    write(path, contents)


def copy(src: str | Path, dst: str | Path) -> Path:
    target = Path(dst)
    target.parent.mkdir(parents=True, exist_ok=True)
    copyfile(src, target)
    return target
