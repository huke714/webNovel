export type ThemePreference = "light" | "dark" | "system";

export const THEME_STORAGE_KEY = "webnovel-theme";

export const DEFAULT_THEME: ThemePreference = "system";

export function isThemePreference(value: string | null | undefined): value is ThemePreference {
  return value === "light" || value === "dark" || value === "system";
}

export function readStoredTheme(): ThemePreference {
  if (typeof window === "undefined") return DEFAULT_THEME;
  try {
    const stored = localStorage.getItem(THEME_STORAGE_KEY);
    return isThemePreference(stored) ? stored : DEFAULT_THEME;
  } catch {
    return DEFAULT_THEME;
  }
}

export function applyThemeToDocument(theme: ThemePreference) {
  document.documentElement.setAttribute("data-theme", theme);
}
