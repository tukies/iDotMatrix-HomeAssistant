"""32x32 layout fixes for the clock, CO2 and weather renderers.

GOLDEN holds frame hashes recorded before the fixes: every 64x64 output and
every 32x32 output that already fit must stay pixel-identical.
"""
import hashlib
import io
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
import voluptuous as vol
from PIL import Image

from custom_components.idotmatrix import clockface, co2, weather
from custom_components.idotmatrix.service_validation import service_schema
from custom_components.idotmatrix.clockface import (
    ClockFaceData,
    render_analog_gif,
    render_clockface_gif,
)
from custom_components.idotmatrix.co2 import CO2Data, render_co2_gif
from custom_components.idotmatrix.weather import WeatherData, _text_width, render_weather_gif


def frame_digest(gif_bytes: bytes) -> str:
    """Hash the decoded RGB pixels and timing of every frame."""
    h = hashlib.sha256()
    with Image.open(io.BytesIO(gif_bytes)) as image:
        for index in range(image.n_frames):
            image.seek(index)
            h.update(str(image.info.get("duration")).encode())
            h.update(image.convert("RGB").tobytes())
    return h.hexdigest()[:16]


def golden_cases():
    """(key, callable) pairs whose output must not change."""
    cases = []
    for size in (32, 64):
        for month, day in ((1, 1), (5, 9), (9, 28), (12, 25)):
            for hour, h24 in ((0, True), (9, False), (13, False), (23, True)):
                for show_date in (True, False):
                    data = ClockFaceData(hour, 7, (month + day) % 7, month, day,
                                         hour24=h24, show_date=show_date)
                    key = f"clock-{size}-{month}-{day}-{hour}-{h24}-{show_date}"
                    cases.append((key, lambda d=data, s=size: render_clockface_gif(d, s)))
                    cases.append((f"analog-{key}",
                                  lambda d=data, s=size: render_analog_gif(d, s)))
                    if size == 64:
                        cases.append((f"{key}-red", lambda d=data: render_clockface_gif(
                            d, 64, (255, 0, 0))))
    for ppm in (400, 799, 999, 1000, 1250, 2500, 5000):
        cases.append((f"co2-64-{ppm}", lambda p=ppm: render_co2_gif(CO2Data(p), 64)))
    for cond in ("sunny", "cloudy", "lightning-rainy", "snowy"):
        for temp, high, low in ((-28, -20, -31), (-10, -8, -12), (-5, -2, -9),
                                (0, 3, -1), (23, 25, 12), (35, 38, 21)):
            data = WeatherData(cond, temp, humidity=60, wind_speed=12, high=high, low=low)
            cases.append((f"weather-64-{cond}-{temp}",
                          lambda d=data: render_weather_gif(d, 64)))
        # 32x32 values that already fit next to the icon and in the hi/lo row
        for temp, high, low in ((-9, -5, -9), (-5, -2, -9), (0, 3, -1),
                                (9, 12, 4), (23, 25, 12), (35, 38, 21)):
            data = WeatherData(cond, temp, humidity=60, high=high, low=low)
            cases.append((f"weather-32-{cond}-{temp}",
                          lambda d=data: render_weather_gif(d, 32)))
    return cases


