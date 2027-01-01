/**
 * Tests for Navbar component
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { HashRouter, Link, useLocation } from 'react-router';
import { site_data } from '../gallery.js';
import Navbar from './Navbar';

describe('Navbar', () => {
  it('should render albums button', () => {
    render(
      <HashRouter>
        <Navbar hasAlbums={true} hasPeople={false} />
      </HashRouter>
    );

    const albumsLink = screen.getByText('Albums');
    expect(albumsLink).toBeInTheDocument();
    expect(albumsLink.closest('a')).toHaveAttribute('href', '#/collections/albums');
  });

  it('should render people button when hasPeople is true', () => {
    render(
      <HashRouter>
        <Navbar hasPeople={true} />
      </HashRouter>
    );

    const peopleLink = screen.getByText('People');
    expect(peopleLink).toBeInTheDocument();
    expect(peopleLink.closest('a')).toHaveAttribute('href', '#/collections/people');
  });

  it('should not render people button when hasPeople is false', () => {
    render(
      <HashRouter>
        <Navbar hasPeople={false} />
      </HashRouter>
    );

    expect(screen.queryByText('People')).not.toBeInTheDocument();
  });

  it('should render logo image', () => {
    render(
      <HashRouter>
        <Navbar hasPeople={false} />
      </HashRouter>
    );

    const logo = screen.getByAltText('logo');
    expect(logo).toBeInTheDocument();
    expect(logo).toHaveAttribute('width', '32');
    expect(logo).toHaveAttribute('height', '32');
  });

  it('should render Outlet for nested routes', () => {
    const { container } = render(
      <HashRouter>
        <Navbar hasPeople={false} />
      </HashRouter>
    );

    // Outlet renders child routes, so we just verify the structure
    const nav = container.querySelector('nav');
    expect(nav).toBeInTheDocument();
  });

  it('toggles between light and dark theme', () => {
    localStorage.clear();
    document.documentElement.removeAttribute('data-theme');

    render(
      <HashRouter>
        <Navbar hasAlbums={true} />
      </HashRouter>
    );

    const toggle = screen.getByRole('button', { name: /Switch to (dark|light) theme/ });
    const initialTheme = document.documentElement.getAttribute('data-theme');
    fireEvent.click(toggle);
    expect(document.documentElement.getAttribute('data-theme')).not.toBe(initialTheme);
  });

  it('hides the theme toggle when allow_toggle is false or light and dark themes match', () => {
    const prevTheme = site_data.theme;
    try {
      site_data.theme = { light: 'light', dark: 'dark', default: 'auto', allow_toggle: false };
      const { unmount } = render(
        <HashRouter>
          <Navbar hasAlbums={true} />
        </HashRouter>
      );
      expect(screen.queryByRole('button', { name: /Switch to (dark|light) theme/ })).toBeNull();
      unmount();

      site_data.theme = { light: 'coffee', dark: 'coffee', default: 'auto', allow_toggle: true };
      render(
        <HashRouter>
          <Navbar hasAlbums={true} />
        </HashRouter>
      );
      expect(screen.queryByRole('button', { name: /Switch to (dark|light) theme/ })).toBeNull();
    } finally {
      site_data.theme = prevTheme;
    }
  });

  it('highlights the home section tab when at root route', () => {
    window.location.hash = '#/';
    render(
      <HashRouter>
        <Navbar hasAlbums={true} hasPhotos={true} hasPeople={true} />
      </HashRouter>
    );

    expect(screen.getByText('Albums').closest('a')).toHaveClass('active');
    expect(screen.getByText('Photos').closest('a')).not.toHaveClass('active');
  });

  describe('scroll position', () => {
    // The page shown each time the navbar scrolled to the top
    let scrolledOn;

    function Pages() {
      const { pathname } = useLocation();
      return (
        <>
          <Navbar hasAlbums={true} hasPhotos={true} hasPeople={true} />
          <Link to="/collections/photos/trip/one">Open photo</Link>
          <div data-testid="page">{pathname}</div>
        </>
      );
    }

    beforeEach(() => {
      window.location.hash = '#/collections/photos';
      scrolledOn = [];
      vi.spyOn(window, 'scrollTo').mockImplementation((x, y) => {
        scrolledOn.push([screen.getByTestId('page').textContent, x, y]);
      });
      render(
        <HashRouter>
          <Pages />
        </HashRouter>
      );
    });

    afterEach(() => {
      vi.restoreAllMocks();
    });

    it('goes to the top of the new page, after leaving the old one', () => {
      fireEvent.click(screen.getByText('Albums'));
      expect(scrolledOn).toEqual([['/collections/albums', 0, 0]]);
    });

    it('goes to the top when the link of the current page is clicked', () => {
      fireEvent.click(screen.getByText('Photos'));
      expect(scrolledOn).toEqual([['/collections/photos', 0, 0]]);
    });

    it('is left to the browser on Back and Forward', async () => {
      fireEvent.click(screen.getByText('Albums'));
      scrolledOn = [];

      window.history.back();
      await waitFor(() => expect(screen.getByTestId('page')).toHaveTextContent('/collections/photos'));
      window.history.forward();
      await waitFor(() => expect(screen.getByTestId('page')).toHaveTextContent('/collections/albums'));
      expect(scrolledOn).toEqual([]);
    });

    it('does not change when a link outside the navbar is followed', () => {
      fireEvent.click(screen.getByText('Open photo'));
      expect(screen.getByTestId('page')).toHaveTextContent('/collections/photos/trip/one');
      expect(scrolledOn).toEqual([]);
    });
  });
});
