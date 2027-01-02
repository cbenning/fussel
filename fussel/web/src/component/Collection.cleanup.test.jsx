/**
 * Robustness tests for the Collection view: history entries, timers on unmount,
 * blocked localStorage, people filter styling and zoomed-photo panning
 */
import { render, screen, fireEvent, act } from '@testing-library/react';
import { HashRouter } from 'react-router';
import Collection from './Collection';
import FaceTagOverlay from './FaceTagOverlay';
import TimelineScrollbar from './TimelineScrollbar';

const swiperProps = vi.hoisted(() => ({ current: null }));

vi.mock('../gallery.js', () => {
  const beach = {
    name: 'Beach Photo',
    slug: 'beach-photo',
    albumSlug: 'vacation-2024',
    src: '/beach.jpg',
    thumb: '/beach-500.jpg',
    srcSet: {},
    width: 800,
    height: 600,
    date: '2024-06-01T10:00:00',
    faces: [{ name: 'Ada', slug: 'ada', geometry: { x: 0.5, y: 0.5, w: 0.1, h: 0.1 } }]
  };
  return {
    albums_data: {
      'vacation-2024': { name: 'Vacation 2024', slug: 'vacation-2024', photos: [beach] }
    },
    people_data: {
      ada: { name: 'Ada', slug: 'ada', photos: [{ slug: 'beach-photo' }] },
      bob: { name: 'Bob', slug: 'bob', photos: [] }
    },
    photos_data: [beach],
    site_data: { albums_enabled: true }
  };
});

vi.mock('swiper/react', () => ({
  Swiper: (props) => {
    swiperProps.current = props;
    return <div data-testid="swiper">{props.children}</div>;
  },
  SwiperSlide: ({ children }) => <div data-testid="swiper-slide">{children}</div>
}));

vi.mock('swiper/modules', () => ({ Keyboard: {}, Pagination: {}, HashNavigation: {}, Navigation: {} }));

vi.mock('react-photo-album', () => ({
  MasonryPhotoAlbum: () => <div data-testid="photo-album" />
}));

vi.mock('react-photo-album/masonry.css', () => ({}));

vi.mock('react-modal', () => {
  const MockModal = ({ isOpen, children }) => (isOpen ? <div data-testid="modal">{children}</div> : null);
  MockModal.setAppElement = vi.fn();
  return { default: MockModal };
});

const mockNavigate = vi.fn();
vi.mock('./withRouter', () => ({
  default: (Component) =>
    function WrappedComponent(props) {
      return <Component {...props} navigate={mockNavigate} />;
    }
}));

const renderCollection = (params) =>
  render(
    <HashRouter>
      <Collection params={params} />
    </HashRouter>
  );

const openViewer = () =>
  renderCollection({ collectionType: 'photos', albumSlug: 'vacation-2024', image: 'beach-photo' });

const FAKE_ALL = { toFake: ['setTimeout', 'clearTimeout', 'requestAnimationFrame', 'cancelAnimationFrame'] };

