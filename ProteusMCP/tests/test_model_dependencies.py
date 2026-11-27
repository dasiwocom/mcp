import struct

from proteus_mcp import pdsprj


def _cct(models: list[str]) -> bytes:
    header = (b"CCT000\0\0" + struct.pack("<I", 0x1234) + struct.pack("<I", 2)
              + b"\x0b__DEFAULT__\0\0nd\x01\0")
    entries = b"".join(struct.pack("<I", len(name) + 2) + name.encode("ascii") + b"\0\0"
                       for name in models)
    return (b"before" + header + struct.pack("<I", len(models)) + entries
            + struct.pack("<I", 20) + bytes(range(20)) + b"after")


def test_cct_model_files_are_added_once_without_changing_other_bytes():
    source = _cct(["ITFMOD.MDF"])

    updated = pdsprj.ensure_model_dependencies(source, ["ITFMOD.MDF", "LEDA.MDF"])
    updated_again = pdsprj.ensure_model_dependencies(updated, ["LEDA.MDF", "leda.mdf"])

    assert updated_again == updated
    assert updated.startswith(b"before") and updated.endswith(b"after")
    assert updated.count(b"ITFMOD.MDF\0\0") == 1
    assert updated.count(b"LEDA.MDF\0\0") == 1
    assert pdsprj.cct_model_files(updated) == ["ITFMOD.MDF", "LEDA.MDF"]


def test_cct_model_table_rejects_unknown_format():
    try:
        pdsprj.ensure_model_dependencies(b"no CCT record", ["LEDA.MDF"])
    except ValueError as exc:
        assert "CCT000" in str(exc)
    else:
        raise AssertionError("expected unsupported DSN to be rejected")
