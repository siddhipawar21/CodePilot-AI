import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        obsidian: {
          DEFAULT: "#101411",
          950: "#0B0E0C",
          900: "#101411",
          800: "#191F1B",
          700: "#222A24",
          600: "#2D3730",
        },
        ivory: {
          DEFAULT: "#F2F0E8",
          paper: "#E8E9DF",
          ink: "#171C17",
        },
        limepilot: {
          DEFAULT: "#C7F36B",
          dim: "#A4CF4E",
          dark: "#567B0C",
        },
        signal: {
          cyan: "#55D9C5",
          sage: "#849B83",
          amber: "#E8A85B",
          coral: "#E86B6B",
        },
      },
      fontFamily: {
        display: ["var(--font-space-grotesk)", "Space Grotesk", "system-ui", "sans-serif"],
        sans: ["var(--font-inter)", "Inter", "system-ui", "-apple-system", "sans-serif"],
        mono: ["var(--font-jetbrains-mono)", "JetBrains Mono", "Fira Code", "Consolas", "monospace"],
      },
    },
  },
  plugins: [],
};
export default config;
