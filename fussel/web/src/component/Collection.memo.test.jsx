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
  const photo = (slug, date) => ({
    name: `${slug}.jpg`,
    slug,
    albumSlug: 'album',
    src: `/album/${slug}.jpg`,
    srcSet: { '(500, 500)w': `/album/${slug}-500.jpg` },
    width: 100,
    height: 100,
    date,
    faces: [alice],
  });
  const older = photo('older', '2024-01-01T00:00:00');
  const newer = photo('newer', '2024-06-01T00:00:00');
  return {
    albums_data: { album: { name: 'Album', slug: 'album', photos: [older, newer] } },
    people_data: { alice: { name: 'Alice', slug: 'alice', photos: [older, newer] } },
    photos_data: [older, newer],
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

const renderPhotos = () =>
  render(
    <HashRouter>
      <Collection params={{ collectionType: 'photos' }} />
    </HashRouter>
  );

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
