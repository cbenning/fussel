/**
 * Accessibility tests for the Collection view and photo viewer
 */
import { render, screen, fireEvent, act } from '@testing-library/react';
import { HashRouter } from 'react-router';
import Collection from './Collection';

vi.mock('../gallery.js', () => {
  const beach = {
    name: 'Beach Photo',
    slug: 'beach-photo',
    src: '/beach.jpg',
    thumb: '/beach-500.jpg',
    srcSet: {},
    width: 800,
    height: 600,
    faces: []
  };
  const mountain = {
    name: 'Mountain Photo',
    slug: 'mountain-photo',
    src: '/mountain.jpg',
    thumb: '/mountain-500.jpg',
    srcSet: {},
    width: 800,
    height: 600,
    faces: []
  };
  return {
    albums_data: {
      'vacation-2024': { name: 'Vacation 2024', slug: 'vacation-2024', photos: [beach, mountain] }
    },
    people_data: {
      ada: { name: 'Ada', slug: 'ada', photos: [] }
    },
    photos_data: [beach, mountain],
    site_data: {}
  };
});

vi.mock('swiper/react', () => ({
  Swiper: ({ children, className }) => (
    <div className={className} data-testid="swiper">
      {children}
    </div>
  ),
  SwiperSlide: ({ children }) => <div data-testid="swiper-slide">{children}</div>
}));

vi.mock('swiper/modules', () => ({ Keyboard: {}, Pagination: {}, HashNavigation: {}, Navigation: {} }));

vi.mock('react-photo-album', () => ({
  MasonryPhotoAlbum: () => <div data-testid="photo-album" />
}));

vi.mock('react-photo-album/masonry.css', () => ({}));

// Passes contentLabel through the way react-modal does, as the dialog's aria-label
vi.mock('react-modal', () => {
  const MockModal = ({ isOpen, children, contentLabel }) => {
    if (!isOpen) return null;
    return (
      <div role="dialog" aria-label={contentLabel}>
        {children}
      </div>
    );
  };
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
  renderCollection({ collectionType: 'albums', collection: 'vacation-2024', image: 'beach-photo' });

describe('Collection accessibility', () => {
  beforeEach(() => {
    mockNavigate.mockClear();
  });

  it('gives the viewer close button an accessible name', () => {
    openViewer();
    expect(screen.getByRole('button', { name: 'Close viewer' })).toBeInTheDocument();
  });

  it('labels the viewer dialog', () => {
    openViewer();
    expect(screen.getByRole('dialog', { name: 'Photo viewer' })).toBeInTheDocument();
  });

  it('gives slide images the photo name as alt text', () => {
    openViewer();
    expect(screen.getByAltText('Beach Photo')).toHaveClass('swiper-image');
    expect(screen.getByAltText('Mountain Photo')).toHaveClass('swiper-image');
  });

  it('gives every breadcrumb link an href', () => {
    const { container } = renderCollection({ collectionType: 'albums', collection: 'vacation-2024' });
    const links = container.querySelectorAll('.breadcrumb a');
    expect(links).toHaveLength(2);
    expect(links[0]).toHaveAttribute('href', '#/collections/albums');
    expect(links[1]).toHaveAttribute('href', '#/collections/albums/vacation-2024');
    expect(links[1]).toHaveAttribute('aria-current', 'page');
  });

  describe('people filter dropdown', () => {
    it('reports whether it is expanded', () => {
      renderCollection({ collectionType: 'photos' });
      const trigger = screen.getByRole('button', { name: /Select people/ });
      expect(trigger).toHaveAttribute('aria-expanded', 'false');
      fireEvent.click(trigger);
      expect(trigger).toHaveAttribute('aria-expanded', 'true');
    });

    it('closes on Escape and returns focus to the trigger', () => {
      renderCollection({ collectionType: 'photos' });
      const trigger = screen.getByRole('button', { name: /Select people/ });
      fireEvent.click(trigger);
      const search = screen.getByPlaceholderText('Search people...');
      fireEvent.keyDown(search, { key: 'Escape' });
      expect(screen.queryByPlaceholderText('Search people...')).not.toBeInTheDocument();
      expect(trigger).toHaveAttribute('aria-expanded', 'false');
      expect(trigger).toHaveFocus();
    });

    it('can hold focus itself, so Escape still works after clicking an option', () => {
      renderCollection({ collectionType: 'photos' });
      fireEvent.click(screen.getByRole('button', { name: /Select people/ }));
      const menu = document.querySelector('.people-filter-dropdown-menu');
      expect(menu).toHaveAttribute('tabindex', '-1');
    });
  });

  describe('panning a zoomed photo', () => {
    const zoomIn = () => {
      openViewer();
      fireEvent.click(screen.getByTitle('Zoom in (+)'));
      return screen.getByAltText('Beach Photo');
    };

    it('stops the browser from handling touch gestures on the zoomed image', () => {
      const image = zoomIn();
      expect(image).toHaveClass('zoomed');
      expect(image.style.touchAction).toBe('none');
      // Drags can also start on the area around the image
      expect(image.closest('.swiper-slide-content').style.touchAction).toBe('none');
    });

    it('ends the drag when the pointer is cancelled', () => {
      const image = zoomIn();
      fireEvent.pointerDown(image, { clientX: 100, clientY: 100 });
      // While dragging the image follows the pointer with no transition
      expect(image.style.transition).toBe('none');

      act(() => {
        document.dispatchEvent(new Event('pointercancel'));
      });
      expect(image.style.transition).not.toBe('none');

      // A later move must not pan the image
      const transform = image.style.transform;
      fireEvent.pointerMove(document, { clientX: 300, clientY: 300 });
      expect(image.style.transform).toBe(transform);
    });
  });
});
