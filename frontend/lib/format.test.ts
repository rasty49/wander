import { describe, expect, it } from "vitest";
import { duration, euros, longDay, modeGroup, nextSaturday, time, weekday } from "./format";

describe("nextSaturday", () => {
  it("skips to next week on a Saturday", () => {
    expect(nextSaturday(new Date("2026-12-26T12:00:00Z"))).toBe("2027-01-02");
  });
  it("uses the German calendar day, not UTC", () => {
    // Already Saturday in Germany, still Friday in UTC.
    expect(nextSaturday(new Date("2026-06-19T22:30:00Z"))).toBe("2026-06-27");
    expect(nextSaturday(new Date("2026-06-19T12:00:00Z"))).toBe("2026-06-20");
  });
});

describe("times and money", () => {
  it("shows German time in winter and summer", () => {
    expect(time("2027-01-02T08:00:00+01:00")).toBe("08:00");
    expect(time("2027-07-03T06:00:00Z")).toBe("08:00");
  });
  it("does not shift calendar days", () => {
    expect(longDay("2027-01-02")).toContain("2 January");
    expect(weekday("2027-01-02")).toBe("Saturday");
  });
  it("formats durations and prices", () => {
    expect([duration(45), duration(120), duration(95)]).toEqual(["45 min", "2 h", "1 h 35 min"]);
    expect([euros(0), euros(1200), euros(1250)]).toEqual(["€0", "€12", "€12.50"]);
  });
  it("groups unknown modes instead of guessing", () => {
    expect(modeGroup({ kind: "ride", mode: "tram" })).toBe("metro");
    expect(modeGroup({ kind: "ride", mode: "ferry" })).toBe("other");
    expect(modeGroup({ kind: "walk", mode: null })).toBe("walk");
  });
});
