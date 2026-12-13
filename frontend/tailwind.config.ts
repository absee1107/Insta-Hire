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
          50: "#F3F0FF",
          100: "#EAE5FF",
          300: "#A29BFE",
          500: "#7E70F0",
          600: "#6C5CE7",
          700: "#5A4BCC",
        },
        accent: {
          cyan: "#00CEC9",
          orange: "#FF7675",
          yellow: "#FDCB6E",
          green: "#55EFC4",
        },
        ink: {
          main: "#2D3436",
          muted: "#636E72",
        },
      },
      borderRadius: {
        card: "16px",
        sheet: "24px",
      },
      boxShadow: {
        soft: "0 2px 4px rgba(108, 92, 231, 0.05)",
        purple: "0 8px 16px rgba(108, 92, 231, 0.1)",
        "purple-lg": "0 16px 32px rgba(108, 92, 231, 0.16)",
      },
    },
  },
  plugins: [],
} satisfies Config;
