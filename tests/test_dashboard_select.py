"""The device-page Dashboard selector drives the same modes as the services."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from custom_components.idotmatrix.const import DASHBOARD_OPTIONS
from custom_components.idotmatrix.coordinator import IDotMatrixCoordinator
from custom_components.idotmatrix.select import IDotMatrixDashboard


def make(tmp_path, options=None):
    hass = HomeAssistant(str(tmp_path))
    entry = SimpleNamespace(
        options=options or {}, entry_id="test", data={"mac_address": "AA:BB:CC:DD:EE:FF"},
        async_on_unload=Mock(), pref_disable_polling=False,
    )
    c = IDotMatrixCoordinator(hass, entry)
    c.text_settings["screen_size"] = 64
    select = IDotMatrixDashboard(c, entry)
    select.async_write_ha_state = Mock()
    return c, select


@pytest.mark.asyncio
async def test_selector_reports_none_until_a_mode_runs(tmp_path):
    c, select = make(tmp_path)
    try:
        assert select.current_option == "None"
        assert set(select.options) == set(DASHBOARD_OPTIONS.values())
    finally:
        await c.async_shutdown()


@pytest.mark.asyncio
async def test_selecting_uses_configured_entities_and_panel_size(tmp_path):
    c, select = make(tmp_path, {
        "co2_entity": "sensor.office_co2", "power_entity": "sensor.home_power",
        "heat_entity": "climate.heat", "gif_path": "/media/gifs", "gif_interval": 30.0,
    })
    try:
        c.async_start_co2_mode = AsyncMock(return_value=True)
        c.async_start_power_mode = AsyncMock(return_value=True)
        c.async_start_thermostat_mode = AsyncMock(return_value=True)
        c.async_start_clock_mode = AsyncMock(return_value=True)
        c.async_display_gif = AsyncMock()
        await select.async_select_option("CO2 gauge")
        c.async_start_co2_mode.assert_awaited_once_with({"pixel_size": 64, "co2_entity": "sensor.office_co2"})
        await select.async_select_option("Power gauge")
        c.async_start_power_mode.assert_awaited_once_with({
            "pixel_size": 64, "power_entity": "sensor.home_power",
            "heat_entity": "climate.heat", "cool_entity": None,
        })
        await select.async_select_option("Thermostats")
        c.async_start_thermostat_mode.assert_awaited_once_with(
            {"pixel_size": 64, "heat_entity": "climate.heat", "cool_entity": None}
        )
        await select.async_select_option("Analog clock")
        assert c.async_start_clock_mode.await_args.args[0]["face"] == "analog"
        await select.async_select_option("GIF carousel")
        c.async_display_gif.assert_awaited_once_with("/media/gifs", 30)
    finally:
        await c.async_shutdown()


@pytest.mark.asyncio
@pytest.mark.parametrize("option", ["CO2 gauge", "Power gauge", "Thermostats", "Price ticker", "GIF carousel", "Weather"])
async def test_unconfigured_dashboard_explains_where_to_configure(tmp_path, option):
    c, select = make(tmp_path)
    try:
        with pytest.raises(HomeAssistantError, match="Configure"):
            await select.async_select_option(option)
        assert select.current_option == "None"
    finally:
        await c.async_shutdown()


@pytest.mark.asyncio
async def test_weather_falls_back_to_first_weather_entity(tmp_path):
    c, select = make(tmp_path)
    try:
        c.hass.states.async_set("weather.home", "sunny")
        c.async_start_weather_mode = AsyncMock(return_value=True)
        await select.async_select_option("Weather")
        c.async_start_weather_mode.assert_awaited_once_with({"pixel_size": 64, "weather_entity": "weather.home"})
    finally:
        await c.async_shutdown()


@pytest.mark.asyncio
async def test_selector_follows_modes_started_elsewhere_and_failed_uploads(tmp_path, monkeypatch):
    c, select = make(tmp_path, {"co2_entity": "sensor.office_co2"})
    try:
        listener = Mock()
        c.async_add_listener(listener)
        monkeypatch.setattr(c, "async_show_moon", AsyncMock(return_value=True))
        await c.async_start_moon_mode({"pixel_size": 64})  # as the show_moon action does
        assert select.current_option == "Moon phase"
        assert listener.called
        monkeypatch.setattr(c, "async_show_clock", AsyncMock(return_value=True))
        await c.async_start_clock_mode({"face": "analog"})
        assert select.current_option == "Analog clock"
        await c.async_start_clock_mode({"face": "pixel"})
        assert select.current_option == "Clock"
        monkeypatch.setattr(c, "async_show_co2", AsyncMock(return_value=False))
        with pytest.raises(HomeAssistantError, match="upload failed"):
            await select.async_select_option("CO2 gauge")
    finally:
        await c.async_shutdown()


@pytest.mark.asyncio
async def test_none_stops_everything_and_small_panels_are_rejected(tmp_path, monkeypatch):
    c, select = make(tmp_path)
    try:
        monkeypatch.setattr(c, "async_show_sun", AsyncMock(return_value=True))
        await select.async_select_option("Sunrise / sunset")
        assert select.current_option == "Sunrise / sunset"
        await select.async_select_option("None")
        assert select.current_option == "None"
        assert c._sun_unsub is None
        c.text_settings["screen_size"] = 16
        with pytest.raises(HomeAssistantError, match="32x32 or 64x64"):
            await select.async_select_option("Moon phase")
    finally:
        await c.async_shutdown()


@pytest.mark.asyncio
async def test_selector_keeps_showing_the_dashboard_a_message_interrupts(tmp_path, monkeypatch):
    c, select = make(tmp_path)
    try:
        monkeypatch.setattr(c, "async_show_moon", AsyncMock(return_value=True))
        monkeypatch.setattr(c, "_upload_single", AsyncMock(return_value=True))
        await c.async_start_moon_mode({"pixel_size": 64})
        seen = []
        c.async_add_listener(lambda: seen.append(select.current_option))
        assert await c.async_show_message({"message": "Hi", "duration": 0, "pixel_size": 64})
        # Moon comes back when the message ends, and listeners were told so
        assert select.current_option == "Moon phase"
        assert seen[-1] == "Moon phase"
        seen.clear()
        await c.async_stop_message_mode()  # cancelled, e.g. by show_color
        assert seen == ["None"]
        await c.async_stop_message_mode()
        assert seen == ["None"]  # nothing to announce the second time
    finally:
        await c.async_shutdown()


@pytest.mark.asyncio
async def test_missing_gif_path_is_not_reported_as_running(tmp_path):
    c, select = make(tmp_path, {"gif_path": str(tmp_path / "missing")})
    try:
        with pytest.raises(HomeAssistantError, match="Path does not exist"):
            await select.async_select_option("GIF carousel")
        assert select.current_option == "None"
    finally:
        await c.async_shutdown()


@pytest.mark.asyncio
async def test_failed_gif_stop_can_be_retried(tmp_path, monkeypatch):
    c, select = make(tmp_path)
    try:
        c._gif_cfg = {"path": "/media/gifs", "rotation_interval": 5}
        reset = AsyncMock(side_effect=[HomeAssistantError("Bluetooth write failed"), False, True])
        monkeypatch.setattr(c, "_device_call", reset)
        with pytest.raises(HomeAssistantError, match="Bluetooth write failed"):
            await select.async_select_option("None")
        assert select.current_option == "GIF carousel"
        with pytest.raises(HomeAssistantError, match="Could not stop"):
            await select.async_select_option("None")
        assert select.current_option == "GIF carousel"
        await select.async_select_option("None")
        assert select.current_option == "None"
        assert reset.await_count == 3
    finally:
        await c.async_shutdown()


@pytest.mark.asyncio
async def test_options_form_offers_dashboard_fields_and_keeps_saved_values(tmp_path):
    from custom_components.idotmatrix.config_flow import OptionsFlowHandler

    flow = OptionsFlowHandler()
    flow.hass = HomeAssistant(str(tmp_path))
    entry = SimpleNamespace(options={"co2_entity": "sensor.office_co2", "gif_interval": 30})
    type(flow).config_entry = property(lambda self: entry)
    try:
        form = await flow.async_step_init()
        fields = {str(key): key for key in form["data_schema"].schema}
        assert {"weather_entity", "co2_entity", "power_entity", "heat_entity",
                "cool_entity", "price_entity", "gif_path", "gif_interval"} <= set(fields)
        assert fields["co2_entity"].description == {"suggested_value": "sensor.office_co2"}
        assert fields["gif_interval"].default() == 30
        assert form["data_schema"]({"display_mode": "design"}) == {"display_mode": "design", "gif_interval": 30}
        saved = await flow.async_step_init({"display_mode": "design", "gif_interval": 10})
        assert saved["data"] == {"display_mode": "design", "gif_interval": 10}
    finally:
        del type(flow).config_entry
        await flow.hass.async_stop(force=True)
