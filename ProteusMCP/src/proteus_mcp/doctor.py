"""Environment check."""
from __future__ import annotations

import argparse
import sys

from . import paths


def report(search_masm: bool = False) -> dict:
    masm, how = paths.find_masm(search=search_masm)
    proteus_ready = paths.PDS_EXE.is_file() and paths.QUIRKS_MD.is_file()
    dosbox_found = paths.DOSBOX_EXE.is_file()
    return {
        "python": sys.version.split()[0],
        "proteus_dir": str(paths.PROTEUS_DIR),
        "pds_exe": str(paths.PDS_EXE),
        "pds_exe_found": paths.PDS_EXE.is_file(),
        "pds_version": paths.file_version(paths.PDS_EXE),
        "dosbox_exe": str(paths.DOSBOX_EXE),
        "dosbox_found": dosbox_found,
        "masm_dir": str(masm) if masm else None,
        "masm_found": masm is not None,
        "masm_how": how,
        "work_dir": str(paths.WORK_DIR),
        "labs_dir": str(paths.LABS_DIR),
        "labs_found": paths.LABS_DIR.is_dir(),
        "quirks_found": paths.QUIRKS_MD.is_file(),
        "proteus_running_pids": running_proteus(),
        "schematic_ready": proteus_ready,
        "assembler_8086_ready": dosbox_found and masm is not None,
    }


def running_proteus() -> list[int]:
    try:
        import win32com.client
        wmi = win32com.client.GetObject("winmgmts:")
        return [p.ProcessId for p in wmi.InstancesOf("Win32_Process") if p.Name.upper() == "PDS.EXE"]
    except Exception:
        return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="proteus-mcp doctor")
    parser.add_argument("--with-8086", action="store_true", help="Also require DOSBox and MASM 5.10")
    options = parser.parse_args(argv)
    r = report(search_masm=options.with_8086)
    width = max(map(len, r))
    for k, v in r.items():
        print(f"{k:<{width}}  {v}")
    ok = r["schematic_ready"] and (not options.with_8086 or r["assembler_8086_ready"])
    return 0 if ok else 1
