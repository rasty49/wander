"use client";
import { StopSearch } from "@/components/StopSearch";
import { INTERESTS, euros, todayInGermany } from "@/lib/format";
import type { Interest, TripRequest } from "@/lib/types";

export function TripForm({ value, busy, onChange, onIdeas, onSurprise }: {
  value: TripRequest;
  busy: "ideas" | "surprise" | "trip" | null;
  onChange: (request: TripRequest) => void;
  onIdeas: () => void;
  onSurprise: () => void;
}) {
  const set = (part: Partial<TripRequest>) => onChange({ ...value, ...part });
  const chosen = new Set<Interest>(value.interests ?? []);
  const toggle = (interest: Interest) => {
    const next = new Set(chosen);
    if (!next.delete(interest)) next.add(interest);
    set({ interests: [...next] });
  };

  return (
    <form className="planner" onSubmit={(event) => { event.preventDefault(); onIdeas(); }}>
      <StopSearch value={value.origin} onChange={(origin) => set({ origin })} />
      <div className="row three">
        <div className="field">
          <label htmlFor="day">Day</label>
          <input id="day" type="date" required min={todayInGermany()} value={value.day} onChange={(e) => e.target.value && set({ day: e.target.value })} />
        </div>
        <div className="field">
          <label htmlFor="depart">Leave after</label>
          <input id="depart" type="time" required value={value.depart.slice(0, 5)} onChange={(e) => e.target.value && set({ depart: e.target.value })} />
        </div>
        <div className="field">
          <label htmlFor="return">Home by</label>
          <input id="return" type="time" required value={value.return_by.slice(0, 5)} onChange={(e) => e.target.value && set({ return_by: e.target.value })} />
        </div>
      </div>

      <div className="field budget">
        <label htmlFor="budget">Budget on top of your ticket</label>
        <output htmlFor="budget">{euros(value.budget_cents)}</output>
        <input id="budget" type="range" min="0" max="6000" step="100" value={value.budget_cents} onChange={(e) => set({ budget_cents: Number(e.target.value) })} />
      </div>

      <div className="row checks">
        <label className="check">
          <input type="checkbox" checked={value.ticket === "deutschlandticket"} onChange={(e) => set({ ticket: e.target.checked ? "deutschlandticket" : "none" })} />
          I have a Deutschlandticket
        </label>
        <label className="check">
          <input type="checkbox" checked={value.student ?? false} onChange={(e) => set({ student: e.target.checked })} />
          I&apos;m a student
        </label>
      </div>

      <fieldset>
        <legend>What are you in the mood for?</legend>
        <div className="chips">
          {(Object.keys(INTERESTS) as Interest[]).map((interest) => (
            <button key={interest} type="button" className="chip" aria-pressed={chosen.has(interest)} onClick={() => toggle(interest)}>
              {INTERESTS[interest]}
            </button>
          ))}
        </div>
      </fieldset>

      <fieldset>
        <legend>How much walking between places?</legend>
        <div className="segments">
          {([["easy", "A little"], ["normal", "Some"], ["active", "A lot"]] as const).map(([key, label]) => (
            <label key={key}>
              <input type="radio" name="activity" checked={(value.activity ?? "normal") === key} onChange={() => set({ activity: key })} />
              <span>{label}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <div className="actions">
        <button className="primary" type="submit" disabled={busy !== null}>{busy === "ideas" ? "Looking…" : "Show ideas"}</button>
        <button className="secondary" type="button" disabled={busy !== null} onClick={(event) => event.currentTarget.form?.reportValidity() && onSurprise()}>{busy === "surprise" ? "Sealing a ticket…" : "Surprise me"}</button>
      </div>
    </form>
  );
}
