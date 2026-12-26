"use client";
import { useEffect, useMemo, useRef, type ReactNode } from "react";
import { JourneyMap, MODE_COLOURS, type Pin } from "@/components/JourneyMap";
import { Scene } from "@/components/Scene";
import { weatherText } from "@/components/WeatherNote";
import { CATEGORIES, duration, euros, longDay, modeGroup, shortDay, time } from "@/lib/format";
import type { Leg, Ride, Trip, TripRequest } from "@/lib/types";

const RIDES = { covered: "covered", unknown: "not known", not_covered: "extra ticket" } as const;

/** One complete day: the way there, the visits and the way home, drawn as a transit line. */
export function TripView({ trip, request, back, children }: {
  trip: Trip; request: TripRequest; back?: ReactNode; children?: ReactNode;
}) {
  const { destination, costs, times } = trip;
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { window.scrollTo({ top: 0 }); heading.current?.focus({ preventScroll: true }); }, [trip]);
  const pins = useMemo<Pin[]>(() => [
    { id: "home", kind: "home", label: "", name: request.origin.name, lat: request.origin.lat, lon: request.origin.lon },
    ...trip.stays.map((stay, index) => ({
      id: stay.attraction.id, kind: "stop" as const, label: String(index + 1),
      name: stay.attraction.name, lat: stay.attraction.lat, lon: stay.attraction.lon,
    })),
  ], [trip, request]);
  const parts = [
    ["Travelling", times.travel_minutes, "travel"], ["Visiting", times.visiting_minutes, "visit"],
    ["Walking", times.walking_minutes, "walk"], ["Free", times.free_minutes, "free"],
  ] as const;

  return (
    <article className="trip">
      <header className="trip-head">
        <Scene category={destination.category} seed={destination.id} className="scene" />
        <div className="trip-title">
          {back}
          <p className="kind">{CATEGORIES[destination.category]} in {destination.city}, {longDay(request.day)}</p>
          <h1 ref={heading} tabIndex={-1}>{destination.name}</h1>
          <p className="lead">{destination.summary}</p>
        </div>
      </header>

      <dl className="facts">
        <div><dt>Leave</dt><dd>{time(trip.outbound.depart)}</dd></div>
        <div><dt>Home</dt><dd>{time(trip.homebound.arrive)}</dd></div>
        <div><dt>{costs.complete ? "Total cost" : "Known cost"}</dt><dd>{euros(costs.admissions_cents)}</dd></div>
        <div><dt>Travelling</dt><dd>{duration(times.travel_minutes)}</dd></div>
      </dl>

      <div className="trip-body">
        <section className="line" aria-label="Your day, step by step">
          <Rides ride={trip.outbound} title="The way there" to={destination.name} />
          {trip.stays.map((stay, index) => (
            <div key={stay.attraction.id}>
              {(stay.walk_minutes > 0 || stay.wait_minutes >= 10) && (
                <Gap>
                  {stay.walk_minutes > 0 && `About ${stay.walk_minutes} min on foot`}
                  {stay.walk_minutes > 0 && stay.wait_minutes >= 10 && ", then "}
                  {stay.wait_minutes >= 10 && `${duration(stay.wait_minutes)} free for coffee or a stroll`}
                </Gap>
              )}
              <div className="step visit">
                <time>{time(stay.start)}</time>
                <span className="node" aria-hidden="true">{index + 1}</span>
                <div className="visit-card">
                  <h3>{stay.attraction.name}</h3>
                  <p className="meta">Until {time(stay.end)}, {stay.cost_cents === 0 ? "free" : euros(stay.cost_cents)}</p>
                  <p>{stay.attraction.summary}</p>
                  <p className="why">{stay.why}</p>
                  <SourceLinks trip={trip} index={index} />
                </div>
              </div>
            </div>
          ))}
          <Gap>
            {trip.walk_back_minutes > 0 ? `About ${trip.walk_back_minutes} min back to the start, then head home` : "Head home"}
          </Gap>
          <Rides ride={trip.homebound} title="The way home" from={destination.name} />
        </section>

        <aside>
          <JourneyMap pins={pins} trip={trip} />
          <p className="small-print">Rides are drawn straight from stop to stop. Walking times are estimates.</p>
          {children}
          <section className="panel">
            <h2>Where the day goes</h2>
            <div className="daybar" aria-hidden="true">
              {parts.map(([name, minutes, key]) => minutes > 0 && <span key={name} className={`part-${key}`} style={{ flexGrow: minutes }} />)}
            </div>
            <ul className="legend">
              {parts.map(([name, minutes, key]) => <li key={name}><i className={`part-${key}`} />{name} <b>{duration(minutes)}</b></li>)}
            </ul>
          </section>
          <section className="panel">
            <h2>What it costs</h2>
            <table>
              <tbody>
                {trip.stays.map((stay) => <tr key={stay.attraction.id}><th scope="row">{stay.attraction.name}</th><td>{stay.cost_cents === 0 ? "free" : euros(stay.cost_cents)}</td></tr>)}
                <tr><th scope="row">Rides</th><td>{RIDES[costs.transport]}</td></tr>
                <tr className="sum"><th scope="row">Left of {euros(costs.budget_cents)}</th><td>{costs.complete ? "" : "up to "}{euros(costs.left_cents)}</td></tr>
              </tbody>
            </table>
            <p>{costs.transport_note}</p>
          </section>
          <section className="panel">
            <h2>Why this day works</h2>
            <ul className="reasons">{trip.reasons.map((text) => <li key={text}>{text}</li>)}</ul>
          </section>
          <section className="panel safety">
            <h2>If you want to stay longer</h2>
            <p>
              The latest connection we found leaves at <b>{time(trip.last_chance.depart)}</b> and is home at <b>{time(trip.last_chance.arrive)}</b>.
            </p>
          </section>
          <section className="panel">
            <h2>Good to know</h2>
            <ul>
              <li>{weatherText(trip.weather)}</li>
              {trip.warnings.map((text) => <li key={text}>{text}</li>)}
              {trip.left_out.map((text) => <li key={text}>Not in the plan: {text}</li>)}
            </ul>
          </section>
          <p className="small-print">
            Connections: {trip.outbound.source} Checked on {shortDay(trip.outbound.checked_at)} at {time(trip.outbound.checked_at)}. {trip.weather.source}.
          </p>
        </aside>
      </div>
    </article>
  );
}

