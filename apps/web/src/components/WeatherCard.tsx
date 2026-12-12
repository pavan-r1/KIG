import { useState } from "react";
import { CloudSun, Droplets, RefreshCw } from "lucide-react";
import { apiRequest } from "../services/api";
import { useLanguage } from "../i18n";
import { useAuth } from "../context/useAuth";
import { getCurrentLocation } from "../services/location";
import "./WeatherCard.css";

type Weather = { timezone: string; fetched_at: string; source: string; cached: boolean; current: { temperature_2m: number; relative_humidity_2m: number; precipitation: number; rain: number; weather_code: number; wind_speed_10m: number }; hourly: { time: string[]; temperature_2m: number[]; relative_humidity_2m: number[]; precipitation_probability: number[]; precipitation: number[]; rain: number[]; wind_speed_10m: number[] }; daily: { time: string[]; precipitation_probability_max: number[]; temperature_2m_max: number[]; temperature_2m_min: number[]; precipitation_sum: number[]; rain_sum: number[]; wind_speed_10m_max: number[] } };
function describe(code: number) { if (code === 0) return "Clear"; if (code <= 3) return "Partly cloudy"; if (code <= 48) return "Fog"; if (code <= 67) return "Rain"; if (code <= 77) return "Snow"; if (code <= 82) return "Rain showers"; if (code >= 95) return "Thunderstorm"; return "Cloudy"; }

export default function WeatherCard() {
  const { language, t } = useLanguage();
  const { token } = useAuth();
  const [weather, setWeather] = useState<Weather | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [accuracy, setAccuracy] = useState<number | null>(null);
  const [locationCapturedAt, setLocationCapturedAt] = useState<string | null>(null);
  const load = async (useRegisteredLocation = false) => {
    if (!token) { setError("Sign in to view local weather."); return; }
    setLoading(true); setError("");
    try {
      if (useRegisteredLocation) { setAccuracy(null); setLocationCapturedAt(null); setWeather(await apiRequest<Weather>("/api/v1/weather/current", {}, token)); }
      else {
        const location = await getCurrentLocation();
        setAccuracy(location.accuracy);
        setLocationCapturedAt(new Date(location.timestamp).toISOString());
        setWeather(await apiRequest<Weather>(`/api/v1/weather/current?latitude=${location.latitude}&longitude=${location.longitude}`, {}, token));
      }
    } catch (e) { setError(e instanceof Error ? e.message : "Weather data is unavailable."); }
    finally { setLoading(false); }
  };
  const locale = `${language}-IN`;
  return <section className="fd-weather-card" id="local-weather"><div className="fd-weather-head"><div><small>KIG · OPEN-METEO</small><h2><CloudSun size={20} />{t("weather")}</h2></div><button type="button" onClick={() => void load(false)} disabled={loading}><RefreshCw size={16} />{loading ? t("loading") : weather ? "Refresh GPS weather" : "Use my location"}</button></div>
    {error && <p role="alert">{error} <button type="button" onClick={() => void load(true)} disabled={loading}>Use registered location</button></p>}
    {weather ? <><div className="fd-weather-current"><strong>{Math.round(weather.current.temperature_2m)}°C</strong><span>{describe(weather.current.weather_code)} · {weather.timezone.replaceAll("_", " ")}</span></div><div className="fd-weather-details"><span><Droplets size={16} />Humidity {weather.current.relative_humidity_2m}%</span><span>Precipitation {weather.current.precipitation} mm · rain {weather.current.rain} mm</span><span>Wind {weather.current.wind_speed_10m} km/h</span></div><div className="fd-weather-days">{weather.daily.time.slice(0, 3).map((day, index) => <span key={day}>{new Date(`${day}T12:00:00`).toLocaleDateString(locale, { weekday: "short" })} · {weather.daily.temperature_2m_min[index]}–{weather.daily.temperature_2m_max[index]}°C · {weather.daily.precipitation_probability_max[index]}% rain · {weather.daily.rain_sum[index]} mm · max wind {weather.daily.wind_speed_10m_max[index]} km/h</span>)}</div><div className="fd-weather-days">{weather.hourly.time.slice(0, 6).map((time, index) => <span key={time}>{new Date(time).toLocaleTimeString(locale, { hour: "numeric" })} · {weather.hourly.temperature_2m[index]}°C · {weather.hourly.precipitation_probability[index]}% rain · {weather.hourly.rain[index]} mm · {weather.hourly.wind_speed_10m[index]} km/h</span>)}</div><small>{accuracy === null ? "Registered profile location" : `GPS accuracy ±${Math.round(accuracy)} m · location fix ${locationCapturedAt ? new Date(locationCapturedAt).toLocaleTimeString(locale) : "unknown"}`} · Updated {new Date(weather.fetched_at).toLocaleTimeString(locale)}{weather.cached ? " · cached" : ""} · <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</a></small></> : !error && <p>Tap to request your location and view local conditions and rain outlook.</p>}
  </section>;
}
