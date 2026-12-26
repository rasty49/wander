// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Suspense } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import AdventurePage from "@/app/adventure/[id]/page";
import { Explorer } from "@/components/Explorer";
import { StopSearch } from "@/components/StopSearch";
import { TripView } from "@/components/TripView";
import type { Idea, Origin, Trip, TripRequest } from "@/lib/types";

vi.mock("@/components/JourneyMap", () => ({ JourneyMap: () => null, MODE_COLOURS: {} }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

// SYNTHETIC: invented places and connections.
const weather = { available: false, label: "", source: "none", wet: false };
const place = (id: string, name: string) => ({
  id, name, city: "Testtown", category: "castle", lat: 51.5, lon: 7.1, tagline: `${name} for tests`, summary: "Invented.", attractions: [],
});
const idea = (id: string, name: string) =>
  ({ destination: place(id, name), score: 50, reasons: ["Open"], cautions: [], travel_minutes_estimate: 40, distance_km: 9, weather, options: [], things_to_do: 1 }) as unknown as Idea;
const ride = {
  legs: [], depart: "2027-01-09T09:00:00+01:00", arrive: "2027-01-09T09:40:00+01:00", transfers: 0, ticket: "eligible",
  ticket_reason: "", source: "Invented.", checked_at: "2026-12-26T20:00:00+01:00",
};
const trip = (id: string, name: string, transport = "covered") =>
  ({
    destination: place(id, name), outbound: ride, stays: [], walk_back_minutes: 0, homebound: ride, last_chance: ride,
    costs: { transport, transport_note: "", admissions_cents: 0, budget_cents: 2500, left_cents: 2500, complete: true },
    times: { travel_minutes: 80, visiting_minutes: 60, walking_minutes: 0, free_minutes: 0, total_minutes: 140 },
    weather, reasons: [], warnings: [], left_out: [], proven_best: true,
  }) as unknown as Trip;

type Handler = (body: { request?: TripRequest; day?: string; destination_id?: string }) => unknown;
/** A fake server. A handler may return a promise, so that a test decides when it answers. */
function server(handlers: Record<string, Handler>) {
  const calls: { path: string; body: ReturnType<typeof JSON.parse> }[] = [];
  vi.stubGlobal("fetch", (url: string, options: RequestInit = {}) => {
    const path = url.replace("/api", "").split("?")[0]!;
    const body = options.body ? JSON.parse(options.body as string) : undefined;
    calls.push({ path, body });
    const answer = Promise.resolve().then(() => (handlers[path] ?? (() => []))(body));
    const aborted = new Promise((_, reject) => options.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError"))));
    return Promise.race([answer, aborted]).then((data) =>
      data instanceof Response ? data : new Response(JSON.stringify(data), { status: 200 }));
  });
  return calls;
}
function later<T>() {
  let give!: (value: T) => void;
  const promise = new Promise<T>((resolve) => { give = resolve; });
  return { promise, give };
}
const problem = (status: number, detail: string) => new Response(JSON.stringify({ detail }), { status });

beforeEach(() => { window.scrollTo = vi.fn(); Element.prototype.scrollIntoView = vi.fn(); });
afterEach(cleanup);

it("never shows ideas for wishes that have changed", async () => {
  const slow = later<unknown>();
  server({ "/ideas": () => slow.promise });
  render(<Explorer />);
  await userEvent.click(screen.getByRole("button", { name: "Show ideas" }));
  fireEvent.change(screen.getByLabelText("Day"), { target: { value: "2027-07-17" } });
  await act(async () => slow.give({ ideas: [idea("castle", "Castle")], considered: 1 }));
  expect(screen.queryByText("Castle")).toBeNull();
  expect(screen.getByRole("button", { name: "Show ideas" })).toHaveProperty("disabled", false);
});

it("plans one place at a time and says so in its card", async () => {
  const slow = later<unknown>();
  const calls = server({
    "/ideas": () => ({ ideas: [idea("castle", "Castle"), idea("lake", "Lake")], considered: 2 }),
    "/trips": () => slow.promise,
  });
  render(<Explorer />);
  await userEvent.click(screen.getByRole("button", { name: "Show ideas" }));
  const wish = calls.find((call) => call.path === "/ideas")!.body;
  await userEvent.click(await screen.findByRole("button", { name: /day\s*in Castle/ }));
  await userEvent.click(screen.getByRole("button", { name: /day\s*in Lake/ }));

  const card = document.getElementById("idea-castle")!;
  expect(within(card).getByText(/Looking up trains/)).toBeTruthy();
  const trips = calls.filter((call) => call.path === "/trips");
  expect(trips).toHaveLength(1);
  expect(trips[0]!.body).toEqual({ request: wish, destination_id: "castle" });

  await act(async () => slow.give({ plan_id: "p", trip: trip("castle", "Castle") }));
  expect(await screen.findByRole("heading", { level: 1, name: "Castle" })).toBeTruthy();
  act(() => { window.dispatchEvent(new PopStateEvent("popstate")); }); // the browser's back button
  expect(await screen.findByText("2 ideas for", { exact: false })).toBeTruthy();
});

it("shows a problem in the card that was clicked", async () => {
  server({
    "/ideas": () => ({ ideas: [idea("castle", "Castle"), idea("lake", "Lake")], considered: 2 }),
    "/trips": () => problem(409, "No connection home."),
  });
  render(<Explorer />);
  await userEvent.click(screen.getByRole("button", { name: "Show ideas" }));
  await userEvent.click(await screen.findByRole("button", { name: /day\s*in Lake/ }));
  expect(await within(document.getElementById("idea-lake")!).findByText("No connection home.")).toBeTruthy();
  expect(screen.getAllByText("No connection home.")).toHaveLength(1);
});

it("does not seal a ticket for an invalid day", async () => {
  const calls = server({ "/surprise": () => idea("castle", "Castle") });
  render(<Explorer />);
  fireEvent.change(screen.getByLabelText("Day"), { target: { value: "2020-01-04" } });
  await userEvent.click(screen.getByRole("button", { name: "Surprise me" }));
  expect(calls.some((call) => call.path === "/surprise")).toBe(false);
});

it("chooses only stops that match the text", async () => {
  const stop = (name: string): Origin => ({ stop_id: name, name, lat: 51.5, lon: 7.2 });
  const chosen = vi.fn();
  server({ "/stops": () => [stop("Bochum Hbf")] });
  render(<StopSearch value={stop("Essen Hbf")} onChange={chosen} />);
  const input = screen.getByRole("combobox");
  await userEvent.type(input, "Bochum");
  await screen.findByRole("option", { name: "Bochum Hbf" });
  await userEvent.type(input, " Langendreer{Enter}");
  expect(chosen).not.toHaveBeenCalled();
  await screen.findByRole("option", { name: "Bochum Hbf" });
  await userEvent.keyboard("{Enter}");
  expect(chosen).toHaveBeenCalledWith(stop("Bochum Hbf"));
  expect(document.activeElement).toBe(input);
});

it("tells an extra ticket from an unknown fare", () => {
  const request = { origin: { stop_id: "1", name: "Home", lat: 51, lon: 7 }, day: "2027-01-09" } as TripRequest;
  const { rerender } = render(<TripView trip={trip("a", "A", "not_covered")} request={request} />);
  expect(screen.getByText("extra ticket")).toBeTruthy();
  rerender(<TripView trip={trip("a", "A", "unknown")} request={request} />);
  expect(screen.getByText("not known")).toBeTruthy();
});

const memory = { name: "Castle", city: "Testtown", category: "castle", visits: ["Museum"], admissions_cents: 600 };
const saved = {
  id: "x", day: "2027-01-09", memory, created_at: "2026-12-26T20:00:00Z", completed_at: null, trip: trip("castle", "Castle"),
  request: { origin: { stop_id: "1", name: "Home", lat: 51, lon: 7 }, day: "2027-01-09" },
};
const openSaved = () => act(async () => { render(<Suspense><AdventurePage params={Promise.resolve({ id: "x" })} /></Suspense>); });

it("keeps the saved plan on the screen when a click fails", async () => {
  server({ "/adventures/x": () => saved, "/adventures/x/completed": () => problem(503, "Please try again.") });
  await openSaved();
  await userEvent.click(await screen.findByRole("button", { name: "We did it" }));
  expect(await screen.findByText("Please try again.")).toBeTruthy();
  expect(screen.getByRole("heading", { level: 1, name: "Castle" })).toBeTruthy();
});

it("shows the memory of a day that is over", async () => {
  server({ "/adventures/x": () => ({ ...saved, trip: null, request: null }) });
  await openSaved();
  await waitFor(() => expect(screen.getByText("Museum")).toBeTruthy());
  expect(screen.getByText(/connections of this day are deleted/)).toBeTruthy();
});