# Recorded from the renderers before the 32x32 fixes (frame_digest).
GOLDEN = {
    'clock-32-1-1-0-True-True': '278c2e86ec5f96f7',
    'analog-clock-32-1-1-0-True-True': 'ade091144de11027',
    'clock-32-1-1-0-True-False': 'a4190af2d366afb1',
    'analog-clock-32-1-1-0-True-False': 'ade091144de11027',
    'clock-32-1-1-9-False-True': '1700171e44c81b5f',
    'analog-clock-32-1-1-9-False-True': '3d1e3dbf31f8d6e1',
    'clock-32-1-1-9-False-False': '0ad3c968b15e52ea',
    'analog-clock-32-1-1-9-False-False': '3d1e3dbf31f8d6e1',
    'clock-32-1-1-13-False-True': '06ff765c47e5375c',
    'analog-clock-32-1-1-13-False-True': 'c1d4ed4c3a74e84d',
    'clock-32-1-1-13-False-False': 'c1b2e69380726d4c',
    'analog-clock-32-1-1-13-False-False': 'c1d4ed4c3a74e84d',
    'clock-32-1-1-23-True-True': 'd145b1e0dab88810',
    'analog-clock-32-1-1-23-True-True': '5e96335adb222118',
    'clock-32-1-1-23-True-False': 'a7f8df8925f70c8d',
    'analog-clock-32-1-1-23-True-False': '5e96335adb222118',
    'clock-32-5-9-0-True-True': 'bfa3df431c75c251',
    'analog-clock-32-5-9-0-True-True': 'ade091144de11027',
    'clock-32-5-9-0-True-False': 'a4190af2d366afb1',
    'analog-clock-32-5-9-0-True-False': 'ade091144de11027',
    'clock-32-5-9-9-False-True': '7ddb67c489400c46',
    'analog-clock-32-5-9-9-False-True': '3d1e3dbf31f8d6e1',
    'clock-32-5-9-9-False-False': '0ad3c968b15e52ea',
    'analog-clock-32-5-9-9-False-False': '3d1e3dbf31f8d6e1',
    'clock-32-5-9-13-False-True': '5635ec20e3cbc049',
    'analog-clock-32-5-9-13-False-True': 'c1d4ed4c3a74e84d',
    'clock-32-5-9-13-False-False': 'c1b2e69380726d4c',
    'analog-clock-32-5-9-13-False-False': 'c1d4ed4c3a74e84d',
    'clock-32-5-9-23-True-True': '3a3cf622ae466ea2',
    'analog-clock-32-5-9-23-True-True': '5e96335adb222118',
    'clock-32-5-9-23-True-False': 'a7f8df8925f70c8d',
    'analog-clock-32-5-9-23-True-False': '5e96335adb222118',
    'clock-32-9-28-0-True-True': '27250d725a094255',
    'analog-clock-32-9-28-0-True-True': 'ade091144de11027',
    'clock-32-9-28-0-True-False': 'a4190af2d366afb1',
    'analog-clock-32-9-28-0-True-False': 'ade091144de11027',
    'clock-32-9-28-9-False-True': 'e88758e44c0eeaad',
    'analog-clock-32-9-28-9-False-True': '3d1e3dbf31f8d6e1',
    'clock-32-9-28-9-False-False': '0ad3c968b15e52ea',
    'analog-clock-32-9-28-9-False-False': '3d1e3dbf31f8d6e1',
    'clock-32-9-28-13-False-True': 'd47f909fa608ab9c',
    'analog-clock-32-9-28-13-False-True': 'c1d4ed4c3a74e84d',
    'clock-32-9-28-13-False-False': 'c1b2e69380726d4c',
    'analog-clock-32-9-28-13-False-False': 'c1d4ed4c3a74e84d',
    'clock-32-9-28-23-True-True': '5e730d058bd48825',
    'analog-clock-32-9-28-23-True-True': '5e96335adb222118',
    'clock-32-9-28-23-True-False': 'a7f8df8925f70c8d',
    'analog-clock-32-9-28-23-True-False': '5e96335adb222118',
    'clock-32-12-25-0-True-True': '784d53d0eb3e7c81',
    'analog-clock-32-12-25-0-True-True': 'ade091144de11027',
    'clock-32-12-25-0-True-False': 'a4190af2d366afb1',
    'analog-clock-32-12-25-0-True-False': 'ade091144de11027',
    'clock-32-12-25-9-False-True': '129b65f7befd3b2e',
    'analog-clock-32-12-25-9-False-True': '3d1e3dbf31f8d6e1',
    'clock-32-12-25-9-False-False': '0ad3c968b15e52ea',
    'analog-clock-32-12-25-9-False-False': '3d1e3dbf31f8d6e1',
    'clock-32-12-25-13-False-True': 'ae859557213e88f6',
    'analog-clock-32-12-25-13-False-True': 'c1d4ed4c3a74e84d',
    'clock-32-12-25-13-False-False': 'c1b2e69380726d4c',
    'analog-clock-32-12-25-13-False-False': 'c1d4ed4c3a74e84d',
    'clock-32-12-25-23-True-True': '5ca894dd307d10a0',
    'analog-clock-32-12-25-23-True-True': '5e96335adb222118',
    'clock-32-12-25-23-True-False': 'a7f8df8925f70c8d',
    'analog-clock-32-12-25-23-True-False': '5e96335adb222118',
    'clock-64-1-1-0-True-True': 'c5c01e08361bf041',
    'analog-clock-64-1-1-0-True-True': 'cae40ca646d7618b',
    'clock-64-1-1-0-True-True-red': '42b005e84fd6f08a',
    'clock-64-1-1-0-True-False': 'd0fb7bfe7deba76a',
    'analog-clock-64-1-1-0-True-False': '9be486e1bfeeb88a',
    'clock-64-1-1-0-True-False-red': '3eb3c23f1fa8326a',
    'clock-64-1-1-9-False-True': 'd479fac21d5c57cd',
    'analog-clock-64-1-1-9-False-True': '6d787873e707cd6c',
    'clock-64-1-1-9-False-True-red': '9c3465940049ee0f',
    'clock-64-1-1-9-False-False': '7d32cfcf4158850c',
    'analog-clock-64-1-1-9-False-False': '923e08f1f733b000',
    'clock-64-1-1-9-False-False-red': '34b99db476eada39',
    'clock-64-1-1-13-False-True': '3cb7e23b95fed6c3',
    'analog-clock-64-1-1-13-False-True': 'ecc8499e83ef1fa1',
    'clock-64-1-1-13-False-True-red': '1e6678255e902039',
    'clock-64-1-1-13-False-False': 'a6b966ab3ccba132',
    'analog-clock-64-1-1-13-False-False': '3227bef87445ce74',
    'clock-64-1-1-13-False-False-red': 'a2150ba08f2e5354',
    'clock-64-1-1-23-True-True': 'b6eccea7a0595ed2',
    'analog-clock-64-1-1-23-True-True': 'c0f1cab1a23b1bec',
    'clock-64-1-1-23-True-True-red': 'f75b32e791e12be6',
    'clock-64-1-1-23-True-False': 'a21b546b12b5fa4b',
    'analog-clock-64-1-1-23-True-False': '85d5df101b0fa12a',
    'clock-64-1-1-23-True-False-red': 'a246b166eee3a9e6',
    'clock-64-5-9-0-True-True': '587e325b5306b79e',
    'analog-clock-64-5-9-0-True-True': '45ec9a6a6bd88517',
    'clock-64-5-9-0-True-True-red': '7f9509739d7170e5',
    'clock-64-5-9-0-True-False': '7c3649b261a91049',
    'analog-clock-64-5-9-0-True-False': '9be486e1bfeeb88a',
    'clock-64-5-9-0-True-False-red': 'd4ba17e144f0c9a6',
    'clock-64-5-9-9-False-True': 'f4c8780558cbdc3b',
    'analog-clock-64-5-9-9-False-True': 'c30df1a9e4f57d6e',
    'clock-64-5-9-9-False-True-red': '227ec171c69fe2d2',
    'clock-64-5-9-9-False-False': 'cc1257a8cb392aef',
    'analog-clock-64-5-9-9-False-False': '923e08f1f733b000',
    'clock-64-5-9-9-False-False-red': 'ff95b96da0664b15',
    'clock-64-5-9-13-False-True': '56a5cbb1b8880f63',
    'analog-clock-64-5-9-13-False-True': 'eed69b600cec85cb',
    'clock-64-5-9-13-False-True-red': '9fdca5b4954fea70',
    'clock-64-5-9-13-False-False': '69ae2af5d28fd8e1',
    'analog-clock-64-5-9-13-False-False': '3227bef87445ce74',
    'clock-64-5-9-13-False-False-red': 'ab41873c343c4114',
    'clock-64-5-9-23-True-True': 'fabf3cf1941d4006',
    'analog-clock-64-5-9-23-True-True': '74d375edc8e2850f',
    'clock-64-5-9-23-True-True-red': '2084433ade67ecd5',
    'clock-64-5-9-23-True-False': 'f13629d5abccb19e',
    'analog-clock-64-5-9-23-True-False': '85d5df101b0fa12a',
    'clock-64-5-9-23-True-False-red': 'd0ab240498295ab9',
    'clock-64-9-28-0-True-True': '72c177a7034cfaf1',
    'analog-clock-64-9-28-0-True-True': 'dd4c0d9c07f2a63e',
    'clock-64-9-28-0-True-True-red': 'c71121616c2a39bf',
    'clock-64-9-28-0-True-False': 'd0fb7bfe7deba76a',
    'analog-clock-64-9-28-0-True-False': '9be486e1bfeeb88a',
    'clock-64-9-28-0-True-False-red': '3eb3c23f1fa8326a',
    'clock-64-9-28-9-False-True': 'eaf493cde6a7c1c4',
    'analog-clock-64-9-28-9-False-True': 'd2a1b2ea38925a93',
    'clock-64-9-28-9-False-True-red': '891aed9fcb39d63e',
    'clock-64-9-28-9-False-False': '7d32cfcf4158850c',
    'analog-clock-64-9-28-9-False-False': '923e08f1f733b000',
    'clock-64-9-28-9-False-False-red': '34b99db476eada39',
    'clock-64-9-28-13-False-True': '3e4b944a227273f1',
    'analog-clock-64-9-28-13-False-True': '5a0f60f2be8886bd',
    'clock-64-9-28-13-False-True-red': 'bf8531e1c85094ef',
    'clock-64-9-28-13-False-False': 'a6b966ab3ccba132',
    'analog-clock-64-9-28-13-False-False': '3227bef87445ce74',
    'clock-64-9-28-13-False-False-red': 'a2150ba08f2e5354',
    'clock-64-9-28-23-True-True': '5a7e660f9e930f74',
    'analog-clock-64-9-28-23-True-True': 'd28528be0645773b',
    'clock-64-9-28-23-True-True-red': '148a7126260aa516',
    'clock-64-9-28-23-True-False': 'a21b546b12b5fa4b',
    'analog-clock-64-9-28-23-True-False': '85d5df101b0fa12a',
    'clock-64-9-28-23-True-False-red': 'a246b166eee3a9e6',
    'clock-64-12-25-0-True-True': 'dda3fea4a155722e',
    'analog-clock-64-12-25-0-True-True': 'bc20ac57faa9969e',
    'clock-64-12-25-0-True-True-red': 'ad535d11cdf1db5d',
    'clock-64-12-25-0-True-False': 'd0fb7bfe7deba76a',
    'analog-clock-64-12-25-0-True-False': '9be486e1bfeeb88a',
    'clock-64-12-25-0-True-False-red': '3eb3c23f1fa8326a',
    'clock-64-12-25-9-False-True': '41b1ff42ba5207c3',
    'analog-clock-64-12-25-9-False-True': 'a4287740c6acc709',
    'clock-64-12-25-9-False-True-red': '10a96bca6ae6e092',
    'clock-64-12-25-9-False-False': '7d32cfcf4158850c',
    'analog-clock-64-12-25-9-False-False': '923e08f1f733b000',
    'clock-64-12-25-9-False-False-red': '34b99db476eada39',
    'clock-64-12-25-13-False-True': 'e27150ae5868176a',
    'analog-clock-64-12-25-13-False-True': '1d59fb1d3d5f8945',
    'clock-64-12-25-13-False-True-red': '9f321fe4c479dc08',
    'clock-64-12-25-13-False-False': 'a6b966ab3ccba132',
    'analog-clock-64-12-25-13-False-False': '3227bef87445ce74',
    'clock-64-12-25-13-False-False-red': 'a2150ba08f2e5354',
    'clock-64-12-25-23-True-True': '5189fb3e8a1254ef',
    'analog-clock-64-12-25-23-True-True': '606b34e966da9572',
    'clock-64-12-25-23-True-True-red': '1c2079450ccebcde',
    'clock-64-12-25-23-True-False': 'a21b546b12b5fa4b',
    'analog-clock-64-12-25-23-True-False': '85d5df101b0fa12a',
    'clock-64-12-25-23-True-False-red': 'a246b166eee3a9e6',
    'co2-64-400': 'cb63743acdfd198a',
    'co2-64-799': '00625523bf029090',
    'co2-64-999': 'e3224d171f3bbd21',
    'co2-64-1000': '801d88070413d500',
    'co2-64-1250': '44ce9b102be15eaa',
    'co2-64-2500': '19908a2b40c4ef4e',
    'co2-64-5000': 'd08bd4eaddb7c5d7',
    'weather-64-sunny--28': 'cd35f268a4863732',
    'weather-64-sunny--10': 'b4d55789fb6fa9d4',
    'weather-64-sunny--5': '0d5477c03ae0f1a0',
    'weather-64-sunny-0': '56ba042cc5c55181',
    'weather-64-sunny-23': 'a72cbdf441dc9b8a',
    'weather-64-sunny-35': 'fea2cea3ff194544',
    'weather-32-sunny--9': '80e242172c8ee458',
    'weather-32-sunny--5': '541b673427b32dcf',
    'weather-32-sunny-0': '3c807a02650f2546',
    'weather-32-sunny-9': 'f3bc87c2ef95740d',
    'weather-32-sunny-23': '8f2b47792bd315f1',
    'weather-32-sunny-35': '536bdac570c87ad4',
    'weather-64-cloudy--28': '7c92e9c653ce18ea',
    'weather-64-cloudy--10': 'fae3fce06695effd',
    'weather-64-cloudy--5': '84e86a1eeb38fc97',
    'weather-64-cloudy-0': 'eb8d5cd7e0aa02a9',
    'weather-64-cloudy-23': 'aa33753c393eea62',
    'weather-64-cloudy-35': '98d2449762ea0722',
    'weather-32-cloudy--9': '227edb5aac3d8156',
    'weather-32-cloudy--5': '65c14b021b20fc0b',
    'weather-32-cloudy-0': '5e7ef721a2930d15',
    'weather-32-cloudy-9': '3b4001a3e684966e',
    'weather-32-cloudy-23': 'fa3d5dfac1ef99eb',
    'weather-32-cloudy-35': 'c8dfbbd1cdbd37cd',
    'weather-64-lightning-rainy--28': '06f3b8bb10989d5e',
    'weather-64-lightning-rainy--10': '3a22a9a386a904a8',
    'weather-64-lightning-rainy--5': 'e58d85229d5f2a89',
    'weather-64-lightning-rainy-0': '29de67ebbf03ccf6',
    'weather-64-lightning-rainy-23': '616c0abf07e2c342',
    'weather-64-lightning-rainy-35': '7979c3cf2be18a84',
    'weather-32-lightning-rainy--9': 'd7d520a8e43008f4',
    'weather-32-lightning-rainy--5': '3a6403632815c3ff',
    'weather-32-lightning-rainy-0': '3b56f8f1cdecec6b',
    'weather-32-lightning-rainy-9': '56d390251675e150',
    'weather-32-lightning-rainy-23': '9a500ea16836705b',
    'weather-32-lightning-rainy-35': '05c073c667b2229a',
    'weather-64-snowy--28': '205f259ba2f21db7',
    'weather-64-snowy--10': 'd221efb02b92a85e',
    'weather-64-snowy--5': '7c4b94523740470c',
    'weather-64-snowy-0': 'f6c6b61275ce0cee',
    'weather-64-snowy-23': 'd4e3d67dd198ef3c',
    'weather-64-snowy-35': '62157786c882841e',
    'weather-32-snowy--9': '728f34d959ec6322',
    'weather-32-snowy--5': 'efd1328294ee59c9',
    'weather-32-snowy-0': '711ff8f8c5d19803',
    'weather-32-snowy-9': 'b83cf8fb6e76e995',
    'weather-32-snowy-23': '3db797329d0a7f45',
    'weather-32-snowy-35': '072e0e39f54457b7',
}


