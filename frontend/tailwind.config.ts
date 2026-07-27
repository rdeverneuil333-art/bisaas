import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        display: ["var(--font-display)", "var(--font-sans)", "system-ui", "sans-serif"],
      },
      colors: {
        brand: {
          50: "#eef8fd",
          100: "#dcf1fb",
          200: "#b9e3f7",
          300: "#4ebdef",
          400: "#35a8db",
          500: "#1a7ac1",
          600: "#15629a",
          700: "#125080",
          800: "#0e2238",
          900: "#0a1828",
          950: "#0e2238",
        },
        accent: {
          DEFAULT: "#4ebdef",
          50: "#eef8fd",
          100: "#dcf1fb",
          500: "#4ebdef",
          600: "#1a7ac1",
        },
        surface: {
          DEFAULT: "#ffffff",
          muted: "#f8fafc",
          elevated: "#ffffff",
        },
        good: { DEFAULT: "#10b981", light: "#d1fae5", dark: "#047857" },
        warn: { DEFAULT: "#f59e0b", light: "#fef3c7", dark: "#b45309" },
        critical: { DEFAULT: "#ef4444", light: "#fee2e2", dark: "#b91c1c" },
        "chart-tooltip-background": "var(--chart-tooltip-background)",
        "chart-tooltip-foreground": "var(--chart-tooltip-foreground)",
        "chart-tooltip-muted": "var(--chart-tooltip-muted)",
      },
      boxShadow: {
        soft: "0 1px 2px rgba(15, 23, 42, 0.04), 0 4px 16px rgba(15, 23, 42, 0.06)",
        card: "0 1px 3px rgba(15, 23, 42, 0.05), 0 8px 24px rgba(15, 23, 42, 0.08)",
        float: "0 12px 40px rgba(15, 23, 42, 0.12)",
        nav: "4px 0 24px rgba(15, 23, 42, 0.08)",
      },
      borderRadius: {
        xl: "0.875rem",
        "2xl": "1rem",
        "3xl": "1.25rem",
      },
      backgroundImage: {
        "mesh-light":
          "radial-gradient(at 40% 20%, rgba(78, 189, 239, 0.1) 0px, transparent 50%), radial-gradient(at 80% 0%, rgba(26, 122, 193, 0.06) 0px, transparent 50%), radial-gradient(at 0% 50%, rgba(78, 189, 239, 0.05) 0px, transparent 50%)",
        "mesh-dark":
          "radial-gradient(at 40% 20%, rgba(78, 189, 239, 0.16) 0px, transparent 50%), radial-gradient(at 80% 0%, rgba(26, 122, 193, 0.24) 0px, transparent 50%)",
        "sidebar-gradient": "linear-gradient(180deg, #0e2238 0%, #0a1828 100%)",
        "brand-gradient": "linear-gradient(135deg, #4ebdef 0%, #1a7ac1 100%)",
      },
      animation: {
        "fade-in": "fadeIn 0.3s ease-out",
        "slide-up": "slideUp 0.35s ease-out",
        shimmer: "shimmer 1.8s infinite",
      },
      keyframes: {
        fadeIn: {
          "0%": { opacity: "0" },
          "100%": { opacity: "1" },
        },
        slideUp: {
          "0%": { opacity: "0", transform: "translateY(8px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        shimmer: {
          "0%": { backgroundPosition: "-200% 0" },
          "100%": { backgroundPosition: "200% 0" },
        },
      },
    },
  },
  plugins: [require("tailwindcss-animate")],
};

export default config;
