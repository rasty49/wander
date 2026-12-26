"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { rememberAdventure } from "@/lib/memory";
import type { PlannedTrip } from "@/lib/types";

/** Only offered if the server has a database. */
export function SaveTrip({ planned, day }: { planned: PlannedTrip; day: string }) {
  const [possible, setPossible] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  useEffect(() => { api.health().then((health) => setPossible(health.saving), () => undefined); }, []);
  if (!possible) return null;
  if (saved) return <p className="saved">Saved. <Link href={`/adventure/${saved}`}>Open the page of this day</Link>, for example to share it.</p>;

  async function save() {
    setBusy(true);
    setProblem("");
    try {
      const adventure = await api.save(planned.plan_id);
      rememberAdventure({ id: adventure.id, name: planned.trip.destination.name, day });
      setSaved(adventure.id);
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "Saving did not work.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="save">
      <button className="primary" type="button" disabled={busy} onClick={save}>Save this day</button>
      <p className="note">Anyone with the link can open it, including your start. Start and connections are deleted after the day.</p>
      {problem && <p className="problem" role="alert">{problem}</p>}
    </div>
  );
}
