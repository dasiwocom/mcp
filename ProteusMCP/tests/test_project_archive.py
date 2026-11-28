import pytest

from proteus_mcp import project_archive


def test_failed_archive_write_preserves_original_and_cleans_temp_file(tmp_path):
    project = tmp_path / "sample.pdsprj"
    project_archive.write(project, {"ROOT.DSN": b"dsn", "ROOT.CDB": b"cdb"})
    original = project.read_bytes()
    with pytest.raises(TypeError):
        project_archive.write(project, {"ROOT.DSN": b"new", "ROOT.CDB": 1})
    assert project.read_bytes() == original
    assert list(tmp_path.iterdir()) == [project]


def test_replace_preserves_unmodified_entries_and_order(tmp_path):
    project = tmp_path / "sample.pdsprj"
    project_archive.write(project, {"ROOT.DSN": b"a", "ROOT.CDB": b"b", "PROJECT.XML": b"c"})
    project_archive.replace(project, {"ROOT.DSN": b"new", "ROOT.CDB": None})
    assert list(project_archive.entries(project).items()) == [("ROOT.DSN", b"new"), ("PROJECT.XML", b"c")]
