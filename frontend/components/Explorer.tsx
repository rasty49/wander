"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { IdeaCard } from "@/components/IdeaCard";
import { JourneyMap, type Pin } from "@/components/JourneyMap";
import { Progress } from "@/components/Progress";
import { SaveTrip } from "@/components/SaveTrip";
import { Ticket } from "@/components/Ticket";
import { TripForm } from "@/components/TripForm";
import { TripView } from "@/components/TripView";
import { api } from "@/lib/api";
import { longDay, nextSaturday } from "@/lib/format";
import type { Destination, Idea, PlannedTrip, TripRequest } from "@/lib/types";

const START: Omit<TripRequest, "day"> = {
  origin: { stop_id: "de:05911:5194", name: "Bochum Hbf", lat: 51.4787, lon: 7.2232 },
  depart: "08:00", return_by: "21:00", budget_cents: 2500,
  ticket: "deutschlandticket", student: true, interests: ["history", "art"], activity: "normal",
};

/** Ideas shown at first. The list is ranked, so the best come first. */
const FIRST = 12;

/** Ideas and tickets keep the request they answer. The form may have changed since. */
type View =
  | { name: "ideas" }
  | { name: "ticket"; idea: Idea; request: TripRequest }
  | { name: "trip"; planned: PlannedTrip; request: TripRequest };

interface Busy { kind: "ideas" | "surprise" | "trip"; place?: string }

export function Explorer() {
  const [request, setRequest] = useState<TripRequest>(() => ({ ...START, day: nextSaturday() }));
  const [places, setPlaces] = useState<Destination[]>([]);
  const [result, setResult] = useState<{ ideas: Idea[]; considered: number; request: TripRequest } | null>(null);
  const [views, setViews] = useState<View[]>([{ name: "ideas" }]);
  const [busy, setBusy] = useState<Busy | null>(null);
  const [problem, setProblem] = useState<{ text: string; place?: string } | null>(null);
  const [active, setActive] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const seen = useRef<string[]>([]);
  const running = useRef<AbortController | null>(null);
  const results = useRef<HTMLHeadingElement>(null);
  const view = views[views.length - 1]!;

  useEffect(() => { api.destinations().then(setPlaces, () => undefined); }, []);

  const cancel = useCallback(() => {
    running.current?.abort();
    running.current = null;
    setBusy(null);
    setProblem(null);
  }, []);

  // The browser's back button leads from a trip to the ideas, not out of the app.
  useEffect(() => {
    const back = () => { cancel(); setViews((old) => (old.length > 1 ? old.slice(0, -1) : old)); };
    window.addEventListener("popstate", back);
    return () => window.removeEventListener("popstate", back);
  }, [cancel]);
  const goBack = () => window.history.back();
  function open(next: View) {
    window.history.pushState(null, "");
    setViews((old) => [...old, next]);
  }

  /** Runs one task at a time. A newer one cancels the older, so old answers never appear. */
  async function run(next: Busy, task: (signal: AbortSignal) => Promise<() => void>) {
    cancel();
    const control = new AbortController();
    running.current = control;
    setBusy(next);
    try {
      const show = await task(control.signal);
      if (!control.signal.aborted) show();
    } catch (error) {
      if (control.signal.aborted) return;
      const text = error instanceof Error ? error.message : "Something went wrong. Please try again.";
      setProblem({ text, place: next.place });
    } finally {
      if (running.current === control) { running.current = null; setBusy(null); }
    }
  }

  function change(next: TripRequest) {
    cancel();
    setRequest(next);
    setResult(null); // Old ideas would not fit the new wishes.
    seen.current = [];
  }

  const showIdeas = () => run({ kind: "ideas" }, async (signal) => {
    const found = await api.ideas(request, signal);
    return () => {
      setResult({ ...found, request });
      setAll(false);
      requestAnimationFrame(() => results.current?.scrollIntoView({ block: "start", behavior: "smooth" }));
    };
  });

  const surprise = () => run({ kind: "surprise" }, async (signal) => {
    const idea = await api.surprise(request, seen.current, signal);
    return () => {
      seen.current = [...seen.current, idea.destination.id];
      const ticket: View = { name: "ticket", idea, request };
      if (view.name === "ticket") setViews((old) => [...old.slice(0, -1), ticket]);
      else open(ticket);
      window.scrollTo({ top: 0 });
    };
  });

  const plan = (idea: Idea, wish: TripRequest) => {
    const place = idea.destination.id;
    return run({ kind: "trip", place }, async (signal) => {
      const planned = await api.trip(wish, place, signal);
      return () => open({ name: "trip", planned, request: wish });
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

  if (view.name === "trip") {
    const ticket = views[views.length - 2]?.name === "ticket";
    return (
      <TripView
        trip={view.planned.trip} request={view.request}
        back={<button className="back" type="button" onClick={goBack}>{ticket ? "Back to the ticket" : "Back to all ideas"}</button>}
      >
        <SaveTrip planned={view.planned} day={view.request.day} />
      </TripView>
    );
  }
  if (view.name === "ticket") {
    return (
      <main className="ticket-page">
        <Ticket
          key={view.idea.destination.id} idea={view.idea} request={view.request} busy={busy !== null}
          onPlan={() => plan(view.idea, view.request)} onAnother={surprise} onClose={goBack}
        >
          <Progress looking={busy?.kind === "trip"} problem={problem?.text} />
        </Ticket>
      </main>
    );
  }
  return (
    <main className="explore">
      <div className="column">
        <h1>One free day.<br />Where will the train take you?</h1>
        <TripForm value={request} busy={busy?.kind ?? null} onChange={change} onIdeas={showIdeas} onSurprise={surprise} />
        {!problem?.place && <Progress problem={problem?.text} />}
        {result && (
          <section className="results" aria-label="Ideas">
            <h2 ref={results}>{result.ideas.length === 0 ? "No place fits this day" : `${result.ideas.length} ${result.ideas.length === 1 ? "idea" : "ideas"} for ${longDay(result.request.day)}`}</h2>
            <p>
              {result.ideas.length === 0
                ? "Try more time, a bigger budget or other interests."
                : `Chosen from ${result.considered} places by opening times, budget, weather and distance. Connections are looked up when you pick one.`}
            </p>
            <ol>
              {shown.map((idea) => (
                <IdeaCard
                  key={idea.destination.id} idea={idea} active={active === idea.destination.id} busy={busy !== null}
                  onHover={setActive} onChoose={() => plan(idea, result.request)}
                >
                  <Progress
                    looking={busy?.place === idea.destination.id}
                    problem={problem?.place === idea.destination.id ? problem.text : undefined}
                  />
                </IdeaCard>
              ))}
            </ol>
            {shown.length < result.ideas.length && <button className="secondary more" type="button" onClick={() => setAll(true)}>Show all {result.ideas.length} ideas</button>}
          </section>
        )}
      </div>
      <div className="map-column"><JourneyMap pins={pins} active={active} onPick={pick} /></div>
    </main>
  );
}
