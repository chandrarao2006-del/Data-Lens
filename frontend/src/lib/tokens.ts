export const DESIGN_TOKENS = {
  accents: {
    primary: "#6366F1", // Indigo/Violet
    secondary: "#14B8A6", // Teal
    warning: "#F59E0B", // Amber (warnings only)
    danger: "#EF4444", // Red (errors only)
  },
  typography: {
    sans: "Inter",
    mono: "JetBrains Mono",
  },
  spacing: {
    sidebarWidth: 256,
    sidebarCollapsedWidth: 72,
    topbarHeight: 56,
  },
} as const;
