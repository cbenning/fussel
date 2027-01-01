import { useEffect, useState } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router';
import { site_data } from '../gallery.js';
import logo from '../images/animal-track-transparent-2.png';
import Icon from './Icon';
import { applyTheme, getThemeConfig, resolveMode, subscribeSystemTheme, toggleTheme } from './theme';

const navLinkClass = (active) =>
  [
    'inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-medium transition-colors whitespace-nowrap',
    active
      ? 'bg-primary text-primary-content shadow-xs active'
      : 'text-base-content/75 hover:text-base-content hover:bg-base-content/5'
  ].join(' ');

export default function Navbar({ hasAlbums, hasPhotos, hasPeople }) {
  const location = useLocation();
  const themeConfig = getThemeConfig(site_data);
  const showThemeToggle = themeConfig.allowToggle && themeConfig.light !== themeConfig.dark;
  const [mode, setMode] = useState(() => resolveMode(site_data));

  useEffect(() => {
    const { mode: appliedMode } = applyTheme(site_data);
    setMode(appliedMode);
    return subscribeSystemTheme(site_data, ({ mode: nextMode }) => setMode(nextMode));
  }, []);

  const handleToggleTheme = () => {
    const { mode: nextMode } = toggleTheme(site_data, mode);
    setMode(nextMode);
  };

  const siteTitle = site_data.site_name || 'Fussel Gallery';
  const isHome = location.pathname === '/';
  const albumsIsHome = isHome && hasAlbums;
  const peopleIsHome = isHome && !hasAlbums && !hasPhotos && hasPeople;

  return (
    <div className="min-h-dvh flex flex-col bg-base-200/40 text-base-content">
      <nav
        className="navbar sticky top-0 z-30 min-h-14 border-b border-base-300/80 bg-base-100/85 px-4 sm:px-6 backdrop-blur-md"
        aria-label="main navigation"
      >
        <div className="mx-auto flex w-full max-w-[1440px] items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-3 sm:gap-5">
            <Link
              to="/"
              aria-label={siteTitle}
              className="flex shrink-0 items-center gap-2.5 text-base font-bold tracking-tight text-base-content transition-opacity hover:opacity-80"
            >
              <img src={logo} alt="logo" width="32" height="32" className="h-8 w-8 shrink-0" />
              <span className="hidden truncate sm:inline">{siteTitle}</span>
            </Link>

            {(hasAlbums || hasPhotos || hasPeople) && (
              <div className="flex items-center gap-1 overflow-x-auto rounded-full border border-base-300/80 bg-base-200/80 p-1">
                {hasAlbums && (
                  <NavLink
                    className={({ isActive }) => navLinkClass(isActive || albumsIsHome)}
                    to="/collections/albums"
                  >
                    <Icon name="book" />
                    <span>Albums</span>
                  </NavLink>
                )}
                {hasPhotos && (
                  <NavLink className={({ isActive }) => navLinkClass(isActive)} to="/collections/photos">
                    <Icon name="images" />
                    <span>Photos</span>
                  </NavLink>
                )}
                {hasPeople && (
                  <NavLink
                    className={({ isActive }) => navLinkClass(isActive || peopleIsHome)}
                    to="/collections/people"
                  >
                    <Icon name="user-friends" />
                    <span>People</span>
                  </NavLink>
                )}
              </div>
            )}
          </div>

          {showThemeToggle && (
            <button
              type="button"
              onClick={handleToggleTheme}
              className="btn btn-ghost btn-sm btn-circle border border-base-300/80 bg-base-100/70 text-base-content hover:bg-base-200"
              aria-label={mode === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
              title={mode === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
            >
              <Icon name={mode === 'dark' ? 'sun' : 'moon'} />
            </button>
          )}
        </div>
      </nav>

      <main className="flex-1">
        <Outlet />
      </main>

      <footer className="mt-auto border-t border-base-300/70 bg-base-200/60 px-6 py-6 text-center text-sm text-base-content/70">
        <p>
          Powered by{' '}
          <a
            href="https://github.com/cbenning/fussel"
            className="font-semibold text-base-content hover:underline"
            target="_blank"
            rel="noreferrer"
          >
            Fussel
          </a>
          . The source code is licensed MIT.
        </p>
      </footer>
    </div>
  );
}
