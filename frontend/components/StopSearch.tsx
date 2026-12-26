"use client";
import { useEffect, useId, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Origin } from "@/lib/types";

/** Searches stops as you type. Waits for a pause, so one search causes few requests. */
export function StopSearch({ value, onChange }: { value: Origin; onChange: (stop: Origin) => void }) {
  const [text, setText] = useState(value.name);
  const [found, setFound] = useState<Origin[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [note, setNote] = useState("");
  const id = useId();
  const typed = useRef(false);

  useEffect(() => {
    const query = text.trim();
    if (!typed.current || query.length < 3) return;
    const stop = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const stops = await api.stops(query, stop.signal);
        setFound(stops);
        setActive(0);
        setOpen(true);
        setNote(stops.length ? "" : "No stop with this name. Try the town as well.");
      } catch (error) {
        if (error instanceof ApiError) setNote(error.message);
      }
    }, 450);
    return () => {
      clearTimeout(timer);
      stop.abort();
    };
  }, [text]);

  function choose(stop: Origin | undefined) {
    if (!stop) return;
    typed.current = false;
    onChange(stop);
    setText(stop.name);
    setOpen(false);
    setNote("");
  }

  return (
    <div className="field search">
      <label htmlFor={id}>From</label>
      <input
        id={id} type="text" role="combobox" autoComplete="off" spellCheck={false} value={text}
        aria-expanded={open} aria-controls={`${id}-list`} aria-autocomplete="list"
        aria-activedescendant={open && found.length ? `${id}-${active}` : undefined}
        aria-describedby={`${id}-note`}
        // Old results would let Enter choose a stop that does not match the text.
        onChange={(event) => { typed.current = true; setText(event.target.value); setFound([]); setOpen(false); setNote(""); }}
        onFocus={(event) => event.target.select()}
        onBlur={() => { typed.current = false; setOpen(false); setText(value.name); }}
        onKeyDown={(event) => {
          if (!open) return;
          if (event.key === "ArrowDown") { event.preventDefault(); setActive((active + 1) % Math.max(1, found.length)); }
          if (event.key === "ArrowUp") { event.preventDefault(); setActive((active - 1 + found.length) % Math.max(1, found.length)); }
          if (event.key === "Enter") { event.preventDefault(); choose(found[active]); }
          if (event.key === "Escape") setOpen(false);
        }}
      />
      {open && found.length > 0 && (
        <ul id={`${id}-list`} role="listbox" className="suggestions">
          {found.map((stop, index) => (
            <li
              key={stop.stop_id} id={`${id}-${index}`} role="option" aria-selected={index === active}
              // Before blur, or the list would be gone when the click arrives.
              onPointerDown={(event) => { event.preventDefault(); choose(stop); }}
            >
              {stop.name}
            </li>
          ))}
        </ul>
      )}
      <p id={`${id}-note`} className="note" role="status">{note}</p>
    </div>
  );
}
