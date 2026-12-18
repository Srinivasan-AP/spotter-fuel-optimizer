import io
import json
import zipfile

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from optimizer.importers import read_gazetteer_text
from optimizer.models import Place, Station
from tests.test_text_and_importers import CSV, GAZ


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    call_command(*args, stdout=out, stderr=err)
    return out.getvalue(), err.getvalue()


def test_read_gazetteer_text_from_txt_and_zip(tmp_path):
    txt = tmp_path / "g.txt"
    txt.write_text(GAZ)
    z = tmp_path / "g.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("2024_Gaz_place_national.txt", GAZ)
    assert read_gazetteer_text(str(txt)) == read_gazetteer_text(str(z)) == GAZ


@pytest.mark.django_db
def test_commands_end_to_end_with_files(tmp_path):
    g, c = tmp_path / "g.txt", tmp_path / "f.csv"
    g.write_text(GAZ)
    c.write_text(CSV)
    out, _ = run("import_gazetteer", "--file", str(g))
    assert json.loads(out)["places_loaded"] == 7
    out, err = run("import_fuel_prices", "--csv", str(c))
    stats = json.loads(out)
    assert stats["located_city_centroid"] == 4 and err == ""
    assert Place.objects.count() == 7 and Station.objects.filter(status="ok").count() == 4


@pytest.mark.django_db
def test_fuel_import_warns_when_gazetteer_missing(tmp_path):
    c = tmp_path / "f.csv"
    c.write_text(CSV)
    _, err = run("import_fuel_prices", "--csv", str(c))
    assert "gazetteer not loaded" in err


@pytest.mark.django_db
def test_command_errors():
    with pytest.raises(CommandError):
        call_command("import_gazetteer")
    with pytest.raises(CommandError):
        call_command("import_fuel_prices", "--csv", "/nonexistent.csv")


@pytest.mark.django_db
def test_download_failure_gives_actionable_error(tmp_path, monkeypatch):
    import urllib.request

    def fail(*a, **k):
        raise OSError("network blocked")

    monkeypatch.setattr(urllib.request, "urlretrieve", fail)
    with pytest.raises(CommandError, match="Download the file manually"):
        call_command("import_gazetteer", "--download", "--dest", str(tmp_path / "x.zip"))
