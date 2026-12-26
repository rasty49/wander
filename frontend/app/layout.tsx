import type { Metadata, Viewport } from "next";
import "@fontsource/barlow-condensed/latin-600.css";
import "@fontsource/barlow-condensed/latin-700.css";
import "@fontsource/barlow-condensed/latin-ext-600.css";
import "@fontsource/barlow-condensed/latin-ext-700.css";
import "@fontsource-variable/overpass/wght.css";
import { DemoBanner } from "@/components/DemoBanner";
import { Header } from "@/components/Header";
import "./globals.css";

export const metadata: Metadata = {
  title: "Wander: day trips by train",
  description: "Plans a complete day out in North Rhine-Westphalia by public transport, within your time and budget.",
};
export const viewport: Viewport = { themeColor: "#d9ebea", colorScheme: "light" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body><Header /><DemoBanner />{children}</body>
    </html>
  );
}
