import type { Config } from "tailwindcss";

export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Poppins", "Inter", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      colors: {
        brand: {
          50: "#F4F2FC",
          100: "#E8E3FA",
          300: "#9E8CEB",
          500: "#5433D1",
          600: "#40189D",
          700: "#31107E",
        },
        jobie: {
          sidebar: "#40189D",
          indigo: "#4E36E2",
          sky: "#45A5FF",
          emerald: "#1AC973",
          lime: "#95D614",
        },
        accent: {
          cyan: "#45A5FF",
          orange: "#FF7675",
          yellow: "#FDCB6E",
          green: "#1AC973",
        },
        ink: {
          main: "#1E1B3A",
          muted: "#6E7191",
        },
      },
      borderRadius: {
        card: "18px",
        sheet: "24px",
      },
      boxShadow: {
        soft: "0 4px 18px rgba(64, 24, 157, 0.06)",
        purple: "0 10px 24px rgba(64, 24, 157, 0.16)",
        "purple-lg": "0 18px 36px rgba(64, 24, 157, 0.22)",
      },
    },
  },
  plugins: [],
} satisfies Config;
