/**
 * The Photos view derives a sorted, filtered photo list from the shared
 * photos_data array (#247). It must not reorder that array, and it must not
 * rebuild the list on renders that do not change its inputs.
 */
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { HashRouter } from 'react-router';
import Collection from './Collection';
import { photos_data } from '../gallery.js';

vi.mock('../gallery.js', () => {
  const alice = { name: 'Alice', slug: 'alice', geometry: { x: 0.5, y: 0.5, w: 0.1, h: 0.1 } };
  const bob = { name: 'Bob', slug: 'bob', geometry: { x: 0.2, y: 0.2, w: 0.1, h: 0.1 } };
  const photo = (slug, date, faces = [alice]) => ({
    name: `${slug}.jpg`,
    slug,
    albumSlug: 'album',
    src: `/album/${slug}.jpg`,
    srcSet: { '(500, 500)w': `/album/${slug}-500.jpg` },
    width: 100,
    height: 100,
    date,
    faces,
  });
  const older = photo('older', '2024-01-01T00:00:00', [alice, bob]);
  const newer = photo('newer', '2024-06-01T00:00:00');
  const other = photo('other', '2024-03-01T00:00:00');
  // photos_data and the first album share one array, so only the collection type tells
  // the Photos view (sorted) and the album view (in order) apart
  const all = [older, newer];
  return {
    albums_data: {
      album: { name: 'Album', slug: 'album', photos: all },
      second: { name: 'Second', slug: 'second', photos: [other] },
    },
    people_data: {
      alice: { name: 'Alice', slug: 'alice', photos: [older, newer] },
      bob: { name: 'Bob', slug: 'bob', photos: [older] },
    },
    photos_data: all,
    site_data: {},
  };
});

const timelinePhotos = [];
vi.mock('./TimelineScrollbar', () => ({
  default: ({ photos }) => {
    timelinePhotos.push(photos);
    return null;
  },
}));

vi.mock('swiper/react', () => ({
  Swiper: ({ children }) => <div data-testid="swiper">{children}</div>,
  SwiperSlide: ({ children }) => <div data-testid="swiper-slide">{children}</div>,
}));

vi.mock('swiper/modules', () => ({ Keyboard: {}, Pagination: {}, HashNavigation: {}, Navigation: {} }));

vi.mock('react-photo-album', () => ({
  MasonryPhotoAlbum: ({ photos }) => (
    <div data-testid="photo-album">
      {photos.map((photo) => <img key={photo.key} src={photo.src} alt={photo.alt} />)}
    </div>
  ),
}));

vi.mock('react-photo-album/masonry.css', () => ({}));

vi.mock('react-modal', () => {
  const MockModal = ({ isOpen, children }) => (isOpen ? <div data-testid="modal">{children}</div> : null);
  MockModal.setAppElement = vi.fn();
  return { default: MockModal };
});

vi.mock('./withRouter', () => ({
  default: (Component) => (props) => <Component {...props} navigate={() => {}} />,
}));

const renderCollection = (params) =>
  render(
    <HashRouter>
      <Collection params={params} />
    </HashRouter>
  );

const renderPhotos = () => renderCollection({ collectionType: 'photos' });

const shownPhotos = () => screen.getAllByRole('img').map((img) => img.alt);

const filterByAlice = () => {
  fireEvent.click(screen.getByText('Select people...'));
  fireEvent.click(screen.getByText('Alice'));
};

describe('Collection photo list', () => {
  beforeEach(() => {
    timelinePhotos.length = 0;
    localStorage.clear();
  });

  it('does not reorder the shared photos_data array', () => {
    const before = photos_data.map((p) => p.slug);

    renderPhotos();

    // Newest first on screen...
    expect(screen.getAllByRole('img').map((img) => img.alt)).toEqual(['newer.jpg', 'older.jpg']);
    // ...but the shared array keeps its order
    expect(photos_data.map((p) => p.slug)).toEqual(before);
  });

  it('keeps the same filtered list across renders that do not change it', () => {
    renderPhotos();
    filterByAlice();
    const filtered = timelinePhotos[timelinePhotos.length - 1];
    expect(filtered.map((p) => p.slug)).toEqual(['newer', 'older']);

    // Closing the dropdown re-renders without changing the filter or the sort
    fireEvent.click(screen.getByText('1 person selected'));

    expect(timelinePhotos[timelinePhotos.length - 1]).toBe(filtered);
  });

  // The cached list must be rebuilt whenever one of its inputs changes

  it('re-sorts when the sort order changes', () => {
    renderPhotos();
    expect(shownPhotos()).toEqual(['newer.jpg', 'older.jpg']);

    fireEvent.change(screen.getByDisplayValue('Newest first'), { target: { value: 'asc' } });

    expect(shownPhotos()).toEqual(['older.jpg', 'newer.jpg']);
  });

  it('drops photos that the people filter removes, and brings them back', () => {
    renderPhotos();
    fireEvent.click(screen.getByText('Select people...'));
    fireEvent.click(screen.getByText('Bob'));

    expect(shownPhotos()).toEqual(['older.jpg']);

    fireEvent.click(screen.getByText('Bob'));

    expect(shownPhotos()).toEqual(['newer.jpg', 'older.jpg']);
  });

  it('shows the photos of a different album after a rerender', () => {
    const { rerender } = renderCollection({ collectionType: 'albums', collection: 'album' });
    expect(shownPhotos()).toEqual(['older.jpg', 'newer.jpg']);

    rerender(
      <HashRouter>
        <Collection params={{ collectionType: 'albums', collection: 'second' }} />
      </HashRouter>
    );

    expect(shownPhotos()).toEqual(['other.jpg']);
  });

  it('does not sort an album like the Photos view when the same photos are shown', () => {
    const { rerender } = renderPhotos();
    expect(shownPhotos()).toEqual(['newer.jpg', 'older.jpg']);

    rerender(
      <HashRouter>
        <Collection params={{ collectionType: 'albums', collection: 'album' }} />
      </HashRouter>
    );

    expect(shownPhotos()).toEqual(['older.jpg', 'newer.jpg']);
  });

  it('does not log while rendering and filtering', () => {
    const log = vi.spyOn(console, 'log').mockImplementation(() => {});
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    try {
      renderPhotos();
      filterByAlice();
      fireEvent.click(screen.getByText('1 person selected'));

      expect(log).not.toHaveBeenCalled();
      expect(warn).not.toHaveBeenCalled();
    } finally {
      log.mockRestore();
      warn.mockRestore();
    }
  });
});