@pytest.mark.parametrize("key, render", golden_cases(), ids=lambda v: v if isinstance(v, str) else "")
def test_existing_output_is_unchanged(key, render):
    assert frame_digest(render()) == GOLDEN[key]


def _bounds_checked(module, monkeypatch, size=32):
    """Make every text draw in `module` assert it stays on the panel."""
    real = module._draw_text
    misses = []

    def checked(d, x, y, text, color, scale=1):
        w = _text_width(text, scale)
        if x < 0 or y < 0 or x + w > size or y + 7 * scale > size:
            misses.append((text, x, y, w))
        return real(d, x, y, text, color, scale)

    monkeypatch.setattr(module, "_draw_text", checked)
    return misses


def test_day_month_date_fits_32_every_day(monkeypatch):
    misses = _bounds_checked(clockface, monkeypatch)
    day = date(2027, 1, 1)
    while day.year == 2027:
        data = ClockFaceData(23, 59, day.weekday(), day.month, day.day,
                             date_format="day_month")
        render_clockface_gif(data, 32)
        day += timedelta(days=1)
    assert misses == []


def test_date_formats():
    data = ClockFaceData(8, 5, 4, 12, 25)
    assert clockface._date_text(data) == "DEC 25"
    data.date_format = "day_month"
    assert clockface._date_text(data) == "25.12."
    data.day, data.month = 1, 3
    assert clockface._date_text(data) == "01.03."


