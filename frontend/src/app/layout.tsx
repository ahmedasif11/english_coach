import type { Metadata } from "next";
import type { ReactNode } from "react";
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
      <body>{children}</body>
    </html>
  );
}
