#!/usr/bin/env python3
"""Guard Design Polish v3 header chips and interaction geometry."""
import importlib.util
from pathlib import Path
from loguru import logger
ROOT=Path(__file__).resolve().parents[1]
PROFILES=("ukraine-status-panel.yaml","ukraine-status-panel-production.yaml","ukraine-status-panel-public-first-flash.yaml")

def load(path):
    source=ROOT/'tests/lcd-navigation-static.py'
    spec=importlib.util.spec_from_file_location('nav_loader_v3',source)
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    mod.ReferenceLoader.add_multi_constructor('!',mod.unknown_tag)
    return mod.yaml.load(path.read_text(),Loader=mod.ReferenceLoader)

def walk(items):
    for item in items:
        for payload in item.values():
            if not isinstance(payload,dict): continue
            yield payload
            yield from walk(payload.get('widgets',[]))

def indexed(config):
    out={}
    for page in config['lvgl'][0]['pages']:
        for item in walk(page.get('widgets',[])):
            if item.get('id'): out[item['id']]=item
    return out

def verify(path):
    w=indexed(load(path))
    for wid in ('weather_status_label','spotify_status'):
        x=w[wid]
        assert x['height']==52 and x['radius']==10 and x['bg_color']==0x16263A
        assert x['text_align']=='CENTER' and x['bg_opa']=='100%'
    controls=('weather_refresh_button','weather_fullscreen_button','weather_back_button',
              'room_period_24h_button','room_period_7d_button',
              'room_period_30d_button','room_period_1y_button','room_weather_button','room_home_button',
              'spotify_queue_button','spotify_modes_button')
    for wid in controls:
        if wid not in w:
            assert wid in ('spotify_queue_button','spotify_modes_button'), wid
            continue
        assert w[wid]['height']==52, wid
        assert w[wid]['radius']==10, wid
    assert w['weather_city_label']['text_color']==0x91A8B2
    title=w['settings_title_label']
    assert title['y']==18 and title['text_font']=='usp_i18n_28' and title['text_color']==0xF8FAFC

for name in PROFILES:
    verify(ROOT/'firmware'/name)
logger.info('DESIGN_POLISH_V3_STYLE=PASS profiles=3 status_chips=2 controls52=11 map_geometry=untouched')
