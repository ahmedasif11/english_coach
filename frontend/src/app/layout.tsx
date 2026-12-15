import type { Metadata } from "next";
import type { ReactNode } from "react";

import { ConsoleBar } from "@/components/ConsoleBar";
import "./globals.css";

export const metadata: Metadata = {
  title: "English Coach",
  description: "Voice-first English coach (offline)",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <head>
        <meta name="coach-token" content="__COACH_TOKEN__" />
      </head>
      <body>
        <a className="skip-link" href="#main-content">
          Skip to main content
        </a>
        {children}
        <ConsoleBar />
      </body>
    </html>
  );
}