import pytest

from proteus_mcp import doctor, dsn, pdsprj, schematic, server


def test_project_open_and_export_preserve_relative_firmware(monkeypatch, tmp_path):
    local = tmp_path / "original"
    local.mkdir()
    nested = local / "Keil" / "Objects"
    nested.mkdir(parents=True)
    (nested / "firmware.hex").write_bytes(b"firmware")
    (local / "firmware.hex").write_bytes(b"unused root duplicate")
    (local / "00.bin").write_bytes(b"legacy")
    (tmp_path / "outside.bin").write_bytes(b"outside")
    original = local / "test.pdsprj"
    pdsprj.write(original, {"ROOT.DSN": b'{PROGRAM="Keil\\Objects\\firmware.hex"}{FILE=../outside.bin}',
                            "ROOT.CDB": b"\x0000.BIN\x00"})
    original_content = original.read_bytes()
    monkeypatch.setattr(server, "PROJECTS", tmp_path / "work")
    opened = server.project_open(str(original), name="copy")
    dependencies = {"00.bin", "Keil/Objects/firmware.hex"}
    assert set(opened["files_copied"]) == dependencies

    out = tmp_path / "export" / "output.pdsprj"
    result = server.project_export("copy", str(out))
    assert set(result["files_copied"]) == dependencies
    assert (out.parent / "Keil" / "Objects" / "firmware.hex").read_bytes() == b"firmware"
    assert not (out.parent / "firmware.hex").exists()
    assert not (out.parent / "outside.bin").exists()
    assert original.read_bytes() == original_content
    assert out.read_bytes() == original_content
    with pytest.raises(server.ToolError, match="remove the source project"):
        server.project_open(opened["path"], name="copy", overwrite=True)
    assert server._project("copy").read_bytes() == original_content


def test_hex_load_is_distinct_from_the_legacy_8086_result():
    log = [
        {"message": "Program Loaded: 24 bytes", "source": "U2"},
        {"message": "Loading HEX file 'unconfirmed.hex'.", "source": "U3"},
        {"message": "Read total of 2440 bytes from file 'Keil\\Objects\\GasGuard.hex'.",
         "source": "U1_CM3CORE"},
    ]
    result = server._firmware_check(log, 24)
    assert result == {
        "program_loaded_bytes": 24, "expected_bytes": 24, "matches_project_exe": True,
        "hex_loads": [{"file": "Keil\\Objects\\GasGuard.hex", "bytes": 2440, "source": "U1_CM3CORE"}],
    }
    assert server._firmware_check(log[1:2], None) == {"program_loaded_bytes": None}


def test_doctor_checks_8086_tools_only_when_requested(monkeypatch):
    searches = []

    def report(search_masm):
        searches.append(search_masm)
        return {"schematic_ready": True, "assembler_8086_ready": False}

    monkeypatch.setattr(doctor, "report", report)
    assert doctor.main([]) == 0
    assert doctor.main(["--with-8086"]) == 1
    assert searches == [False, True]


def test_schematic_loader_rejects_a_known_unsupported_file_version(tmp_path):
    project = tmp_path / "newer.pdsprj"
    pdsprj.write(project, {"PROJECT.XML": b'<PROJECT><TIMESTAMP FILEVER="907"/></PROJECT>',
                           "ROOT.DSN": b"not the expected layout"})
    with pytest.raises(dsn.DsnError, match="FILEVER 907"):
        schematic.load(project)
