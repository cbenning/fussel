/**
 * Photo slugs are unique only within an album (#245). Collection.slugs.test.jsx
 * mocks Swiper and the router, which hides how Swiper's hash navigation picks a
 * slide when two share a URL, so this runs the real App, router, Swiper and
 * react-modal. Only the grid is replaced, and Swiper is given a size and its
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
  const photo = (albumSlug, slug) => ({
    name: `${slug}.jpg`,
    slug,
    src: `/${albumSlug}/${slug}.jpg`,
    srcSet: { '(500, 500)w': `/${albumSlug}/${slug}-500.jpg` },
    width: 100,
    height: 100,
    faces: [],
  });
  return {
    site_data: { site_name: 'Test', albums_enabled: true, people_enabled: true, photos_enabled: true },
    albums_data: {},
    people_data: {
      both: {
        name: 'Both',
        slug: 'both',
        photos: [photo('a', 'img-0000'), photo('a', 'img-0001'), photo('b', 'img-0001'), photo('b', 'img-0002')],
      },
    },
    photos_data: [],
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

// Long enough for the router, hashchange and Swiper's frames. Not inside act(),
// which would hold back the router's rendering.
const wait = () => new Promise((resolve) => setTimeout(resolve, 150));

const settle = async () => {
  await wait();
  const wrapper = document.querySelector('.swiper-wrapper');
  if (wrapper) {
    fireEvent(wrapper, new Event('transitionend'));
    await wait();
  }
};

const openPeopleView = async () => {
  window.location.hash = '#/collections/people/both';
  render(
    <HashRouter>
      <App />
    </HashRouter>
  );
  await settle();
};

const openPhoto = async (index) => {
  fireEvent.click(screen.getAllByTestId('grid-photo')[index]);
  await settle();
};

const activeImage = () => document.querySelector('.swiper-slide-active .swiper-image')?.getAttribute('src');
const counter = () => document.querySelector('.photo-counter')?.textContent;

describe('Viewer in a people view with two photos of the same slug', () => {
  let actEnvironment;
  beforeAll(() => {
    actEnvironment = globalThis.IS_REACT_ACT_ENVIRONMENT;
    globalThis.IS_REACT_ACT_ENVIRONMENT = false;
  });
  afterAll(() => {
    globalThis.IS_REACT_ACT_ENVIRONMENT = actEnvironment;
  });

  afterEach(async () => {
    cleanup();
    window.location.hash = '';
    await settle();
    localStorage.clear();
    vi.restoreAllMocks();
  });

  beforeEach(() => {
    vi.spyOn(console, 'log').mockImplementation(() => {});
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(800);
    vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(600);
  });

  it.each([
    [1, '/a/img-0001.jpg', '2 / 4'],
    [2, '/b/img-0001.jpg', '3 / 4'],
    [3, '/b/img-0002.jpg', '4 / 4'],
  ])('opens the clicked grid photo (index %i)', async (index, src, position) => {
    await openPeopleView();

    await openPhoto(index);

    expect(activeImage()).toBe(src);
    expect(counter()).toBe(position);
  });

  it('opens the clicked photo again after the viewer was closed', async () => {
    await openPeopleView();
    await openPhoto(1);
    fireEvent.click(document.querySelector('.modal-close-button'));
    await settle();

    await openPhoto(2);

    expect(activeImage()).toBe('/b/img-0001.jpg');
    expect(counter()).toBe('3 / 4');
  });

  it('moves between the photos that share a slug', async () => {
    await openPeopleView();
    await openPhoto(2);

    fireEvent.click(document.querySelector('.swiper-button-prev'));
    await settle();
    expect(activeImage()).toBe('/a/img-0001.jpg');
    expect(counter()).toBe('2 / 4');

    fireEvent.click(document.querySelector('.swiper-button-next'));
    await settle();
    expect(activeImage()).toBe('/b/img-0001.jpg');
    expect(counter()).toBe('3 / 4');
  });
});
