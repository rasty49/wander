/** Shown where the traveller clicked, so that it is never off the screen. */
export function Progress({ looking, problem }: { looking?: boolean; problem?: string }) {
  return (
    <div role="status" className="status">
      {looking && <p className="working">Looking up trains and buses, there and back…</p>}
      {problem && <p className="problem">{problem}</p>}
    </div>
  );
}
