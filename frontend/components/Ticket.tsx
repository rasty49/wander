"use client";
import { useEffect, useRef, useState } from "react";
import { Scene } from "@/components/Scene";
import { weatherText } from "@/components/WeatherNote";
import { CATEGORIES, duration, weekday } from "@/lib/format";
import type { Idea, TripRequest } from "@/lib/types";

const POINTS = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"];

function direction(from: { lat: number; lon: number }, to: { lat: number; lon: number }) {
  const x = (to.lon - from.lon) * Math.cos((from.lat * Math.PI) / 180);
  const degrees = (Math.atan2(x, to.lat - from.lat) * 180) / Math.PI;
  return POINTS[Math.round(((degrees + 360) % 360) / 45) % 8];
}

/** Surprise mode: a sealed ticket with true hints. Tearing it open reveals the place. */
export function Ticket({ idea, request, busy, onPlan, onAnother, onClose }: {
  idea: Idea; request: TripRequest; busy: boolean;
  onPlan: () => void; onAnother: () => void; onClose: () => void;
}) {
  const [open, setOpen] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const { destination } = idea;
  useEffect(() => heading.current?.focus({ preventScroll: true }), [open]);
  const stops = idea.options.filter((option) => option.state === "open" && option.cost_cents !== null).length;

  return (
    <section className="surprise" aria-label="Surprise adventure">
      <button className="back" type="button" onClick={onClose}>Back to planning</button>
      <div className="ticket" data-open={open}>
        <div className="ticket-inside" aria-hidden={!open}>
          <Scene category={destination.category} seed={destination.id} className="scene" />
          {open && (
            <div className="ticket-text">
              <p className="kind">{CATEGORIES[destination.category]} in {destination.city}</p>
              <h2 ref={heading} tabIndex={-1}>{destination.name}</h2>
              <p>{destination.summary}</p>
              <ul className="reasons">{idea.reasons.slice(0, 3).map((text) => <li key={text}>{text}</li>)}</ul>
              <div className="actions">
                <button className="primary" type="button" disabled={busy} onClick={onPlan}>Plan this day</button>
                <button className="secondary" type="button" disabled={busy} onClick={onAnother}>Another ticket</button>
              </div>
            </div>
          )}
        </div>
        {!open && (
          <div className="ticket-cover">
            <h2 ref={heading} tabIndex={-1}>A sealed {weekday(request.day)}</h2>
            <dl>
              <div><dt>Heading</dt><dd>{direction(request.origin, destination)}</dd></div>
              <div><dt>Travel, roughly</dt><dd>{duration(idea.travel_minutes_estimate)}</dd></div>
              <div><dt>Things to see</dt><dd>{stops}</dd></div>
              <div><dt>Weather</dt><dd>{weatherText(idea.weather)}</dd></div>
            </dl>
            <button className="tear" type="button" onClick={() => setOpen(true)}>Tear it open</button>
          </div>
        )}
      </div>
    </section>
  );
}
