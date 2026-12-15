/**
 * Following a link out of the photo viewer, then pressing Back, must not land on
 * a photo URL with no viewer. This depends on the real history, so it runs the
 * real App, router, Swiper and react-modal. Only the grid is replaced, and
 * Swiper and the photos are given a size, which jsdom (having no layout) lacks.
 */
import { useLayoutEffect } from 'react';
import { render, screen, fireEvent, cleanup, waitFor } from '@testing-library/react';
import { HashRouter, useLocation } from 'react-router';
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
    faces: [{ name: 'Ada', slug: 'ada', geometry: { x: 0.5, y: 0.5, w: 0.1, h: 0.1 } }]
  });
  return {
    site_data: { site_name: 'Test', albums_enabled: true, people_enabled: true, photos_enabled: true },
    albums_data: { trip: { name: 'Trip', slug: 'trip', photos: [photo('one'), photo('two')] } },
    people_data: { ada: { name: 'Ada', slug: 'ada', photos: [photo('two')] } },
    photos_data: [photo('one'), photo('two')]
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
  )
}));

vi.mock('react-photo-album/masonry.css', () => ({}));

// Records the path the router has rendered, so the test can tell when it has caught up
// with the address bar.
function RenderedPath() {
  const { pathname } = useLocation();
  useLayoutEffect(() => {
    document.body.dataset.renderedPath = pathname;
  });
  return null;
}

// jsdom fires popstate and hashchange back to back. Browsers queue hashchange as
// a later task, after the router has already rendered the new URL. A fixed delay
// is not enough on a slow machine, so wait until the router has rendered it.
// The timers are kept so a test that ends while one is waiting (the reset to an empty
// hash in afterEach never gets rendered) cannot leave it running after the test file,
// where `document` no longer exists.
const pendingTimers = new Set();
const later = (fn, ms) => {
  const id = setTimeout(() => {
    pendingTimers.delete(id);
    fn();
  }, ms);
  pendingTimers.add(id);
};

const queueHashChange = (event) => {
  if (event.queued) return;
  event.stopImmediatePropagation();
  const { oldURL, newURL } = event;
  const path = newURL.split('#')[1];
  const deadline = Date.now() + 5000;
  const dispatch = () => {
    if (document.body.dataset.renderedPath !== path && Date.now() < deadline) {
      later(dispatch, 5);
      return;
    }
    const queued = new HashChangeEvent('hashchange', { oldURL, newURL });
    queued.queued = true;
    window.dispatchEvent(queued);
  };
  later(dispatch, 0);
};

// Waits for something that has to happen: the router, hashchange, Swiper's frames and
// the face overlay take as long as the machine needs. Never inside act(), which would
// hold back rendering until after the hashchange.
const until = (check) => waitFor(check, { timeout: 5000 });

// Gives something that must NOT happen (a viewer that reopens) time to show up.
// Only used after an `until`, so a slow machine can at worst miss a regression, not
// report a failure that is not there.
const settle = () => new Promise((resolve) => setTimeout(resolve, 150));

const go = async (delta, hash) => {
  window.history.go(delta);
  await until(() => expect(window.location.hash).toBe(hash));
  await settle();
};

const viewerImage = () => document.querySelector('.swiper-slide-active .swiper-image');

const openSecondPhoto = async (start) => {
  window.history.pushState(null, '', `#${start}`);
  render(
    <HashRouter>
      <RenderedPath />
      <App />
    </HashRouter>
  );
  await until(() => expect(screen.getAllByTestId('grid-photo')).toHaveLength(2));
  fireEvent.click(screen.getAllByTestId('grid-photo')[1]);
  await until(() => expect(viewerImage()).toHaveAttribute('src', '/trip/two.jpg'));
};

const clickInfoLink = (name) => {
  fireEvent.click(screen.getByTitle('Toggle photo info'));
  fireEvent.click(screen.getByRole('link', { name }));
};

const clickFaceTag = async () => {
  fireEvent.click(screen.getByTitle('Toggle face tags'));
  fireEvent.load(viewerImage());
  await until(() => expect(document.querySelector('.face-tag-label')).not.toBeNull());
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
    pendingTimers.forEach(clearTimeout);
    pendingTimers.clear();
    localStorage.clear();
    // Collection leaves its hashchange listener behind when it unmounts
    for (const listener of hashListeners.splice(0)) window.removeEventListener('hashchange', listener);
    document.body.className = '';
    delete document.body.dataset.renderedPath;
    vi.restoreAllMocks();
  });

  it.each([
    [
      'person link in the info panel',
      '/collections/albums/trip',
      () => clickInfoLink('Ada'),
      '#/collections/people/ada'
    ],
    ['face tag label', '/collections/albums/trip', clickFaceTag, '#/collections/people/ada'],
    ['album link in the info panel', '/collections/photos', () => clickInfoLink('Trip'), '#/collections/albums/trip']
  ])('returns to the grid after the %s', async (_, start, follow, target) => {
    await openSecondPhoto(start);

    await follow();
    await until(() => {
      expect(window.location.hash).toBe(target);
      expect(viewerImage()).toBeNull();
    });
    await settle();

    await go(-1, `#${start}`);

    await until(() => expect(screen.getAllByTestId('grid-photo')).toHaveLength(2));
    expect(viewerImage()).toBeNull();
    await until(() => expect(document.body).not.toHaveClass('ReactModal__Body--open'));

    await go(1, target);

    expect(viewerImage()).toBeNull();
  });
});
