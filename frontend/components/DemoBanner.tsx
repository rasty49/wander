"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

/** Invented connections must never look real. */
export function DemoBanner() {
  const [demo, setDemo] = useState(false);
  useEffect(() => { api.health().then((health) => setDemo(health.demo), () => undefined); }, []);
  if (!demo) return null;
  return <p className="demo"><b>Demo.</b> Trains, buses and weather are invented. Places, opening times and prices are real.</p>;
}