function Gap({ children }: { children: ReactNode }) {
  return <div className="step gap"><span className="track" aria-hidden="true" /><p>{children}</p></div>;
}

function SourceLinks({ trip, index }: { trip: Trip; index: number }) {
  const { sources, confirmed } = trip.stays[index]!.attraction;
  const facts = sources.filter((source) => source.covers.some((topic) => topic === "opening" || topic === "price"));
  if (!facts.length) return null;
  const checked = facts.map((source) => source.checked).sort()[0]!;
  return (
    <p className="sources">
      {facts.map((source, i) => (
        <span key={source.url}>
          {i > 0 && ", "}
          <a href={source.url} target="_blank" rel="noreferrer">{source.covers.includes("opening") ? (source.covers.includes("price") ? "Opening times and prices" : "Opening times") : "Prices"}</a>
        </span>
      ))} from {shortDay(checked)}. {confirmed ? "Confirmed by a second reading." : <b>Read only once, so please check.</b>}
    </p>
  );
}

/** `from` and `to` replace the street address that the timetable reports for a point on the map. */
function Rides({ ride, title, from, to }: { ride: Ride; title: string; from?: string; to?: string }) {
  return (
    <div className="rides">
      <h2>{title} <span>{duration(Math.round((Date.parse(ride.arrive) - Date.parse(ride.depart)) / 60000))}{ride.transfers > 0 && `, ${ride.transfers === 1 ? "1 change" : `${ride.transfers} changes`}`}</span></h2>
      {ride.legs.map((leg, index) => <RideLeg key={index} leg={leg} start={index === 0 && from ? from : leg.start_name} end={index === ride.legs.length - 1 ? to ?? leg.end_name : null} />)}
    </div>
  );
}

function RideLeg({ leg, start, end }: { leg: Leg; start: string; end: string | null }) {
  const group = modeGroup(leg);
  const colour = MODE_COLOURS[group];
  const minutes = Math.round((Date.parse(leg.arrive) - Date.parse(leg.depart)) / 60000);
  return (
    <>
      <div className={`step ride ride-${group}`} style={{ "--line": colour } as React.CSSProperties}>
        <time>{time(leg.depart)}</time>
        <span className="track" aria-hidden="true" />
        <div>
          <p className="stop">{start}{leg.platform && <span className="platform"> platform {leg.platform}</span>}</p>
          <p className="service">
            {leg.kind === "walk" ? `Walk ${leg.distance_m ? `${leg.distance_m} m` : `${minutes} min`}` : (
              <><b className="badge">{leg.line}</b> {leg.direction && `towards ${leg.direction}, `}{duration(minutes)}
                {leg.live && (leg.delay_minutes ? <em className="late"> {leg.delay_minutes > 0 ? "+" : ""}{leg.delay_minutes} min</em> : <em> on time</em>)}</>
            )}
          </p>
        </div>
      </div>
      {end && (
        <div className="step end"><time>{time(leg.arrive)}</time><span className="track" aria-hidden="true" /><p className="stop">{end}</p></div>
      )}
    </>
  );
}
