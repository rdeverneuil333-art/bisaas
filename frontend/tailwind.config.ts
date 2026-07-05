import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#eff6ff",
          100: "#dbeafe",
          500: "#3b82f6",
          600: "#2563eb",
          700: "#1d4ed8",
        },
        good: { DEFAULT: "#16a34a", light: "#dcfce7" },
        warn: { DEFAULT: "#d97706", light: "#fef3c7" },
        critical: { DEFAULT: "#dc2626", light: "#fee2e2" },
      },
    },
  },
  plugins: [require("tailwindcss-animate")],
};

export default config;
