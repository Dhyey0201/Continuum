export type NavItem = {
  href: string;
  label: string;
  description: string;
  devOnly?: boolean;
};

export const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Home", description: "Capture a decision" },
  { href: "/decisions", label: "Decisions", description: "Your decision library" },
  { href: "/graph", label: "Graph", description: "Dependency map" },
  { href: "/reviews", label: "Reviews", description: "What changed" },
  { href: "/settings", label: "Trust Center", description: "Privacy and consent" },
  { href: "/demo", label: "Demo", description: "Scripted scenarios", devOnly: true },
];
