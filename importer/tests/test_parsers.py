import pytest
from importer import parsers


def test_norm():
    assert parsers.norm("  Pszenica   OZIMA ") == "pszenica ozima"


def test_pre_harvest_days():
    assert parsers.pre_harvest_days("z zachowaniem okresu karencji 21 dni.") == 21
    assert parsers.pre_harvest_days("Środek stosować w fazie BBCH 30-39.") is None


def test_unknown_substance_is_error():
    pattern = parsers.composition_pattern(["azoksystrobina"])
    with pytest.raises(ValueError): 
        parsers.parse_composition(pattern, "azoksystrobina - 200 g, nieznana - 5 g")