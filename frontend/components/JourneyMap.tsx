"use client";
import "maplibre-gl/dist/maplibre-gl.css";
import type { Map as LibreMap, Marker } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import { modeGroup } from "@/lib/format";
import type { Trip } from "@/lib/types";

export interface Pin { id: string; lat: number; lon: number; label: string; name: string; kind: "idea" | "home" | "stop" }

const STYLE = "https://tiles.openfreemap.org/styles/positron";
export const MODE_COLOURS: Record<string, string> = {
  rail: "#ff4b2b", suburban: "#0b8f63", metro: "#2c5fe5", bus: "#8a3ffc", other: "#5a6b66", walk: "#12241f",
};

/** Places as pins and, for a planned trip, the ride drawn from stop to stop. */
export function JourneyMap({ pins, trip, active, onPick }: {
  pins: Pin[]; trip?: Trip; active?: string | null; onPick?: (id: string) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<LibreMap | null>(null);
  const markers = useRef(new Map<string, Marker>());
  const pick = useRef(onPick);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => { pick.current = onPick; }, [onPick]);

  useEffect(() => {
    let gone = false;
    let loaded = false;
    void import("maplibre-gl").then(({ default: maplibre }) => {
      if (gone || !box.current) return;
      try {
        const created = new maplibre.Map({
          container: box.current, style: STYLE, center: [7.22, 51.35], zoom: 7.6,
          cooperativeGestures: window.matchMedia("(pointer: coarse)").matches,
          attributionControl: { compact: false },
        });
        created.addControl(new maplibre.NavigationControl({ showCompass: false }), "top-right");
        created.on("load", () => { loaded = true; setReady(true); });
        created.on("error", () => { if (!loaded) setFailed(true); }); // No network.
        map.current = created;
      } catch {
        setFailed(true); // No WebGL. Everything on the map is also in the text.
      }
    }, () => setFailed(true));
    return () => { gone = true; map.current?.remove(); map.current = null; };
  }, []);

  useEffect(() => {
    const target = map.current;
    if (!ready || !target) return;
    let gone = false;
    void import("maplibre-gl").then(({ default: maplibre }) => {
      if (gone) return;
      markers.current.forEach((marker) => marker.remove());
      markers.current.clear();
      const bounds = new maplibre.LngLatBounds();
      for (const pin of pins) {
        const element = document.createElement(pin.kind === "idea" ? "button" : "div");
        element.className = `pin pin-${pin.kind}`;
        element.textContent = pin.label;
        element.title = pin.name;
        if (pin.kind === "idea") {
          element.setAttribute("aria-label", `Go to ${pin.name}`);
          element.addEventListener("click", () => pick.current?.(pin.id));
        }
        markers.current.set(pin.id, new maplibre.Marker({ element }).setLngLat([pin.lon, pin.lat]).addTo(target));
        bounds.extend([pin.lon, pin.lat]);
      }
      const lines = trip ? routes(trip) : [];
      lines.forEach((line) => line.geometry.coordinates.forEach((point) => bounds.extend(point as [number, number])));
      draw(target, lines);
      if (!bounds.isEmpty()) {
        const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        target.fitBounds(bounds, { padding: 48, maxZoom: 14, duration: still ? 0 : 900 });
      }
    });
    return () => { gone = true; };
  }, [pins, trip, ready]);

  useEffect(() => {
    markers.current.forEach((marker, id) => marker.getElement().toggleAttribute("data-active", id === active));
  }, [active, pins, ready]);

  return (
    <div className="map">
      <div ref={box} className="map-box" role="region" aria-label="Map" />
      {failed && <p className="map-note">The map can&apos;t be shown here. All details are in the text.</p>}
    </div>
  );
}

type Line = GeoJSON.Feature<GeoJSON.LineString, { colour: string; walk: boolean }>;

function routes(trip: Trip): Line[] {
  const line = (points: number[][], group: string): Line => ({
    type: "Feature",
    properties: { colour: MODE_COLOURS[group] ?? "#5a6b66", walk: group === "walk" },
    geometry: { type: "LineString", coordinates: points.map(([lat, lon]) => [lon!, lat!]) },
  });
  const rides = [...trip.outbound.legs, ...trip.homebound.legs]
    .filter((leg) => (leg.path ?? []).length > 1)
    .map((leg) => line(leg.path as number[][], modeGroup(leg)));
  const start = [trip.destination.lat, trip.destination.lon];
  const walk = [start, ...trip.stays.map(({ attraction }) => [attraction.lat, attraction.lon]), start];
  return [...rides, line(walk, "walk")];
}

function draw(map: LibreMap, features: Line[]) {
  const data: GeoJSON.FeatureCollection = { type: "FeatureCollection", features };
  const source = map.getSource("route");
  if (source && "setData" in source) {
    (source as { setData: (value: GeoJSON.FeatureCollection) => void }).setData(data);
    return;
  }
  map.addSource("route", { type: "geojson", data });
  const layout = { "line-cap": "round", "line-join": "round" } as const;
  map.addLayer({ id: "route-edge", type: "line", source: "route", filter: ["!", ["get", "walk"]], layout, paint: { "line-color": "#ffffff", "line-width": 9 } });
  map.addLayer({ id: "route-ride", type: "line", source: "route", filter: ["!", ["get", "walk"]], layout, paint: { "line-color": ["get", "colour"], "line-width": 5 } });
  map.addLayer({ id: "route-walk", type: "line", source: "route", filter: ["get", "walk"], layout, paint: { "line-color": ["get", "colour"], "line-width": 3, "line-dasharray": [0.5, 2] } });
}
