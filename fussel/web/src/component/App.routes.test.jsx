/**
 * Routes follow the enable flags in site.json, unknown collection types show
 * Not Found, and a page that throws does not take down the app (#250).
 */
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter, Outlet, Link, useParams } from 'react-router';
import App from './App';

const { site_data } = vi.hoisted(() => ({ site_data: {} }));
vi.mock('../gallery.js', () => ({ site_data }));

vi.mock('./Navbar', () => ({
  default: () => (
    <div data-testid="navbar">
      <Link to="/collections/albums">Albums</Link>
      <Outlet />
    </div>
  ),
}));

vi.mock('./Collections', () => ({
  default: function Collections(props) {
    const params = useParams();
    return <div data-testid="page">collections:{params.collectionType ?? props.collectionType}</div>;
  },
}));

vi.mock('./Collection', () => ({
  default: function Collection() {
    const params = useParams();
    if (params.collection === 'broken') throw new Error('boom');
    return <div data-testid="page">collection:{params.collectionType ?? 'photos'}</div>;
  },
}));

vi.mock('./NotFound', () => ({
  default: () => <div data-testid="page">not-found</div>,
}));

vi.mock('react-helmet-async', () => ({
  HelmetProvider: ({ children }) => <>{children}</>,
  Helmet: () => null,
}));

const setFlags = (albums, photos, people) => {
  site_data.albums_enabled = albums;
  site_data.photos_enabled = photos;
  site_data.people_enabled = people;
};

const page = (path) => {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>
  );
  return screen.getByTestId('page').textContent;
};

describe('App routes', () => {
  beforeEach(() => setFlags(true, true, true));

  it('shows albums at / when albums are enabled', () => {
    expect(page('/')).toBe('collections:albums');
  });

  it('shows photos at / when albums are disabled', () => {
    setFlags(false, true, true);
    expect(page('/')).toBe('collection:photos');
  });

  it('shows people at / when only people are enabled', () => {
    setFlags(false, false, true);
    expect(page('/')).toBe('collections:people');
  });

  it('shows Not Found at / when everything is disabled', () => {
    setFlags(false, false, false);
    expect(page('/')).toBe('not-found');
  });

  it('shows Not Found for an unknown collection type', () => {
    expect(page('/collections/foo')).toBe('not-found');
  });

  it('shows Not Found for a photo in an unknown collection type', () => {
    expect(page('/collections/foo/bar/baz')).toBe('not-found');
  });

  it('shows Not Found for a collection type named like an object property', () => {
    expect(page('/collections/constructor/bar')).toBe('not-found');
  });

  it('gates the people routes on people_enabled', () => {
    setFlags(true, true, false);
    expect(page('/collections/people')).toBe('not-found');
  });

  it('gates a person page on people_enabled', () => {
    setFlags(true, true, false);
    expect(page('/collections/people/bob')).toBe('not-found');
  });

  it('gates the album routes on albums_enabled', () => {
    setFlags(false, true, true);
    expect(page('/collections/albums/trip')).toBe('not-found');
  });

  it('gates the photos routes on photos_enabled', () => {
    setFlags(true, false, true);
    expect(page('/collections/photos')).toBe('not-found');
  });

  it('gates a photo deep link on photos_enabled', () => {
    setFlags(true, false, true);
    expect(page('/collections/photos/album/img')).toBe('not-found');
  });

  it('keeps enabled routes working', () => {
    expect(page('/collections/people/bob')).toBe('collection:people');
  });

  it('shows an error message instead of a blank page when a page throws, and recovers on navigation', () => {
    const consoleError = vi.spyOn(console, 'error').mockImplementation(() => {});
    try {
      render(
        <MemoryRouter initialEntries={['/collections/albums/broken']}>
          <App />
        </MemoryRouter>
      );

      expect(screen.getByTestId('navbar')).toBeInTheDocument();
      expect(screen.getByRole('alert')).toHaveTextContent('Something went wrong');

      fireEvent.click(screen.getByText('Albums'));

      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
      expect(screen.getByTestId('page')).toHaveTextContent('collections:albums');
    } finally {
      consoleError.mockRestore();
    }
  });
});
