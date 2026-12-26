"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { rememberAdventure } from "@/lib/memory";
import type { Trip, TripRequest } from "@/lib/types";

/** Only offered if the server has a database. */
export function SaveTrip({ trip, request }: { trip: Trip; request: TripRequest }) {
  const [possible, setPossible] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  useEffect(() => { api.health().then((health) => setPossible(health.saving), () => undefined); }, []);
  if (!possible) return null;
  if (saved) return <p className="saved">Saved. <Link href={`/adventure/${saved}`}>Open the page of this day</Link>, for example to share it.</p>;
  return (
    <div className="save">
      <button
        className="primary" type="button" disabled={busy}
        onClick={async () => {
          setBusy(true);
          setProblem("");
          try {
            const adventure = await api.save(request, trip);
            rememberAdventure({ id: adventure.id, name: trip.destination.name, day: request.day });
            setSaved(adventure.id);
          } catch (error) {
            setProblem(error instanceof Error ? error.message : "Saving did not work.");
          } finally {
            setBusy(false);
          }
        }}
      >
        Save this day
      </button>
      {problem && <p className="problem" role="alert">{problem}</p>}
    </div>
  );
}
