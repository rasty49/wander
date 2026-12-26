import type { Weather } from "@/lib/types";

export function weatherText(weather: Weather) {
  if (!weather.available) return "No forecast yet";
  const rain = weather.rain_probability == null ? "" : `, ${weather.rain_probability}\u00a0% rain risk`;
  return `${weather.label}, ${Math.round(weather.temperature_max ?? 0)}\u00a0°C${rain}`;
}
