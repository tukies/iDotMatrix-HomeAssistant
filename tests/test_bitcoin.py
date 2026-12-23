"""Regression coverage for selectable ticker logos."""
import io

import pytest
import homeassistant  # Initialize Home Assistant's validation compatibility layer.
import voluptuous as vol
from PIL import Image

from custom_components.idotmatrix import bitcoin
from custom_components.idotmatrix.service_validation import service_schema


@pytest.mark.parametrize("logo", ["ethereum.png", "bitcoin_logo.png", ""])
def test_bitcoin_service_accepts_logo(logo):
    payload = {"price_entity": "sensor.token_price", "logo": logo}
    assert service_schema("show_bitcoin")(payload) == payload


def test_bitcoin_service_keeps_logo_optional():
    payload = {"price_entity": "sensor.bitcoin_price"}
    assert service_schema("show_bitcoin")(payload) == payload
    with pytest.raises(vol.Invalid):
        service_schema("show_weather")({"logo": "ethereum.png"})


@pytest.mark.parametrize("logo", [None, [], "x" * 129])
def test_bitcoin_service_rejects_invalid_logo(logo):
    with pytest.raises(vol.Invalid):
        service_schema("show_bitcoin")({"logo": logo})


@pytest.fixture
def logo_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(bitcoin, "_IMAGES_DIR", str(tmp_path))
    bitcoin._logo.cache_clear()
    Image.new("RGBA", (20, 20), (0, 255, 0, 255)).save(tmp_path / "ethereum.png")
    Image.new("RGBA", (20, 20), (255, 0, 0, 255)).save(tmp_path / "bitcoin_logo.png")
    yield tmp_path
    bitcoin._logo.cache_clear()


@pytest.mark.parametrize("size", [32, 64])
@pytest.mark.parametrize("filename,expected", [("ethereum.png", (0, 255, 0)), (None, (255, 0, 0)), ("", (255, 0, 0))])
def test_ticker_renders_selected_or_default_logo(logo_directory, size, filename, expected):
    data = bitcoin.TickerData(60000, logo_filename=filename)
    with Image.open(io.BytesIO(bitcoin.render_bitcoin_gif(data, size))) as image:
        assert image.size == (size, size)
        assert image.convert("RGB").getpixel((size // 2, 5)) == expected


def test_missing_logo_uses_fallback(logo_directory):
    assert bitcoin._logo(15, "missing.png").tobytes() == bitcoin._fallback_logo(15).tobytes()


def test_logo_change_invalidates_ticker_signature():
    assert bitcoin.TickerData(60000, logo_filename="bitcoin_logo.png").signature() != bitcoin.TickerData(60000, logo_filename="ethereum.png").signature()


@pytest.mark.parametrize("label", ["XNO/USD", "", "x" * 12])
def test_bitcoin_service_accepts_label(label):
    payload = {"price_entity": "sensor.nano_price", "label": label}
    assert service_schema("show_bitcoin")(payload) == payload


def test_bitcoin_service_rejects_long_label():
    with pytest.raises(vol.Invalid):
        service_schema("show_bitcoin")({"label": "x" * 13})


def test_bundled_nano_logo_is_not_the_fallback():
    bitcoin._logo.cache_clear()
    logo = bitcoin._logo(40, "nano_logo.png")
    assert logo.tobytes() != bitcoin._fallback_logo(40).tobytes()
    # Nano blue (#209CE9) at the coin's edge, not Bitcoin orange
    r, g, b, a = logo.getpixel((20, 3))
    assert a == 255 and b > 200 and r < 80


@pytest.mark.parametrize("price,width,expected", [
    (64250.4, 62, "$64,250"),
    (0.21981, 62, "$0.2198"),
    (0.21981, 30, "0.2198"),
    (0.21981, 24, "0.22"),
    (3.456, 62, "$3.46"),
])
def test_price_text_keeps_sub_dollar_precision(price, width, expected):
    assert bitcoin._fit_price(price, width) == expected


def test_sub_dollar_move_changes_signature():
    before = bitcoin.TickerData(0.2198, logo_filename="nano_logo.png", label="XNO/USD")
    after = bitcoin.TickerData(0.2214, logo_filename="nano_logo.png", label="XNO/USD")
    assert before.signature() != after.signature()
    assert bitcoin.display_price(0.2198) != bitcoin.display_price(0.2214)
    # Whole-dollar rounding for BTC is unchanged
    assert bitcoin.display_price(64250.4) == bitcoin.display_price(64249.6)


def test_label_changes_signature():
    assert bitcoin.TickerData(1.0).signature() != bitcoin.TickerData(1.0, label="XNO/USD").signature()


@pytest.mark.parametrize("size", [32, 64])
def test_nano_ticker_renders(size):
    bitcoin._logo.cache_clear()
    data = bitcoin.TickerData(0.2198, logo_filename="nano_logo.png", label="XNO/USD")
    with Image.open(io.BytesIO(bitcoin.render_bitcoin_gif(data, size))) as image:
        assert image.size == (size, size)
        r, g, b = image.convert("RGB").getpixel((size // 2, 2))
        assert b > 200 and r < 80


def test_signature_follows_the_price_as_drawn():
    # On a 32 px panel these two prices are drawn differently ($0.888 / $0.889)
    # although they round to the same four decimals.
    low, high = bitcoin.TickerData(0.88849), bitcoin.TickerData(0.88851)
    assert bitcoin.price_text(0.88849, 32) != bitcoin.price_text(0.88851, 32)
    assert low.signature(32) != high.signature(32)
    # A move that does not change the drawn text needs no new upload.
    assert bitcoin.TickerData(64250.4).signature(64) == bitcoin.TickerData(64249.6).signature(64)


def test_long_label_is_fitted_to_the_panel():
    fitted = bitcoin._fit_label("WWWWWWWWWWWW", 64)
    assert fitted and bitcoin._text_width(fitted) <= 64
    assert "WWWWWWWWWWWW".startswith(fitted)
    assert bitcoin._fit_label("XNO/USD", 64) == "XNO/USD"


def test_price_value_reads_the_drawn_text():
    assert bitcoin.price_value("$0.2291") == 0.2291
    assert bitcoin.price_value("$64,250") == 64250.0
    assert bitcoin.price_value("12.3K") == 12300.0
    assert bitcoin.price_value("1.2M") == 1_200_000.0
