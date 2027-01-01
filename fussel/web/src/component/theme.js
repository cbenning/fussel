import { readSetting, saveSetting } from './browser';

export const VALID_THEMES = ['light', 'dark', 'dim', 'nord', 'silk', 'coffee', 'lofi', 'dracula'];
export const VALID_THEME_DEFAULTS = ['auto', 'light', 'dark'];
export const THEME_MODE_KEY = 'fussel_theme_mode';
export const THEME_CONFIG_KEY = 'fussel_theme_config';

const DARK_THEMES = new Set(['dark', 'dim', 'coffee', 'dracula']);

export function getThemeConfig(siteData) {
  const raw = siteData?.theme || {};
  const light = VALID_THEMES.includes(raw.light) ? raw.light : 'light';
  const dark = VALID_THEMES.includes(raw.dark) ? raw.dark : 'dark';
  const defaultMode = VALID_THEME_DEFAULTS.includes(raw.default) ? raw.default : 'auto';
  const allowToggle = raw.allow_toggle !== false;
  return { light, dark, default: defaultMode, allowToggle };
}

export function systemPrefersDark() {
  return Boolean(typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)')?.matches);
}

export function resolveMode(siteData) {
  const cfg = getThemeConfig(siteData);
  if (cfg.allowToggle) {
    const saved = readSetting(THEME_MODE_KEY);
    if (saved === 'light' || saved === 'dark') {
      return saved;
    }
  }
  if (cfg.default === 'light' || cfg.default === 'dark') {
    return cfg.default;
  }
  return systemPrefersDark() ? 'dark' : 'light';
}

export function applyTheme(siteData, modeOverride) {
  const cfg = getThemeConfig(siteData);
  const mode = modeOverride === 'light' || modeOverride === 'dark' ? modeOverride : resolveMode(siteData);
  const themeName = mode === 'dark' ? cfg.dark : cfg.light;
  if (typeof document !== 'undefined') {
    document.documentElement.setAttribute('data-theme', themeName);
    document.documentElement.style.colorScheme = DARK_THEMES.has(themeName) ? 'dark' : 'light';
  }
  saveSetting(THEME_CONFIG_KEY, JSON.stringify(cfg));
  return { mode, themeName };
}

export function toggleTheme(siteData, currentMode) {
  const nextMode = currentMode === 'dark' ? 'light' : 'dark';
  saveSetting(THEME_MODE_KEY, nextMode);
  return applyTheme(siteData, nextMode);
}

export function subscribeSystemTheme(siteData, onChange) {
  if (typeof window === 'undefined' || !window.matchMedia) {
    return () => {};
  }
  const mql = window.matchMedia('(prefers-color-scheme: dark)');
  if (!mql?.addEventListener) {
    return () => {};
  }
  const handler = () => {
    const cfg = getThemeConfig(siteData);
    const saved = cfg.allowToggle ? readSetting(THEME_MODE_KEY) : null;
    if (!saved && cfg.default === 'auto') {
      const next = applyTheme(siteData);
      onChange?.(next);
    }
  };
  mql.addEventListener('change', handler);
  return () => mql.removeEventListener('change', handler);
}
