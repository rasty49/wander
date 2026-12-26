"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { longDay } from "@/lib/format";
import { savedAdventures, type SavedEntry } from "@/lib/memory";

export default function Saved() {
  const [entries, setEntries] = useState<SavedEntry[] | null>(null);
  useEffect(() => setEntries(savedAdventures()), []);
  return (
    <main className="plain">
      <h1>Saved days</h1>
      {entries?.length === 0 && <p>Nothing saved in this browser yet. <Link href="/">Plan a day</Link> and save it to find it here.</p>}
      <ul className="entries">
        {entries?.map((entry) => <li key={entry.id}><Link href={`/adventure/${entry.id}`}>{entry.name}</Link><span>{longDay(entry.day)}</span></li>)}
      </ul>
    </main>
  );
}
