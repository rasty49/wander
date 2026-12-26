import Link from "next/link";

export function Header() {
  return (
    <header className="top">
      <Link href="/" className="logo">
        <svg viewBox="0 0 44 24" aria-hidden="true"><path d="M3 5l8 14 11-14 11 14 8-14" fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" /><circle cx="22" cy="5" r="4.5" fill="#fbfdfc" stroke="currentColor" strokeWidth="3" /></svg>
        Wander
      </Link>
      <Link href="/saved">Saved days</Link>
    </header>
  );
}
