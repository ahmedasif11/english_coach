"use client";

import { usePathname } from "next/navigation";

const SLOTS = [
  { href: "/today/", label: "Today", key: "today", center: false },
  { href: "/talk/", label: "Talk", key: "talk", center: true },
  { href: "/history/", label: "Review", key: "review", center: false },
] as const;

function isActive(pathname: string, href: string): boolean {
  const base = href.replace(/\/$/, "");
  if (base === "/talk") {
    return pathname === "/talk" || pathname.startsWith("/talk/");
  }
  if (base === "/today") {
    return pathname === "/today" || pathname.startsWith("/today/");
  }
  if (base === "/history") {
    return (
      pathname === "/history" ||
      pathname.startsWith("/history/") ||
      pathname === "/review" ||
      pathname.startsWith("/review/")
    );
  }
  return pathname === base || pathname.startsWith(`${base}/`);
}

export function ConsoleBar() {
  const pathname = usePathname() ?? "";

  return (
    <nav className="console-bar" aria-label="Primary">
      {SLOTS.map((slot) => {
        const active = isActive(pathname, slot.href);
        const classNames = [
          "console-bar__link",
          slot.center ? "console-bar__link--talk" : "",
          active ? "console-bar__link--active" : "",
        ]
          .filter(Boolean)
          .join(" ");
        return (
          <div
            key={slot.key}
            className={slot.center ? "console-bar__slot console-bar__slot--center" : "console-bar__slot"}
          >
            <a href={slot.href} className={classNames} aria-current={active ? "page" : undefined}>
              {slot.label}
            </a>
          </div>
        );
      })}
    </nav>
  );
}