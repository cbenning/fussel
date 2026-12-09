/**
 * The viewer locks page scrolling while it is open, the same way whether it was
 * opened by a click or by a deep link, without moving the page (#249).
 * This file uses the real react-modal, which needs the #app element.
 */
import React from 'react';
import { render, screen, fireEvent, act } from '@testing-library/react';
import { HashRouter } from 'react-router';

vi.hoisted(() => {
  const app = document.createElement('div');
  app.id = 'app';
  document.body.appendChild(app);
});

import Collection from './Collection';

vi.mock('../gallery.js', () => ({
  albums_data: {
    album: {
      name: 'Album',
      slug: 'album',
      photos: [{ name: 'One', slug: 'one', src: '/one.jpg', srcSet: { '(500, 500)w': '/one-500.jpg' }, width: 4, height: 3 }],
    },
  },
  people_data: {},
  photos_data: [],
  site_data: {},
}));

vi.mock('swiper/react', () => ({
  Swiper: ({ children }) => <div data-testid="swiper">{children}</div>,
  SwiperSlide: ({ children }) => <div data-testid="swiper-slide">{children}</div>,
}));

vi.mock('swiper/modules', () => ({ Keyboard: {}, Pagination: {}, HashNavigation: {}, Navigation: {} }));

vi.mock('react-photo-album', () => ({
  MasonryPhotoAlbum: ({ photos, onClick }) => (
    <div>
      {photos.map((photo, index) => (
        <img key={photo.key} src={photo.src} alt={photo.alt} onClick={() => onClick({ photo, index })} />
      ))}
    </div>
  ),
}));
vi.mock('react-photo-album/masonry.css', () => ({}));

vi.mock('./withRouter', () => ({
  default: (Component) => (props) => <Component {...props} navigate={() => {}} />,
}));

const ALBUM = '/collections/albums/album';
const view = (image) => (
  <HashRouter>
    <Collection params={{ collectionType: 'albums', collection: 'album', image }} />
  </HashRouter>
);
const hashChange = (from, to) =>
  act(() => {
    window.dispatchEvent(
      new HashChangeEvent('hashchange', { oldURL: `http://localhost/#${from}`, newURL: `http://localhost/#${to}` })
    );
  });
const viewerOpen = () => document.querySelector('.ReactModal__Content') !== null;
const locked = () =>
  document.body.classList.contains('ReactModal__Body--open') &&
  document.documentElement.classList.contains('ReactModal__Html--open');

describe('Collection viewer scroll lock', () => {
  it('locks scrolling for a deep link and closes on the back button', () => {
    const { unmount } = render(view('one'));

    expect(viewerOpen()).toBe(true);
    expect(locked()).toBe(true);
    // position: fixed on the body scrolls the page to the top
    expect(document.body).not.toHaveClass('noscroll');

    hashChange(`${ALBUM}/one`, ALBUM);

    expect(viewerOpen()).toBe(false);
    expect(locked()).toBe(false);
    unmount();
  });

  it('locks scrolling for a click and unlocks it on close', () => {
    const { unmount } = render(view(undefined));
    expect(locked()).toBe(false);

    fireEvent.click(screen.getByAltText('One'));
    expect(viewerOpen()).toBe(true);
    expect(locked()).toBe(true);
    expect(document.body).not.toHaveClass('noscroll');

    fireEvent.click(document.querySelector('.modal-close-button'));
    expect(locked()).toBe(false);
    unmount();
  });

  it('does not open the viewer when the hash moves to another collection', () => {
    const { unmount } = render(view(undefined));

    hashChange(ALBUM, '/collections/albums/other');

    expect(viewerOpen()).toBe(false);
    unmount();
  });

  it('stops listening for hash changes after unmount', () => {
    const removed = vi.spyOn(window, 'removeEventListener');
    const { unmount } = render(view('one'));

    unmount();

    expect(removed.mock.calls.map((call) => call[0])).toContain('hashchange');
    removed.mockRestore();
  });
});
