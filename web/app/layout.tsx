import type { Metadata } from "next";
import "@fontsource-variable/dm-sans";
import "@fontsource-variable/source-serif-4";
import "./globals.css";
import "./upgrade.css";
import "./graduation.css";

export const metadata: Metadata = {
  title: "Aggie Course Planner",
  description:
    "Plan UC Davis courses, compare degree routes and explore published weekly schedules locally.",
};
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
