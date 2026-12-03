"""Testy scenariuszowe backendu na działającym API z zaimportowanymi danymi.

Numeracja TC-API-0N odpowiada "Scenariuszowi N" w dokumentacji testów
(Scenariusze 1 i 2 dotyczą frontendu).

Wymagają uruchomionego stosu i wczytanych danych rejestru:
    docker compose up -d
    docker compose run --rm importer python -m importer run

Uruchomienie (z katalogu api/):
    pip install -r requirements-dev.txt
    pytest tests/e2e -v                 # wszystkie scenariusze
    pytest tests/e2e -v -k TC04         # jeden scenariusz

Adres API można zmienić zmienną API_BASE_URL (domyślnie http://localhost:8000).
Gdy API nie odpowiada, wszystkie testy są pomijane (skip), a nie oblewane.
"""
import os
from datetime import date

import pytest
import requests

BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000")
TIMEOUT = 10
CROP, PEST = "ziemniak", "stonka ziemniaczana"


def get(path, **params):
    return requests.get(f"{BASE_URL}{path}", params=params, timeout=TIMEOUT)


@pytest.fixture(scope="module", autouse=True)
def api_is_up():
    try:
        ok = get("/health").status_code == 200
    except requests.RequestException:
        ok = False
    if not ok:
        pytest.skip(f"API nie odpowiada pod {BASE_URL} (uruchom: docker compose up -d)")


@pytest.fixture(scope="module")
def amistar():
    """Pierwszy wynik wyszukiwania 'Amistar' (kryteria akceptacji WF-02 i WF-10)."""
    data = get("/search", q="Amistar").json()
    assert data["total"] > 0, "Brak środka Amistar - czy dane zostały zaimportowane?"
    return data["results"][0]


def names(response_json):
    return [r["name"] for r in response_json["results"]]


# --------------------------------------------------------------------------- #
# TC-API-03 (Scenariusz 3)  Literówki i brak wyników (WF-01, WF-02)
# --------------------------------------------------------------------------- #
class TestTC03TyposAndNoResults:
    def test_exact_name_is_not_fuzzy(self):
        data = get("/search", q="Amistar").json()
        assert data["total"] > 0 and data["fuzzy"] is False

    def test_case_does_not_matter(self):
        a = names(get("/search", q="AMISTAR").json())
        b = names(get("/search", q="amistar").json())
        c = names(get("/search", q="Amistar").json())
        assert a == b == c

    @pytest.mark.parametrize("query", ["Amistr", "Amitsar", "Amistarr"])
    def test_typo_finds_amistar_in_top_5(self, query):
        data = get("/search", q=query).json()
        assert any("Amistar" in n for n in names(data)[:5]), names(data)[:5]

    def test_typo_switches_to_fuzzy(self):
        assert get("/search", q="Amitsar").json()["fuzzy"] is True

    def test_diacritics_do_not_matter_for_crops(self):
        labels = [s["label"] for s in get("/suggest/crops", q="pszenzyto").json()]
        assert "pszenżyto" in labels

    def test_no_match_gives_empty_list(self):
        r = get("/search", q="xyzxyz")
        assert r.status_code == 200
        assert r.json()["total"] == 0 and r.json()["results"] == []

    def test_filters_too_strict_is_not_a_typo(self):
        # Nieistniejąca uprawa: pewne 0 wyników niezależnie od aktualnych danych rejestru.
        data = get("/search", q="Amistar", crops="qwerty").json()
        assert data["total"] == 0
        assert data["fuzzy"] is False, "Filtry za ostre nie mogą być traktowane jak literówka"

    def test_unknown_crop_has_no_suggestions(self):
        assert get("/suggest/crops", q="qwerty").json() == []


