"use client";
/** Small browser memory: the last request and the ids of saved adventures. */

function read<T>(key: string, fallback: T): T {
  try {
    const text = localStorage.getItem(key);
    return text ? (JSON.parse(text) as T) : fallback;
  } catch {
    return fallback;
  }
}

function write(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Private windows may forbid storage. The app works without it.
  }
}

export interface SavedEntry { id: string; name: string; day: string }

export const savedAdventures = () => read<SavedEntry[]>("wander.saved", []);
export const rememberAdventure = (entry: SavedEntry) =>
  write("wander.saved", [entry, ...savedAdventures().filter((item) => item.id !== entry.id)]);
