"""Per-device white balance (options flow white_point)."""
import io
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from PIL import Image

from custom_components.idotmatrix import coordinator as module
from custom_components.idotmatrix.clockface import ClockFaceData, render_clockface_gif
from custom_components.idotmatrix.config_flow import OptionsFlowHandler
from custom_components.idotmatrix.const import CONF_DISPLAY_MODE, CONF_WHITE_POINT
from custom_components.idotmatrix.weather import WeatherData, render_weather_gif
from custom_components.idotmatrix.whitebalance import (
    NEUTRAL,
    apply_to_gif,
    apply_to_image,
    normalize_white_point,
    scale_color,
)

WP = (255, 210, 100)


def frames(gif_bytes):
    with Image.open(io.BytesIO(gif_bytes)) as image:
        out = []
        for index in range(image.n_frames):
            image.seek(index)
            out.append(image.convert("RGB"))
        return out


def test_scale_color():
    assert scale_color((255, 255, 255), WP) == WP
    assert scale_color((0, 0, 0), WP) == (0, 0, 0)
    assert scale_color((255, 0, 40), WP) == (255, 0, 16)
    assert scale_color([12, 34, 56], NEUTRAL) == (12, 34, 56)
    assert scale_color((12, 34, 56), None) == (12, 34, 56)


@pytest.mark.parametrize("value, expected", [
    (None, NEUTRAL), ([], NEUTRAL), ([1, 2], NEUTRAL),
    ([255, 210, 100], WP), (["255", 300, -5], (255, 255, 0)),
])
def test_normalize_white_point(value, expected):
    assert normalize_white_point(value) == expected


def test_neutral_white_point_returns_inputs_unchanged():
    gif = render_clockface_gif(ClockFaceData(12, 34, 0, 12, 25), 32)
    image = Image.new("RGB", (4, 4), (10, 200, 255))
    assert apply_to_gif(gif, NEUTRAL) is gif
    assert apply_to_gif(gif, None) is gif
    assert apply_to_image(image, NEUTRAL) is image


@pytest.mark.parametrize("gif", [
    render_clockface_gif(ClockFaceData(12, 34, 0, 12, 25), 64),
    render_weather_gif(WeatherData("lightning-rainy", -12, humidity=80, high=-8, low=-15), 32),
], ids=["clock64", "weather32"])
def test_rendered_gif_palette_is_scaled_and_structure_kept(gif):
    corrected = apply_to_gif(gif, WP)
    assert len(corrected) == len(gif)
    before, after = frames(gif), frames(corrected)
    assert len(before) == len(after)
    for b, a in zip(before, after):
        assert a.tobytes() == apply_to_image(b, WP).tobytes()
    # only color table bytes may differ: header and everything after the
    # 256-entry global table are byte-identical
    assert corrected[:13] == gif[:13]
    assert corrected[13 + 768:] == gif[13 + 768:]


def test_gif_with_local_color_tables():
    a = Image.new("RGB", (8, 8), (255, 255, 255))
    b = Image.new("RGB", (8, 8), (0, 128, 255))
    b.paste((255, 0, 0), (0, 0, 4, 4))
    buf = io.BytesIO()
    a.save(buf, format="GIF", save_all=True, append_images=[b], duration=100, loop=0)
    gif = buf.getvalue()
    for before, after in zip(frames(gif), frames(apply_to_gif(gif, WP))):
        assert after.tobytes() == apply_to_image(before, WP).tobytes()


def test_rgba_image_keeps_alpha():
    image = Image.new("RGBA", (2, 2), (255, 255, 255, 77))
    out = apply_to_image(image, WP)
    assert out.mode == "RGBA"
    assert out.getpixel((0, 0)) == (*WP, 77)


def test_rejects_non_gif():
    with pytest.raises(ValueError):
        apply_to_gif(b"\x89PNG....", WP)


