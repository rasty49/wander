import { Explorer } from "@/components/Explorer";

/** The start date depends on today, so the page must not be built in advance. */
export const dynamic = "force-dynamic";

export default function Page() {
  return <Explorer />;
}