# --------------------------------------------------------------------------- #
# TC-API-04 (Scenariusz 4)  Filtrowanie krzyżowe, rola, paginacja (WF-04, WF-05)
# --------------------------------------------------------------------------- #
class TestTC04CrossFilter:
    def test_suggest_crop_with_typo(self):
        labels = [s["label"] for s in get("/suggest/crops", q="zienmiak").json()]
        assert CROP in labels

    def test_suggest_pest_partial_name(self):
        labels = [s["label"] for s in get("/suggest/pests", q="stonka zie").json()]
        assert PEST in labels

    def test_results_are_unique(self):
        data = get("/search", crops=CROP, pests=PEST, page_size=100).json()
        ids = [r["id_sor"] for r in data["results"]]
        assert data["total"] > 0
        assert len(ids) == len(set(ids)), "Środek występuje na liście więcej niż raz"

    def test_crop_and_pest_belong_to_the_same_usage(self):
        """WF-04: uprawa i agrofag muszą należeć do TEGO SAMEGO zastosowania."""
        data = get("/search", crops=CROP, pests=PEST, page_size=10).json()
        for product in data["results"]:
            card = get(f"/sor/{product['id_sor']}").json()
            assert any(
                CROP in (u["crops"] or []) and PEST in (u["pests"] or [])
                for u in card["usages"]
            ), f"{product['name']}: brak zastosowania ziemniak + stonka"

    def test_product_type_filter_narrows_results(self):
        base = get("/search", crops=CROP, pests=PEST, page_size=100).json()
        typed = get("/search", crops=CROP, pests=PEST, productTypes="Insektycyd",
                    page_size=100).json()
        assert 0 < typed["total"] <= base["total"]
        for product in typed["results"][:10]:
            types = get(f"/sor/{product['id_sor']}").json()["product_types"]
            assert any("insektycyd" in t.lower() for t in types), (product["name"], types)

    def test_amateur_role_narrows_results(self):
        pro = get("/search", crops=CROP, pests=PEST).json()
        amateur = get("/search", crops=CROP, pests=PEST, role="amateur",
                      page_size=100).json()
        assert 0 < amateur["total"] < pro["total"]
        assert all(r["for_amateurs"] for r in amateur["results"])

    def test_pages_do_not_overlap(self):
        p1 = get("/search", crops=CROP, page=1, page_size=10).json()
        p2 = get("/search", crops=CROP, page=2, page_size=10).json()
        ids1 = {r["id_sor"] for r in p1["results"]}
        ids2 = {r["id_sor"] for r in p2["results"]}
        assert ids1 and ids2 and not (ids1 & ids2)
        assert p1["total"] == p2["total"]

    def test_total_pages_matches_total(self):
        d = get("/search", crops=CROP, page_size=10).json()
        assert d["total_pages"] == -(-d["total"] // 10)

    def test_page_beyond_the_end_is_empty_not_error(self):
        r = get("/search", crops=CROP, page=99999)
        assert r.status_code == 200 and r.json()["results"] == []

    def test_page_count_alias_works(self):
        """Frontend wysyła pageCount zamiast page_size."""
        assert get("/search", pageCount=5).json()["page_size"] == 5


# --------------------------------------------------------------------------- #
# TC-API-05 (Scenariusz 5)  Karta środka, zamienniki, data danych
#                           (WF-06, WF-07, WF-10, WF-14)
# --------------------------------------------------------------------------- #
class TestTC05CardAndAlternatives:
    def test_data_version_is_available(self):
        assert get("/data-version").json()["publishedAt"] is not None

    def test_product_card_has_required_fields(self, amistar):
        card = get(f"/sor/{amistar['id_sor']}").json()
        for field in ("name", "producer", "permit_number", "permit_valid_until",
                      "sale_allowed_until", "use_allowed_until"):
            assert card["product"][field], f"Brak pola {field} na karcie"
        assert card["active_substances"], "Brak substancji czynnych"
        assert card["product_types"], "Brak rodzaju środka"
        assert card["usages"], "Brak zastosowań"

    def test_usages_have_pre_harvest_field(self, amistar):
        """WF-07: okres karencji (liczba) albo null -> frontend odsyła do etykiety."""
        for usage in get(f"/sor/{amistar['id_sor']}").json()["usages"]:
            assert "pre_harvest_days" in usage
            assert usage["pre_harvest_days"] is None or usage["pre_harvest_days"] >= 0

    def test_product_is_not_its_own_alternative(self, amistar):
        alts = get(f"/sor/{amistar['id_sor']}/alternatives").json()["alternatives"]
        assert amistar["id_sor"] not in [a["id_sor"] for a in alts]

    def test_same_content_comes_first(self, amistar):
        alts = get(f"/sor/{amistar['id_sor']}/alternatives").json()["alternatives"]
        flags = [a["same_content"] for a in alts]
        assert flags == sorted(flags, reverse=True)

    def test_expired_products_are_not_proposed(self, amistar):
        alts = get(f"/sor/{amistar['id_sor']}/alternatives").json()["alternatives"]
        today = date.today().isoformat()  # daty w JSON mają format RRRR-MM-DD
        assert all(a["use_allowed_until"] >= today for a in alts)

    def test_alternatives_have_required_fields(self, amistar):
        alts = get(f"/sor/{amistar['id_sor']}/alternatives").json()["alternatives"]
        for a in alts:
            assert {"name", "packaging", "for_amateurs", "content"} <= set(a)

    def test_amateur_role_only_amateur_products(self, amistar):
        alts = get(f"/sor/{amistar['id_sor']}/alternatives", role="amateur").json()["alternatives"]
        assert all(a["for_amateurs"] for a in alts)

    def test_crop_filter_keeps_only_products_registered_for_crop(self, amistar):
        card = get(f"/sor/{amistar['id_sor']}").json()
        crop = next((c for u in card["usages"] for c in (u["crops"] or [])), None)
        if crop is None:
            pytest.skip("Amistar nie ma przypisanej uprawy")
        alts = get(f"/sor/{amistar['id_sor']}/alternatives", crop=crop).json()["alternatives"]
        for alt in alts[:5]:
            usages = get(f"/sor/{alt['id_sor']}").json()["usages"]
            crops = {c.lower() for u in usages for c in (u["crops"] or [])}
            assert crop.lower() in crops, (alt["name"], crop)

    def test_unknown_product_gives_404(self):
        assert get("/sor/nie-ma-takiego-id").status_code == 404
        assert get("/sor/nie-ma-takiego-id/alternatives").status_code == 404


# --------------------------------------------------------------------------- #
# TC-API-06 (Scenariusz 6)  Dane niepoprawne i nietypowe: brak błędu 500
# --------------------------------------------------------------------------- #
class TestTC06InvalidInput:
    @pytest.mark.parametrize("params", [
        {"page": 0},
        {"page": -1},
        {"page": "abc"},
        {"page": 10**20},          # OFFSET poza zakresem bigint
        {"page_size": 0},
        {"page_size": 101},
        {"role": "admin"},
    ])
    def test_invalid_search_params_give_422(self, params):
        assert get("/search", **params).status_code == 422

    @pytest.mark.parametrize("path", [
        "/suggest/crops", "/suggest/pests", "/suggest/names",
    ])
    def test_suggest_too_short_gives_422(self, path):
        assert get(path, q="a").status_code == 422

    def test_suggest_without_q_gives_422(self):
        assert get("/suggest/crops").status_code == 422

    def test_empty_filter_equals_no_filter(self):
        """?crops=&pests= (puste pola formularza) nie może zerować wyników."""
        r = requests.get(f"{BASE_URL}/search?crops=&pests=&productTypes=", timeout=TIMEOUT)
        assert r.status_code == 200
        assert r.json()["total"] == get("/search").json()["total"]

    @pytest.mark.parametrize("q", [
        "%00", "ami%00star",           # znak NUL
        "%25", "50%25", "_",           # znaki specjalne LIKE
        "'; DROP TABLE product; --",   # próba SQL injection
        "<script>alert(1)</script>",
        "   ",                          # same spacje
        "ą" * 500,                      # bardzo długie zapytanie
        "🌱🌱🌱",
    ])
    def test_weird_query_never_gives_500(self, q):
        r = requests.get(f"{BASE_URL}/search?q={q}", timeout=TIMEOUT)
        assert r.status_code == 200, f"q={q!r} -> {r.status_code}"

    def test_database_still_works_after_injection_attempt(self):
        get("/search", q="'; DROP TABLE product; --")
        assert get("/search", q="Amistar").json()["total"] > 0

    def test_unknown_endpoint_gives_404(self):
        assert get("/nie-ma-takiego").status_code == 404


# --------------------------------------------------------------------------- #
# TC-API-07 (Scenariusz 7)  Czas odpowiedzi i dostępność (WNF-01)
#   Krok z wyłączeniem bazy (docker compose stop db) jest ręczny.
# --------------------------------------------------------------------------- #
class TestTC07ResponseTime:
    MAX_SECONDS = 2.0

    @pytest.mark.parametrize("path, params", [
        ("/search", {"q": "Amistar"}),
        ("/search", {"q": "Amitsar"}),                              # tryb z literówkami
        ("/search", {"crops": CROP, "pests": PEST, "role": "amateur"}),
        ("/suggest/names", {"q": "amistar"}),
        ("/suggest/crops", {"q": "zienmiak"}),
    ])
    def test_response_under_2_seconds(self, path, params):
        get(path, **params)  # rozgrzewka (pierwsze zapytanie po starcie bywa wolniejsze)
        slowest = max(get(path, **params).elapsed.total_seconds() for _ in range(3))
        assert slowest < self.MAX_SECONDS, f"{path} {params}: {slowest:.2f} s"

    def test_alternatives_under_2_seconds(self, amistar):
        r = get(f"/sor/{amistar['id_sor']}/alternatives")
        assert r.elapsed.total_seconds() < self.MAX_SECONDS

    def test_health_reports_database(self):
        r = get("/health")
        assert r.status_code == 200 and r.json() == {"status": "ok", "db": True}