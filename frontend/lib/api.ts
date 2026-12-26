import type { Adventure, Destination, Health, Idea, Origin, Trip, TripRequest } from "./types";

/** An error whose message can be shown to the traveller. */
export class ApiError extends Error {}

async function call<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let reply: Response;
  try {
    reply = await fetch(`/api${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError("Wander can't be reached. Check your connection and try again.");
  }
  if (reply.ok) return (await reply.json()) as T;
  const detail = await reply.json().then((data) => data.detail as unknown, () => null);
  throw new ApiError(
    typeof detail === "string"
      ? detail
      : reply.status === 422
        ? "Please check your times: a trip needs at least three hours."
        : "Something went wrong on our side. Please try again.",
  );
}

export const api = {
  health: () => call<Health>("/health"),
  destinations: () => call<Destination[]>("/destinations"),
  stops: (query: string, signal: AbortSignal) =>
    call<Origin[]>(`/stops?q=${encodeURIComponent(query)}`, undefined, signal),
  ideas: (request: TripRequest) =>
    call<{ ideas: Idea[]; considered: number; weather_source: string }>("/ideas", request),
  surprise: (request: TripRequest, exclude: string[]) =>
    call<Idea>("/surprise", { request, exclude }),
  trip: (request: TripRequest, destination: string) =>
    call<Trip>("/trips", { request, destination_id: destination }),
  save: (request: TripRequest, trip: Trip) => call<Adventure>("/adventures", { request, trip }),
  adventure: (id: string) => call<Adventure>(`/adventures/${encodeURIComponent(id)}`),
  complete: (id: string) => call<Adventure>(`/adventures/${encodeURIComponent(id)}/completed`, {}),
};
