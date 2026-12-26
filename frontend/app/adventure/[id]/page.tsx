"use client";
import { use, useEffect, useState } from "react";
import { TripView } from "@/components/TripView";
import { api } from "@/lib/api";
import type { Adventure } from "@/lib/types";

export default function AdventurePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [adventure, setAdventure] = useState<Adventure | null>(null);
  const [problem, setProblem] = useState("");
  const show = (task: Promise<Adventure>) =>
    task.then(setAdventure, (error: Error) => setProblem(error.message));
  useEffect(() => { void show(api.adventure(id)); }, [id]);

  if (problem) return <main className="plain"><h1>This day can&apos;t be opened</h1><p className="problem">{problem}</p></main>;
  if (!adventure) return <main className="plain"><p role="status">Opening…</p></main>;
  return (
    <TripView trip={adventure.trip} request={adventure.request}>
      <div className="save">
        <p>This is the plan as it was saved. Check the connections again before you leave.</p>
        {adventure.completed_at
          ? <p className="stamp">Done</p>
          : <button className="primary" type="button" onClick={() => void show(api.complete(id))}>We did it</button>}
      </div>
    </TripView>
  );
}
