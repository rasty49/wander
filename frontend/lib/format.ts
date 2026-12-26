import type { Category, Interest, Leg } from "./types";

const clock = new Intl.DateTimeFormat("en-GB", {
  hour: "2-digit", minute: "2-digit", timeZone: "Europe/Berlin",
});

export const time = (moment: string) => clock.format(new Date(moment));

/** `day` is a calendar date without a time, so it must not shift with the time zone. */
export const longDay = (day: string) =>
  new Intl.DateTimeFormat("en-GB", {
    weekday: "long", day: "numeric", month: "long", timeZone: "UTC",
  }).format(new Date(`${day}T00:00:00Z`));

/** For a date or a moment, in German time: "26 December 2026". */
export const shortDay = (moment: string) =>
  new Intl.DateTimeFormat("en-GB", {
    day: "numeric", month: "long", year: "numeric", timeZone: "Europe/Berlin",
  }).format(new Date(moment));

export const weekday = (day: string) => longDay(day).split(" ")[0]?.replace(",", "") ?? "";

export function duration(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours === 0) return `${rest} min`;
  return rest === 0 ? `${hours} h` : `${hours} h ${rest} min`;
}

export const euros = (cents: number) =>
  cents % 100 === 0 ? `€${cents / 100}` : `€${(cents / 100).toFixed(2)}`;

/** The next Saturday in Germany. On a Saturday it is the one a week later. */
export function nextSaturday(now = new Date()): string {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Berlin" }).format(now);
  const date = new Date(`${today}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + ((6 - date.getUTCDay() + 7) % 7 || 7));
  return date.toISOString().slice(0, 10);
}

export const todayInGermany = (now = new Date()) =>
  new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Berlin" }).format(now);

export const CATEGORIES: Record<Category, string> = {
  castle: "Castle", old_town: "Old town", museum: "Museum", industry: "Industrial giant",
  nature: "Nature", lake: "Lake", culture: "Culture", unusual: "Unusual",
};

export const INTERESTS: Record<Interest, string> = {
  history: "History", art: "Art", science: "Science", architecture: "Architecture",
  industry: "Industry", nature: "Nature", hiking: "Hiking", water: "Water",
  views: "Views", unusual: "Something odd",
};

const MODES: Record<string, string> = {
  long_distance_rail: "rail", regional_rail: "rail", suburban_rail: "suburban", subway: "metro",
  tram: "metro", bus: "bus", rail_replacement: "bus", on_demand: "bus",
};

/** Colour group of a leg. The line name is always shown too, so colour is never the only cue. */
export const modeGroup = (leg: Pick<Leg, "kind" | "mode">) =>
  leg.kind === "walk" ? "walk" : (MODES[leg.mode ?? ""] ?? "other");