@pytest.fixture
async def make_coordinator(tmp_path):
    from homeassistant.core import HomeAssistant
    created = []

    async def make(options):
        hass = HomeAssistant(str(tmp_path))
        entry = SimpleNamespace(options=options, entry_id="test", data={},
                                async_on_unload=Mock(), pref_disable_polling=False)
        c = module.IDotMatrixCoordinator(hass, entry)

        async def direct(fn, *args, generation=None, **kwargs):
            return await fn(*args, **kwargs)

        c._device_call = direct
        created.append(c)
        return c

    yield make
    for c in created:
        await c.async_shutdown()


@pytest.mark.asyncio
@pytest.mark.parametrize("options, expected", [
    ({}, (255, 255, 255)),
    ({CONF_WHITE_POINT: list(WP)}, WP),
])
async def test_show_color_uses_white_point(make_coordinator, monkeypatch, options, expected):
    c = await make_coordinator(options)
    set_mode = AsyncMock(return_value=True)
    monkeypatch.setattr(module.FullscreenColor, "setMode", set_mode)
    await c.async_show_color([255, 255, 255])
    assert tuple(set_mode.await_args.args[-3:]) == expected


@pytest.mark.asyncio
async def test_rendered_upload_is_corrected(make_coordinator, monkeypatch):
    c = await make_coordinator({CONF_WHITE_POINT: list(WP)})
    sent = []

    async def upload(self, path):
        sent.append(Path(path).read_bytes())
        return True

    monkeypatch.setattr(module.IDMGif, "uploadSingleRaw", upload)
    gif = render_clockface_gif(ClockFaceData(12, 34, 0, 12, 25), 32)
    assert await c._upload_single(gif) is True
    assert sent == [apply_to_gif(gif, WP)]


@pytest.mark.asyncio
async def test_design_image_upload_is_corrected(make_coordinator, monkeypatch):
    c = await make_coordinator({CONF_WHITE_POINT: list(WP)})
    sent = []

    async def upload(self, path, pixel_size):
        with Image.open(path) as image:
            sent.append(image.convert("RGB").getpixel((0, 0)))
        return True

    monkeypatch.setattr(module.IDMImage, "setMode", AsyncMock(return_value=True))
    monkeypatch.setattr(module.IDMImage, "uploadProcessed", upload)
    await c._upload_image(Image.new("RGB", (32, 32), (255, 255, 255)), 32)
    assert sent == [WP]


@pytest.mark.asyncio
async def test_user_gif_file_is_sent_unchanged(make_coordinator, monkeypatch, tmp_path):
    c = await make_coordinator({CONF_WHITE_POINT: list(WP)})
    user_gif = tmp_path / "mine.gif"
    user_gif.write_bytes(render_clockface_gif(ClockFaceData(1, 2, 3, 4, 5), 32))
    original = user_gif.read_bytes()
    paths = []

    async def upload(self, path):
        paths.append(path)
        return True

    monkeypatch.setattr(module.Common, "reset", AsyncMock(return_value=True))
    monkeypatch.setattr(module.asyncio, "sleep", AsyncMock())
    monkeypatch.setattr(module.IDMGif, "uploadSingleRaw", upload)
    await c.async_display_gif(str(user_gif))
    assert paths == [str(user_gif)]
    assert user_gif.read_bytes() == original


@pytest.mark.asyncio
@pytest.mark.parametrize("submitted, stored", [
    ({CONF_DISPLAY_MODE: "design", CONF_WHITE_POINT: [255, 255, 255]}, {CONF_DISPLAY_MODE: "design"}),
    ({CONF_DISPLAY_MODE: "design"}, {CONF_DISPLAY_MODE: "design"}),
    ({CONF_DISPLAY_MODE: "text", CONF_WHITE_POINT: [255, 210, 100]},
     {CONF_DISPLAY_MODE: "text", CONF_WHITE_POINT: [255, 210, 100]}),
])
async def test_options_flow_stores_white_point_only_when_set(submitted, stored):
    flow = OptionsFlowHandler()
    flow.async_create_entry = Mock(side_effect=lambda **kw: kw)
    result = await flow.async_step_init(dict(submitted))
    assert result["data"] == stored
