"""Live context only. Nothing here affects the simulation."""
import os

import requests
import streamlit as st

from engine.config import JUNCTIONS


def _get(url, **params):
    r = requests.get(url, params=params, timeout=5)
    r.raise_for_status()
    return r.json()


@st.cache_data(ttl=600, show_spinner=False)
def weather(name):
    lat, lon = JUNCTIONS[name]
    try:
        now = _get("https://api.open-meteo.com/v1/forecast", latitude=lat, longitude=lon,
                   current="temperature_2m,precipitation", timezone="Asia/Kolkata")["current"]
        return {"temperature": float(now["temperature_2m"]), "rain": float(now["precipitation"])}
    except (requests.RequestException, KeyError, TypeError, ValueError):
        return None


@st.cache_data(ttl=600, show_spinner=False)
def air_quality(name):
    lat, lon = JUNCTIONS[name]
    try:
        now = _get("https://air-quality-api.open-meteo.com/v1/air-quality", latitude=lat, longitude=lon,
                   current="pm2_5,pm10", timezone="Asia/Kolkata")["current"]
        return {"pm2_5": float(now["pm2_5"]), "pm10": float(now["pm10"])}
    except (requests.RequestException, KeyError, TypeError, ValueError):
        return None


@st.cache_data(ttl=600, show_spinner=False)
def road_speed(name):
    key = os.environ.get("TOMTOM_API_KEY")
    if not key:
        return None
    lat, lon = JUNCTIONS[name]
    try:
        d = _get("https://api.tomtom.com/traffic/services/4/flowSegmentData/absolute/10/json",
                 point=f"{lat},{lon}", key=key)["flowSegmentData"]
        return {"current": float(d["currentSpeed"]), "free": float(d["freeFlowSpeed"])}
    except (requests.RequestException, KeyError, TypeError, ValueError):
        return None
