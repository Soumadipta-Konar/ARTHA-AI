/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        base: "var(--bg-base)",
        surface: "var(--bg-surface)",
        elevated: "var(--bg-elevated)",
        subtle: "var(--border-subtle)",
        ink: "var(--text-primary)",
        muted: "var(--text-secondary)",
        accent: {
          DEFAULT: "var(--accent-primary)",
          soft: "var(--accent-soft)",
          secondary: "var(--accent-secondary)",
        },
        status: {
          success: "var(--accent-success)",
          warning: "var(--accent-warning)",
          danger: "var(--accent-danger)",
        },
      },
      boxShadow: {
        card: "var(--card-shadow)",
      },
      borderRadius: {
        card: "var(--card-radius)",
      },
    },
  },
  plugins: [],
};