def test_day_month_on_64_keeps_layout():
    data = ClockFaceData(13, 5, 4, 12, 25, hour24=False, date_format="day_month")
    with Image.open(io.BytesIO(render_clockface_gif(data, 64))) as image:
        assert image.size == (64, 64)


def _first_frame(gif_bytes):
    with Image.open(io.BytesIO(gif_bytes)) as image:
        return image.convert("RGB")


def test_small_clock_uses_explicit_accent():
    accent = (255, 0, 0)
    data = ClockFaceData(12, 34, 0, 12, 25, date_format="day_month")
    frame = _first_frame(render_clockface_gif(data, 32, accent))
    assert frame.getpixel((16, 14)) == accent
    date_pixels = {frame.getpixel((x, y)) for x in range(32) for y in range(18, 25)}
    assert date_pixels == {(0, 0, 0), accent}
    # without a color the rule is absent and the date stays gray
    plain = _first_frame(render_clockface_gif(data, 32))
    assert plain.getpixel((16, 14)) == (0, 0, 0)
    assert clockface.LABEL_COLOR in {plain.getpixel((x, 20)) for x in range(32)}


def test_small_co2_reading_and_label_fit(monkeypatch):
    misses = _bounds_checked(co2, monkeypatch)
    real_scaled = co2._draw_scaled

    def checked(d, x, y, text, color, sx, sy, gap):
        w = co2._scaled_width(text, sx, gap)
        if x < 0 or x + w > 32 or y + 7 * sy > 32:
            misses.append((text, x, w))
        return real_scaled(d, x, y, text, color, sx, sy, gap)

    monkeypatch.setattr(co2, "_draw_scaled", checked)
    for ppm in [*range(300, 1000, 37), 999, 1000, 1111, 1888, 2000, 4999, 9999]:
        render_co2_gif(CO2Data(ppm), 32)
    assert misses == []