describe('Collection robustness', () => {
  beforeEach(() => {
    mockNavigate.mockClear();
    localStorage.clear();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('replaces the history entry when the slide changes instead of pushing one per slide', () => {
    openViewer();
    expect(swiperProps.current.hashNavigation).toMatchObject({ replaceState: true });
  });

  describe('links that leave the viewer replace the photo history entry', () => {
    it('album link in the info panel', () => {
      vi.useFakeTimers(FAKE_ALL);
      openViewer();
      fireEvent.click(screen.getByTitle('Toggle photo info'));
      fireEvent.click(screen.getByText('Vacation 2024'));
      act(() => vi.runAllTimers());
      expect(mockNavigate.mock.calls).toEqual([['/collections/albums/vacation-2024', { replace: true }]]);
      expect(screen.queryByTestId('modal')).not.toBeInTheDocument();
    });

    it('person link in the info panel', () => {
      vi.useFakeTimers(FAKE_ALL);
      openViewer();
      fireEvent.click(screen.getByTitle('Toggle photo info'));
      fireEvent.click(screen.getByText('Ada'));
      act(() => vi.runAllTimers());
      expect(mockNavigate.mock.calls).toEqual([['/collections/people/ada', { replace: true }]]);
    });

    it('face tag label', () => {
      const onLeaveViewer = vi.fn();
      const navigate = vi.fn();
      const { faces } = { faces: [{ name: 'Ada', slug: 'ada', geometry: { x: 0.5, y: 0.5, w: 0.1, h: 0.1 } }] };
      render(
        <FaceTagOverlay
          faces={faces}
          imageRef={{}}
          containerRef={{}}
          originalWidth={800}
          originalHeight={600}
          navigate={navigate}
          onLeaveViewer={onLeaveViewer}
        />
      );
      fireEvent.click(screen.getByText('Ada'));
      expect(onLeaveViewer.mock.calls).toEqual([['/collections/people/ada']]);
      expect(navigate).not.toHaveBeenCalled();
    });
  });

  describe('pending timers and animation frames are cancelled on unmount', () => {
    it('FaceTagOverlay', () => {
      vi.useFakeTimers(FAKE_ALL);
      const { unmount } = render(
        <FaceTagOverlay
          faces={[{ name: 'Ada', slug: 'ada', geometry: { x: 0.5, y: 0.5, w: 0.1, h: 0.1 } }]}
          imageRef={{}}
          containerRef={{}}
          originalWidth={800}
          originalHeight={600}
        />
      );
      expect(vi.getTimerCount()).toBeGreaterThan(0);
      unmount();
      expect(vi.getTimerCount()).toBe(0);
    });

    it('TimelineScrollbar', () => {
      vi.useFakeTimers(FAKE_ALL);
      const { unmount } = render(<TimelineScrollbar photos={[]} sortOrder="desc" headerHeight={0} />);
      expect(vi.getTimerCount()).toBeGreaterThan(0);
      unmount();
      expect(vi.getTimerCount()).toBe(0);
    });

    it('Collection, after a slide image loads with face tags on', () => {
      localStorage.setItem('fussel_showFaceTags', 'true');
      vi.useFakeTimers(FAKE_ALL);
      const { unmount } = openViewer();
      fireEvent.load(screen.getByTitle('Beach Photo'));
      expect(vi.getTimerCount()).toBeGreaterThan(0);
      unmount();
      expect(vi.getTimerCount()).toBe(0);
    });
  });

  describe('blocked localStorage', () => {
    beforeEach(() => {
      const blocked = () => {
        throw new DOMException('The operation is insecure.', 'SecurityError');
      };
      vi.spyOn(Storage.prototype, 'getItem').mockImplementation(blocked);
      vi.spyOn(Storage.prototype, 'setItem').mockImplementation(blocked);
    });

    it('still renders the view with default settings', () => {
      renderCollection({ collectionType: 'photos' });
      expect(screen.getByRole('button', { name: 'Newest first' })).toHaveAttribute('aria-pressed', 'true');
    });

    it('still toggles settings in the viewer', () => {
      openViewer();
      fireEvent.click(screen.getByTitle('Toggle photo info'));
      expect(screen.getByText('Info')).toBeInTheDocument();
      fireEvent.click(screen.getByRole('button', { name: 'Oldest first' }));
      expect(screen.getByRole('button', { name: 'Oldest first' })).toHaveAttribute('aria-pressed', 'true');
    });
  });

  it('styles the people filter with classes instead of inline colours', () => {
    const { container } = renderCollection({ collectionType: 'photos' });
    const trigger = container.querySelector('.people-filter-trigger');
    expect(trigger).not.toHaveAttribute('style');
    fireEvent.click(trigger);

    const menu = container.querySelector('.people-filter-dropdown-menu');
    expect(menu).not.toHaveAttribute('style');
    expect(container.querySelector('.people-filter-search')).not.toHaveAttribute('style');

    const option = screen.getByText('Ada').closest('.people-filter-option');
    expect(option).not.toHaveAttribute('style');
    expect(option).not.toHaveClass('is-selected');
    fireEvent.click(option);
    expect(screen.getByText('Ada').closest('.people-filter-option')).toHaveClass('is-selected');
  });

  describe('panning a zoomed photo', () => {
    const zoomIn = () => {
      openViewer();
      fireEvent.click(screen.getByTitle('Zoom in (+)'));
      const image = screen.getByTitle('Beach Photo');
      // jsdom has no layout: at 1.25x, make the image 500px larger than its container on each side
      Object.defineProperty(image, 'offsetWidth', { value: 1600 });
      Object.defineProperty(image, 'offsetHeight', { value: 1600 });
      image.parentElement.getBoundingClientRect = () => ({ width: 1000, height: 1000, top: 0, left: 0 });
      return image;
    };

    it('pans with the arrow keys', () => {
      const image = zoomIn();
      fireEvent.keyDown(window, { key: 'ArrowLeft' });
      fireEvent.keyDown(window, { key: 'ArrowUp' });
      expect(image.style.transform).toContain('translate(calc(-50% + 50px), calc(-50% + 50px))');
      fireEvent.keyDown(window, { key: 'ArrowRight' });
      fireEvent.keyDown(window, { key: 'ArrowRight' });
      fireEvent.keyDown(window, { key: 'ArrowDown' });
      fireEvent.keyDown(window, { key: 'ArrowDown' });
      expect(image.style.transform).toContain('translate(calc(-50% - 50px), calc(-50% - 50px))');
    });

    it('stops dragging at the edge of the image', () => {
      const image = zoomIn();
      fireEvent.pointerDown(image, { clientX: 100, clientY: 100 });
      fireEvent.pointerMove(document, { clientX: 5000, clientY: -5000 });
      expect(image.style.transform).toContain('translate(calc(-50% + 500px), calc(-50% - 500px))');
    });

    it('pans by dragging, once per pointer move', () => {
      const image = zoomIn();
      fireEvent.pointerDown(image, { clientX: 100, clientY: 100 });
      fireEvent.pointerMove(document, { clientX: 140, clientY: 130 });
      expect(image.style.transform).toContain('translate(calc(-50% + 40px), calc(-50% + 30px))');
      fireEvent.pointerUp(document);
      fireEvent.pointerMove(document, { clientX: 300, clientY: 300 });
      expect(image.style.transform).toContain('translate(calc(-50% + 40px), calc(-50% + 30px))');
    });
  });
});
