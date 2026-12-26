/** Names for the types generated from the backend. Run `npm run types` after API changes. */
import type { components } from "./schema";

type Schemas = components["schemas"];
export type TripRequest = Schemas["TripRequest"];
export type Origin = Schemas["Origin"];
export type Idea = Schemas["Idea"];
export type Destination = Schemas["Destination"];
export type Category = Destination["category"];
export type Interest = NonNullable<TripRequest["interests"]>[number];
export type Trip = Schemas["Trip"];
export type PlannedTrip = Schemas["PlannedTrip"];
export type Ride = Trip["outbound"];
export type Leg = Ride["legs"][number];
export type Stay = Trip["stays"][number];
export type Weather = Idea["weather"];
export type Adventure = Schemas["Adventure"];
export type Health = Schemas["Health"];
