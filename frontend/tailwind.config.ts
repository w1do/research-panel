import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    container: {
      center: true,
      padding: "2rem",
      screens: { "2xl": "1440px" },
    },
    extend: {
      screens: {
        nav: "900px",
      },
      fontFamily: {
        sans: ["Inter Variable", "Inter", "system-ui", "sans-serif"],
        display: ["Inter Variable", "Inter", "system-ui", "sans-serif"],
        mono: ["ui-monospace", "SFMono-Regular", "monospace"],
      },
      colors: {
        border: "hsl(var(--line-hsl) / <alpha-value>)",
        input: "hsl(var(--line-strong-hsl) / <alpha-value>)",
        ring: "hsl(0 0% 100% / <alpha-value>)",
        background: "hsl(0 0% 3% / <alpha-value>)",
        foreground: "hsl(0 0% 100% / <alpha-value>)",
        primary: {
          DEFAULT: "hsl(var(--primary-hsl) / <alpha-value>)",
          foreground: "hsl(0 0% 4% / <alpha-value>)",
        },
        secondary: {
          DEFAULT: "hsl(var(--secondary-hsl) / <alpha-value>)",
          foreground: "hsl(0 0% 100% / <alpha-value>)",
        },
        destructive: {
          DEFAULT: "hsl(var(--destructive-hsl) / <alpha-value>)",
          foreground: "hsl(0 0% 100% / <alpha-value>)",
        },
        muted: {
          DEFAULT: "hsl(var(--muted-hsl) / <alpha-value>)",
          foreground: "hsl(var(--muted-fg-hsl) / <alpha-value>)",
        },
        accent: {
          DEFAULT: "hsl(var(--accent-hsl) / <alpha-value>)",
          foreground: "hsl(0 0% 4% / <alpha-value>)",
        },
        popover: {
          DEFAULT: "hsl(240 5% 7% / <alpha-value>)",
          foreground: "hsl(0 0% 100% / <alpha-value>)",
        },
        card: {
          DEFAULT: "hsl(240 5% 7% / <alpha-value>)",
          foreground: "hsl(0 0% 100% / <alpha-value>)",
        },
        surface: {
          DEFAULT: "hsl(240 5% 7% / <alpha-value>)",
          2: "hsl(var(--surface-2-hsl) / <alpha-value>)",
          3: "hsl(var(--surface-3-hsl) / <alpha-value>)",
          hover: "hsl(var(--surface-hover-hsl) / <alpha-value>)",
        },
        control: {
          DEFAULT: "hsl(var(--control-hsl) / <alpha-value>)",
          border: "hsl(var(--line-strong-hsl) / <alpha-value>)",
        },
        strong: "hsl(var(--line-strong-hsl) / <alpha-value>)",
        subtle: "hsl(var(--subtle-hsl) / <alpha-value>)",
        success: "hsl(var(--success-hsl) / <alpha-value>)",
        warning: "hsl(var(--warning-hsl) / <alpha-value>)",
        info: "hsl(var(--primary-hsl) / <alpha-value>)",
        yellow: "hsl(var(--yellow-hsl) / <alpha-value>)",
        lavender: "hsl(var(--accent-hsl) / <alpha-value>)",
        blue: "hsl(var(--primary-hsl) / <alpha-value>)",
        green: "hsl(var(--success-hsl) / <alpha-value>)",
        orange: "hsl(var(--warning-hsl) / <alpha-value>)",
        red: "hsl(var(--destructive-hsl) / <alpha-value>)",
      },
      borderRadius: {
        card: "var(--radius-card)",
        inner: "var(--radius-inner)",
        window: "var(--radius-window)",
        lg: "var(--radius)",
        md: "calc(var(--radius) - 2px)",
        sm: "calc(var(--radius) - 4px)",
      },
      keyframes: {
        "fade-up": {
          from: { opacity: "0", transform: "translateY(6px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
        "fade-in": {
          from: { opacity: "0" },
          to: { opacity: "1" },
        },
        shimmer: {
          "100%": { transform: "translateX(100%)" },
        },
      },
      animation: {
        "fade-up": "fade-up 0.24s ease-out both",
        "fade-in": "fade-in 0.18s ease-out both",
        shimmer: "shimmer 1.6s infinite",
      },
    },
  },
  plugins: [],
};

export default config;
