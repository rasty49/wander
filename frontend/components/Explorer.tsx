"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { IdeaCard } from "@/components/IdeaCard";
import { JourneyMap, type Pin } from "@/components/JourneyMap";
import { SaveTrip } from "@/components/SaveTrip";
import { Ticket } from "@/components/Ticket";
import { TripForm } from "@/components/TripForm";
import { TripView } from "@/components/TripView";
import { api } from "@/lib/api";
import { longDay, nextSaturday } from "@/lib/format";
import type { Destination, Idea, Trip, TripRequest } from "@/lib/types";

const START: Omit<TripRequest, "day"> = {
  origin: { stop_id: "de:05911:5194", name: "Bochum Hbf", lat: 51.4787, lon: 7.2232 },
  depart: "08:00", return_by: "21:00", budget_cents: 2500,
  ticket: "deutschlandticket", student: true, interests: ["history", "art"], activity: "normal",
};

/** Ideas shown at first. The list is ranked, so the best come first. */
const FIRST = 12;

type View =
  | { name: "ideas" }
  | { name: "ticket"; idea: Idea }
  | { name: "trip"; trip: Trip; request: TripRequest; from: "ideas" | "ticket"; idea?: Idea };

export function Explorer() {
  const [request, setRequest] = useState<TripRequest>(() => ({ ...START, day: nextSaturday() }));
  const [places, setPlaces] = useState<Destination[]>([]);
  const [result, setResult] = useState<{ ideas: Idea[]; considered: number; day: string } | null>(null);
  const [view, setView] = useState<View>({ name: "ideas" });
  const [busy, setBusy] = useState<"ideas" | "surprise" | "trip" | null>(null);
  const [planning, setPlanning] = useState("");
  const [problem, setProblem] = useState("");
  const [active, setActive] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const seen = useRef<string[]>([]);
  const results = useRef<HTMLHeadingElement>(null);

  useEffect(() => { api.destinations().then(setPlaces, () => undefined); }, []);

  async function run(kind: "ideas" | "surprise" | "trip", task: () => Promise<void>) {
    setBusy(kind);
    setProblem("");
    try {
      await task();
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(null);
    }
  }

  function change(next: TripRequest) {
    setRequest(next);
    setResult(null); // Old ideas would not fit the new wishes.
    seen.current = [];
  }

  const showIdeas = () => run("ideas", async () => {
    const found = await api.ideas(request);
    setResult({ ...found, day: request.day });
    setAll(false);
    requestAnimationFrame(() => results.current?.scrollIntoView({ block: "start", behavior: "smooth" }));
  });

  const surprise = () => run("surprise", async () => {
    const idea = await api.surprise(request, seen.current);
    seen.current = [...seen.current, idea.destination.id];
    setView({ name: "ticket", idea });
    window.scrollTo({ top: 0 });
  });

  const plan = (idea: Idea, from: "ideas" | "ticket") => {
    setPlanning(idea.destination.name);
    return run("trip", async () => {
      const trip = await api.trip(request, idea.destination.id);
      setView({ name: "trip", trip, request, from, idea });
    });
  };

  const shown = useMemo(() => (result ? (all ? result.ideas : result.ideas.slice(0, FIRST)) : []), [result, all]);

  const pins = useMemo<Pin[]>(() => {
    const home: Pin = { id: "home", kind: "home", label: "", name: request.origin.name, lat: request.origin.lat, lon: request.origin.lon };
    const marked = result
      ? shown.map((idea, index) => ({ place: idea.destination, label: String(index + 1) }))
      : places.map((place) => ({ place, label: "" }));
    return [home, ...marked.map(({ place, label }) => ({ id: place.id, kind: "idea" as const, label, name: place.name, lat: place.lat, lon: place.lon }))];
  }, [places, result, shown, request.origin]);

  const pick = useCallback((id: string) => {
    setActive(id);
    document.getElementById(`idea-${id}`)?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, []);

  const status = (
    <div role="status" className="status">
      {busy === "trip" && <p className="working">Looking up trains and buses for {planning}, there and back…</p>}
      {problem && <p className="problem">{problem}</p>}
    </div>
  );

  if (view.name === "trip") {
    const { trip, idea, from } = view;
    return (
      <TripView
        trip={trip} request={view.request}
        back={<button className="back" type="button" onClick={() => setView(from === "ticket" && idea ? { name: "ticket", idea } : { name: "ideas" })}>{from === "ticket" ? "Back to the ticket" : "Back to all ideas"}</button>}
      >
        <SaveTrip trip={trip} request={view.request} />
      </TripView>
    );
  }
  if (view.name === "ticket") {
    return (
      <main className="ticket-page">
        <Ticket key={view.idea.destination.id} idea={view.idea} request={request} busy={busy !== null} onPlan={() => plan(view.idea, "ticket")} onAnother={surprise} onClose={() => { setProblem(""); setView({ name: "ideas" }); }} />
        {status}
      </main>
    );
  }
  return (
    <main className="explore">
      <div className="column">
        <h1>One free day.<br />Where will the train take you?</h1>
        <TripForm value={request} busy={busy === "trip" ? "ideas" : busy} onChange={change} onIdeas={showIdeas} onSurprise={surprise} />
        {status}
        {result && (
          <section className="results" aria-label="Ideas">
            <h2 ref={results}>{result.ideas.length === 0 ? "No place fits this day" : `${result.ideas.length} ${result.ideas.length === 1 ? "idea" : "ideas"} for ${longDay(result.day)}`}</h2>
            <p>
              {result.ideas.length === 0
                ? "Try more time, a bigger budget or other interests."
                : `Chosen from ${result.considered} places by opening times, budget, weather and distance. Connections are looked up when you pick one.`}
            </p>
            <ol>{shown.map((idea) => <IdeaCard key={idea.destination.id} idea={idea} active={active === idea.destination.id} onHover={setActive} onChoose={() => plan(idea, "ideas")} />)}</ol>
            {shown.length < result.ideas.length && <button className="secondary more" type="button" onClick={() => setAll(true)}>Show all {result.ideas.length} ideas</button>}
          </section>
        )}
      </div>
      <div className="map-column"><JourneyMap pins={pins} active={active} onPick={pick} /></div>
    </main>
  );
}