def test_small_co2_prefers_double_width():
    assert co2._small_ppm_style("88", 32) == (2, 2)
    assert co2._small_ppm_style("888", 32) == (2, 1)
    assert co2._small_ppm_style("1888", 32) == (1, 1)


def test_small_weather_temperatures_fit(monkeypatch):
    misses = _bounds_checked(weather, monkeypatch)
    for temp in range(-40, 46, 3):
        for high, low in ((temp, temp), (temp + 9, temp - 9), (-28, -31), (-88, -88)):
            render_weather_gif(WeatherData("cloudy", temp, humidity=55, high=high, low=low), 32)
    assert misses == []
    # the temperature must also stay right of the 16 px icon
    for temp in range(-40, 100):
        assert _text_width(weather._small_temp_text(temp)) <= 16


def test_small_weather_keeps_degree_when_it_fits():
    assert weather._small_temp_text(-9) == "-9°"
    assert weather._small_temp_text(23) == "23°"
    assert weather._small_temp_text(-12) == "-12"


def test_date_format_validation():
    schema = service_schema("show_clock")
    assert schema({"date_format": "day_month"}) == {"date_format": "day_month"}
    with pytest.raises(vol.Invalid):
        schema({"date_format": "dd.mm."})


@pytest.fixture
async def coordinator(tmp_path):
    from homeassistant.core import HomeAssistant
    from custom_components.idotmatrix.coordinator import IDotMatrixCoordinator
    hass = HomeAssistant(str(tmp_path))
    entry = SimpleNamespace(options={}, entry_id="test", data={},
                            async_on_unload=Mock(), pref_disable_polling=False)
    c = IDotMatrixCoordinator(hass, entry)
    yield c
    await c.async_shutdown()


@pytest.mark.asyncio
@pytest.mark.parametrize("cfg, accent, date_format", [
    ({"face": "pixel", "pixel_size": 32}, None, "month_day"),
    ({"face": "pixel", "color": [255, 210, 100], "date_format": "day_month"},
     (255, 210, 100), "day_month"),
    ({"face": "analog"}, (100, 210, 110), "month_day"),
])
async def test_coordinator_passes_clock_options(coordinator, monkeypatch, cfg, accent, date_format):
    from custom_components.idotmatrix import coordinator as module
    calls = []

    async def executor(fn, *args):
        calls.append((fn, args))
        return b"GIF89a"

    monkeypatch.setattr(coordinator.hass, "async_add_executor_job", executor)
    monkeypatch.setattr(coordinator, "_upload_single", AsyncMock(return_value=True))
    assert await coordinator.async_show_clock(cfg, force=True) is True
    (fn, (data, size, passed)), = calls
    assert fn is (module.render_analog_gif if cfg["face"] == "analog" else module.render_clockface_gif)
    assert passed == accent
    assert data.date_format == date_format
