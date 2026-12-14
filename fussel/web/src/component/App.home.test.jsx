/**
 * With albums disabled the Photos view is the home page, and Back must close its
 * photo viewer. The viewer closes by matching the Photos URL, so this runs the
 * real App, router, Collection, Swiper and react-modal; App.routes.test.jsx
 * mocks them. Only the grid is replaced, and Swiper is given a size and its
 * transitionend events, which jsdom (having no layout) never produces.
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
  const photo = (slug, date) => ({
    name: `${slug}.jpg`,
    slug,
    albumSlug: 'a',
    src: `/a/${slug}.jpg`,
    srcSet: { '(500, 500)w': `/a/${slug}-500.jpg` },
    width: 100,
    height: 100,
    date,
    faces: [],
  });
  return {
    site_data: { site_name: 'Test', albums_enabled: false, people_enabled: false, photos_enabled: true },
    albums_data: {},
    people_data: {},
    photos_data: [photo('one', '2024-01-02T00:00:00'), photo('two', '2024-01-01T00:00:00')],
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

// Long enough for the router, hashchange and Swiper's frames. Not inside act(),
// which would hold back rendering until after the hashchange.
const wait = () => new Promise((resolve) => setTimeout(resolve, 150));

const settle = async () => {
  await wait();
  const wrapper = document.querySelector('.swiper-wrapper');
  if (wrapper) {
    fireEvent(wrapper, new Event('transitionend'));
    await wait();
  }
};

const viewerImage = () => document.querySelector('.swiper-slide-active .swiper-image')?.getAttribute('src') ?? null;

describe('Home page when albums are disabled', () => {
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
  });

  afterEach(async () => {
    cleanup();
    window.location.hash = '';
    await wait();
    localStorage.clear();
    // Collection leaves its hashchange listener behind when it unmounts
    hashListeners.splice(0).forEach((listener) => window.removeEventListener('hashchange', listener));
    document.body.className = '';
    vi.restoreAllMocks();
  });

  it.each([
    ['', 0],
    ['', 1],
    ['#/', 0],
    ['#/', 1],
  ])('closes the viewer on Back (home opened with fragment "%s", photo %i)', async (hash, index) => {
    window.history.pushState(null, '', `${window.location.pathname}${hash}`);
    render(
      <HashRouter>
        <App />
      </HashRouter>
    );
    await settle();

    fireEvent.click(screen.getAllByTestId('grid-photo')[index]);
    await settle();
    const slug = ['one', 'two'][index];
    expect(viewerImage()).toBe(`/a/${slug}.jpg`);

    window.history.back();
    await settle();

    expect(viewerImage()).toBeNull();
    expect(window.location.hash).toBe('#/collections/photos');
    expect(screen.getAllByTestId('grid-photo')).toHaveLength(2);
    expect(document.body).not.toHaveClass('ReactModal__Body--open');
  });
});
