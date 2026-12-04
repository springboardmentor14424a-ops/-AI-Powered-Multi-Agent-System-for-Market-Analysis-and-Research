/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        // black-grey surfaces
        ink: {
          950: "#06080a", 900: "#0b0e10", 850: "#101416", 800: "#151a1d", 700: "#1d2427",
          600: "#2a3236", 500: "#3a454a", 400: "#5b686e", 300: "#8c999f", 200: "#b9c3c7", 100: "#e3e9eb",
        },
        // neon green accent
        neon: {
          200: "#b5ffd2", 300: "#7dffb0", 400: "#39ff88", 500: "#14e86f", 600: "#0bc25a", 700: "#0a9448",
        },
      },
      boxShadow: {
        glow: "0 0 26px rgba(57,255,136,0.38)",
        "glow-sm": "0 0 12px rgba(57,255,136,0.28)",
        card: "0 12px 32px rgba(0,0,0,0.5)",
        "card-hover": "0 16px 40px rgba(0,0,0,0.6), 0 0 18px rgba(57,255,136,0.12)",
      },
      keyframes: {
        fadeUp: { "0%": { opacity: 0, transform: "translateY(10px)" }, "100%": { opacity: 1, transform: "translateY(0)" } },
        fadeIn: { "0%": { opacity: 0 }, "100%": { opacity: 1 } },
        pulseGlow: { "0%,100%": { opacity: 0.55 }, "50%": { opacity: 1 } },
      },
      animation: {
        "fade-up": "fadeUp .4s ease-out both",
        "fade-in": "fadeIn .25s ease-out both",
        "pulse-glow": "pulseGlow 2.4s ease-in-out infinite",
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "Segoe UI", "Roboto", "Helvetica Neue", "Arial", "sans-serif"],
      },
    },
  },
  plugins: [],
};
