import React from "react";
import { IconMoon, IconSun } from "./Icons";
import { useTheme } from "../context/ThemeContext";

export function ThemeToggle({ className = "" }: { className?: string }) {
  const { theme, toggleTheme } = useTheme();
  const isLight = theme === "light";

  return (
    <button
      type="button"
      className={`theme-toggle-btn ${className}`}
      onClick={toggleTheme}
      title={isLight ? "Switch to Dark Mode" : "Switch to Light Mode"}
      aria-label="Toggle visual theme"
    >
      {isLight ? <IconMoon size={18} /> : <IconSun size={18} />}
    </button>
  );
}
