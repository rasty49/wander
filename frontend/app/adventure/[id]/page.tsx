"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { use, useEffect, useState } from "react";
import { TripView } from "@/components/TripView";
import { api } from "@/lib/api";
import { euros, longDay } from "@/lib/format";
import { forgetAdventure } from "@/lib/memory";
import type { Adventure } from "@/lib/types";

const message = (error: unknown) => (error instanceof Error ? error.message : "Something went wrong.");

export default function AdventurePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const [adventure, setAdventure] = useState<Adventure | null>(null);
  const [missing, setMissing] = useState("");
  const [problem, setProblem] = useState("");
  const [sure, setSure] = useState(false);
  useEffect(() => { api.adventure(id).then(setAdventure, (error) => setMissing(message(error))); }, [id]);

  if (missing) return <main className="plain"><h1>This day can&apos;t be opened</h1><p className="problem">{missing}</p></main>;
  if (!adventure) return <main className="plain"><p role="status">Opening…</p></main>;

  /** A failed click must not take the plan off the screen. */
  async function act(task: () => Promise<void>) {
    setProblem("");
    try { await task(); } catch (error) { setProblem(message(error)); }
  }
  const complete = () => act(async () => setAdventure(await api.complete(id)));
  const remove = () => act(async () => { await api.remove(id); forgetAdventure(id); router.push("/saved"); });

  const actions = (
    <div className="save">
      {adventure.completed_at
        ? <p className="stamp">Done</p>
        : <button className="primary" type="button" onClick={complete}>We did it</button>}
      <button className="back" type="button" onClick={sure ? remove : () => setSure(true)}>{sure ? "Really delete it? This can't be undone" : "Delete this day"}</button>
      {problem && <p className="problem" role="alert">{problem}</p>}
    </div>
  );
  if (adventure.trip && adventure.request) {
    return (
      <TripView trip={adventure.trip} request={adventure.request}>
        <p>This is the plan as it was saved. Check the connections again before you leave.</p>
        {actions}
      </TripView>
    );
  }
  const { memory } = adventure;
  return (
    <main className="plain">
      <p className="kind">{longDay(adventure.day)}, {memory.city}</p>
      <h1>{memory.name}</h1>
      <ul className="reasons">{memory.visits.map((visit) => <li key={visit}>{visit}</li>)}</ul>
      <p>{memory.admissions_cents ? `${euros(memory.admissions_cents)} for admissions.` : "Admission was free."} The connections of this day are deleted, because it is over.</p>
      {actions}
      <p><Link href="/">Plan another day</Link></p>
    </main>
  );
}
