/**
 * Following a link out of the photo viewer, then pressing Back, must not land on
 * a photo URL with no viewer. This depends on the real history, so it runs the
 * real App, router, Swiper and react-modal. Only the grid is replaced, and
 * Swiper and the photos are given a size, which jsdom (having no layout) lacks.
 */
import React from 'react';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { HashRouter } from 'react-router';
import App from './App';

vi.hoisted(() => {
  // react-modal looks the app element up when Collection is imported
  const app = document.createElement('div');
  app.id = 'app';
  document.body.appendChild(app);
});

vi.mock('../gallery.js', () => {
  const photo = (slug) => ({
    name: `${slug}.jpg`,
    slug,
    albumSlug: 'trip',
    src: `/trip/${slug}.jpg`,
    thumb: `/trip/${slug}-500.jpg`,
    srcSet: {},
    width: 800,
    height: 600,
    date: '2024-01-01T00:00:00',
    faces: [{ name: 'Ada', slug: 'ada', geometry: { x: 0.5, y: 0.5, w: 0.1, h: 0.1 } }],
  });
  return {
    site_data: { site_name: 'Test', albums_enabled: true, people_enabled: true, photos_enabled: true },
    albums_data: { trip: { name: 'Trip', slug: 'trip', photos: [photo('one'), photo('two')] } },
    people_data: { ada: { name: 'Ada', slug: 'ada', photos: [photo('two')] } },
    photos_data: [photo('one'), photo('two')],
  };
});

vi.mock('react-photo-album', () => ({
  MasonryPhotoAlbum: ({ photos, onClick }) => (
    <div>
      {photos.map((photo, index) => (
        <button key={photo.key} data-testid="grid-photo" onClick={() => onClick({ photo, index })}>
          {photo.alt}
        </button>
      ))}
    </div>
  ),
}));

vi.mock('react-photo-album/masonry.css', () => ({}));

// jsdom fires popstate and hashchange back to back. Browsers queue hashchange as
// a later task, after the router has already rendered the new URL.
const queueHashChange = (event) => {
  if (event.queued) return;
  event.stopImmediatePropagation();
  const { oldURL, newURL } = event;
  setTimeout(() => {
    const later = new HashChangeEvent('hashchange', { oldURL, newURL });
    later.queued = true;
    window.dispatchEvent(later);
  });
};

// Long enough for the router, hashchange, Swiper's frames and the face overlay.
// Not inside act(), which would hold back rendering until after the hashchange.
const settle = () => new Promise((resolve) => setTimeout(resolve, 150));

const go = async (delta) => {
  window.history.go(delta);
  await settle();
};

const viewerImage = () => document.querySelector('.swiper-slide-active .swiper-image');

const openSecondPhoto = async (start) => {
  window.history.pushState(null, '', `#${start}`);
  render(
    <HashRouter>
      <App />
    </HashRouter>
  );
  await settle();
  fireEvent.click(screen.getAllByTestId('grid-photo')[1]);
  await settle();
  expect(viewerImage()).toHaveAttribute('src', '/trip/two.jpg');
};

const clickInfoLink = (name) => {
  fireEvent.click(screen.getByTitle('Toggle photo info'));
  fireEvent.click(screen.getByRole('link', { name }));
};

const clickFaceTag = async () => {
  fireEvent.click(screen.getByTitle('Toggle face tags'));
  fireEvent.load(viewerImage());
  await settle();
  fireEvent.click(document.querySelector('.face-tag-label'));
};

describe('Back after following a link out of the viewer', () => {
  let actEnvironment;
  beforeAll(() => {
    actEnvironment = globalThis.IS_REACT_ACT_ENVIRONMENT;
    globalThis.IS_REACT_ACT_ENVIRONMENT = false;
    window.addEventListener('hashchange', queueHashChange, true);
  });
  afterAll(() => {
    globalThis.IS_REACT_ACT_ENVIRONMENT = actEnvironment;
    window.removeEventListener('hashchange', queueHashChange, true);
  });

  const hashListeners = [];

  beforeEach(() => {
    const addEventListener = window.addEventListener.bind(window);
    vi.spyOn(window, 'addEventListener').mockImplementation((type, listener, options) => {
      if (type === 'hashchange') hashListeners.push(listener);
      addEventListener(type, listener, options);
    });
    vi.spyOn(console, 'log').mockImplementation(() => {});
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(800);
    vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(600);
    vi.spyOn(HTMLImageElement.prototype, 'complete', 'get').mockReturnValue(true);
    vi.spyOn(HTMLImageElement.prototype, 'naturalWidth', 'get').mockReturnValue(800);
    vi.spyOn(HTMLImageElement.prototype, 'naturalHeight', 'get').mockReturnValue(600);
  });

  afterEach(async () => {
    cleanup();
    window.location.hash = '';
    await settle();
    localStorage.clear();
    // Collection leaves its hashchange listener behind when it unmounts
    hashListeners.splice(0).forEach((listener) => window.removeEventListener('hashchange', listener));
    document.body.className = '';
    vi.restoreAllMocks();
  });

  it.each([
    ['person link in the info panel', '/collections/albums/trip', () => clickInfoLink('Ada'), '#/collections/people/ada'],
    ['face tag label', '/collections/albums/trip', clickFaceTag, '#/collections/people/ada'],
    ['album link in the info panel', '/collections/photos', () => clickInfoLink('Trip'), '#/collections/albums/trip'],
  ])('returns to the grid after the %s', async (_, start, follow, target) => {
    await openSecondPhoto(start);

    await follow();
    await settle();
    expect(window.location.hash).toBe(target);
    expect(viewerImage()).toBeNull();

    await go(-1);

    expect(window.location.hash).toBe(`#${start}`);
    expect(viewerImage()).toBeNull();
    expect(screen.getAllByTestId('grid-photo')).toHaveLength(2);
    expect(document.body).not.toHaveClass('noscroll');

    await go(1);

    expect(window.location.hash).toBe(target);
    expect(viewerImage()).toBeNull();
  });
});
