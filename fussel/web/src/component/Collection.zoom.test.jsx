/**
 * Zooming out must keep the pan offset inside the image, and 1x must reset it
 * (#248). The + and - keys zoom, as the button titles say.
 */
import { render, screen, fireEvent } from '@testing-library/react';
import { HashRouter } from 'react-router';
import Collection from './Collection';

vi.mock('../gallery.js', () => ({
  albums_data: {
    album: {
      name: 'Album',
      slug: 'album',
      photos: [
        {
          name: 'Wide',
          slug: 'wide',
          src: '/wide.jpg',
          srcSet: { '(500, 500)w': '/wide-500.jpg' },
          width: 400,
          height: 300
        }
      ]
    }
  },
  people_data: {},
  photos_data: [],
  site_data: {}
}));

vi.mock('swiper/react', () => ({
  Swiper: ({ children }) => <div data-testid="swiper">{children}</div>,
  SwiperSlide: ({ children }) => <div data-testid="swiper-slide">{children}</div>
}));

vi.mock('swiper/modules', () => ({ Keyboard: {}, Pagination: {}, HashNavigation: {}, Navigation: {} }));

vi.mock('react-photo-album', () => ({ MasonryPhotoAlbum: () => null }));
vi.mock('react-photo-album/masonry.css', () => ({}));

vi.mock('react-modal', () => {
  const MockModal = ({ isOpen, children }) => (isOpen ? <div data-testid="modal">{children}</div> : null);
  MockModal.setAppElement = vi.fn();
  return { default: MockModal };
});

vi.mock('./withRouter', () => ({
  default: (Component) => (props) => <Component {...props} navigate={() => {}} />
}));

// jsdom has no layout: give the slide a 400x300 box and the image a 400x300
// layout size that its CSS scale() enlarges, like a browser would.
const scaleOf = (el) => Number((/scale\(([\d.]+)\)/.exec(el.style.transform) || [0, 1])[1]);
const rect = (width, height) => ({ width, height, top: 0, left: 0, right: width, bottom: height, x: 0, y: 0 });

beforeAll(() => {
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(function () {
    if (this.classList.contains('swiper-image')) return rect(400 * scaleOf(this), 300 * scaleOf(this));
    if (this.classList.contains('swiper-slide-content')) return rect(400, 300);
    return rect(0, 0);
  });
  vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockImplementation(function () {
    return this.classList.contains('swiper-image') ? 400 : 0;
  });
  vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockImplementation(function () {
    return this.classList.contains('swiper-image') ? 300 : 0;
  });
});

afterAll(() => vi.restoreAllMocks());

const openViewer = () =>
  render(
    <HashRouter>
      <Collection params={{ collectionType: 'albums', collection: 'album', image: 'wide' }} />
    </HashRouter>
  );

const image = () => document.querySelector('.swiper-image');
const press = (key, times = 1) => {
  for (let i = 0; i < times; i++) fireEvent.keyDown(window, { key });
};
const click = (title, times = 1) => {
  for (let i = 0; i < times; i++) fireEvent.click(screen.getByTitle(title));
};

describe('Collection zoom and pan', () => {
  it('re-clamps the pan when zooming out and resets it at 1x', () => {
    openViewer();

    click('Zoom in (+)', 12); // 4x
    press('ArrowLeft', 20); // pan to the left edge: (1600 - 400) / 2 = 600px
    expect(image().style.transform).toContain('calc(-50% + 600px)');

    click('Zoom out (-)', 11); // 1.25x leaves (500 - 400) / 2 = 50px to pan
    expect(image().style.transform).toContain('scale(1.25)');
    expect(image().style.transform).toContain('calc(-50% + 50px)');

    click('Zoom out (-)'); // 1x
    click('Zoom in (+)');
    expect(image().style.transform).toContain('calc(-50% + 0px)');
  });

  it('re-clamps the vertical pan too', () => {
    openViewer();

    click('Zoom in (+)', 12); // 4x
    press('ArrowUp', 20); // to the top edge: (1200 - 300) / 2 = 450px
    expect(image().style.transform).toContain(', calc(-50% + 450px))');

    click('Zoom out (-)', 11); // 1.25x leaves (375 - 300) / 2 = 37.5px
    expect(image().style.transform).toContain(', calc(-50% + 37.5px))');
  });

  it('zooms with the + and - keys', () => {
    openViewer();

    press('+', 2);
    expect(image().style.transform).toContain('scale(1.5)');

    press('=');
    expect(image().style.transform).toContain('scale(1.75)');

    press('-', 3);
    expect(image()).not.toHaveClass('zoomed');
  });
});
