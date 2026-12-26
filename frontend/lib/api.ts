import type { Adventure, Destination, Health, Idea, Origin, PlannedTrip, TripRequest } from "./types";

/** An error whose message can be shown to the traveller. */
export class ApiError extends Error {}

async function call<T>(path: string, body?: unknown, signal?: AbortSignal, method = body === undefined ? "GET" : "POST"): Promise<T> {
  let reply: Response;
  try {
    reply = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError("Wander can't be reached. Check your connection and try again.");
  }
  if (reply.status === 204) return undefined as T;
  if (reply.ok) return (await reply.json()) as T;
  const detail = await reply.json().then((data) => data.detail as unknown, () => null);
  throw new ApiError(
    typeof detail === "string" ? detail : "Something went wrong on our side. Please try again.",
  );
}

export const api = {
  health: () => call<Health>("/health"),
  destinations: () => call<Destination[]>("/destinations"),
  stops: (query: string, signal: AbortSignal) =>
    call<Origin[]>(`/stops?q=${encodeURIComponent(query)}`, undefined, signal),
  ideas: (request: TripRequest, signal: AbortSignal) =>
    call<{ ideas: Idea[]; considered: number }>("/ideas", request, signal),
  surprise: (request: TripRequest, exclude: string[], signal: AbortSignal) =>
    call<Idea>("/surprise", { request, exclude }, signal),
  trip: (request: TripRequest, destination: string, signal: AbortSignal) =>
    call<PlannedTrip>("/trips", { request, destination_id: destination }, signal),
  save: (planId: string) => call<Adventure>("/adventures", { plan_id: planId }),
  adventure: (id: string) => call<Adventure>(`/adventures/${encodeURIComponent(id)}`),
  complete: (id: string) => call<Adventure>(`/adventures/${encodeURIComponent(id)}/completed`, {}),
  remove: (id: string) => call<void>(`/adventures/${encodeURIComponent(id)}`, undefined, undefined, "DELETE"),
};
