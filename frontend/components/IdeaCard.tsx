import { Scene } from "@/components/Scene";
import { weatherText } from "@/components/WeatherNote";
import { CATEGORIES, duration } from "@/lib/format";
import type { ReactNode } from "react";
import type { Idea } from "@/lib/types";

export function IdeaCard({ idea, active, busy, onHover, onChoose, children }: {
  idea: Idea; active: boolean; busy: boolean; onHover: (id: string | null) => void; onChoose: () => void;
  children?: ReactNode;
}) {
  const { destination } = idea;
  return (
    <li className="idea" data-active={active} id={`idea-${destination.id}`} onPointerEnter={() => onHover(destination.id)} onPointerLeave={() => onHover(null)}>
      <Scene category={destination.category} seed={destination.id} className="scene" />
      <div className="idea-text">
        <p className="kind">{CATEGORIES[destination.category]} in {destination.city}</p>
        <h3>{destination.name}</h3>
        <p className="tagline">{destination.tagline}</p>
        <ul className="reasons">
          {idea.reasons.slice(0, 3).map((reason) => <li key={reason}>{reason}</li>)}
        </ul>
        {idea.cautions.length > 0 && (
          <details>
            <summary>{idea.cautions.length === 1 ? "1 thing to know" : `${idea.cautions.length} things to know`}</summary>
            <ul>{idea.cautions.map((text) => <li key={text}>{text}</li>)}</ul>
          </details>
        )}
        <div className="idea-foot">
          <p>Roughly {duration(idea.travel_minutes_estimate)} each way<br />{weatherText(idea.weather)}</p>
          <button className="primary small" type="button" disabled={busy} onClick={onChoose} onFocus={() => onHover(destination.id)}>
            Plan this day<span className="hidden"> in {destination.name}</span>
          </button>
        </div>
        {children}
      </div>
    </li>
  );
}
