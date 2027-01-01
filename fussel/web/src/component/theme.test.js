import { applyTheme, getThemeConfig, resolveMode, THEME_CONFIG_KEY, THEME_MODE_KEY, toggleTheme } from './theme';

describe('theme', () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.removeAttribute('data-theme');
    document.documentElement.style.colorScheme = '';
  });

  it('uses defaults when site_data has no theme section', () => {
    expect(getThemeConfig({})).toEqual({
      light: 'light',
      dark: 'dark',
      default: 'auto',
      allowToggle: true
    });
  });

  it('falls back to defaults for unknown theme names', () => {
    expect(
      getThemeConfig({
        theme: { light: 'cyberpunk', dark: 'invalid', default: 'neon', allow_toggle: false }
      })
    ).toEqual({
      light: 'light',
      dark: 'dark',
      default: 'auto',
      allowToggle: false
    });
  });

  it('applies configured light and dark theme presets on html[data-theme]', () => {
    const siteData = { theme: { light: 'silk', dark: 'coffee', default: 'light', allow_toggle: true } };

    expect(applyTheme(siteData)).toEqual({ mode: 'light', themeName: 'silk' });
    expect(document.documentElement.getAttribute('data-theme')).toBe('silk');

    expect(toggleTheme(siteData, 'light')).toEqual({ mode: 'dark', themeName: 'coffee' });
    expect(document.documentElement.getAttribute('data-theme')).toBe('coffee');
    expect(localStorage.getItem(THEME_MODE_KEY)).toBe('dark');
    expect(JSON.parse(localStorage.getItem(THEME_CONFIG_KEY))).toEqual({
      light: 'silk',
      dark: 'coffee',
      default: 'light',
      allowToggle: true
    });
  });

  it('ignores stored visitor preference when allow_toggle is false', () => {
    localStorage.setItem(THEME_MODE_KEY, 'dark');
    const siteData = { theme: { light: 'nord', dark: 'dim', default: 'light', allow_toggle: false } };

    expect(resolveMode(siteData)).toBe('light');
    expect(applyTheme(siteData)).toEqual({ mode: 'light', themeName: 'nord' });
  });
});
