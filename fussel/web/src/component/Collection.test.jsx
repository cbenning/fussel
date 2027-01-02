/**
 * Tests for Collection component
 */
import React from 'react';
import { render, screen, fireEvent, act } from '@testing-library/react';
import { HashRouter } from 'react-router';
import Collection from './Collection';
import { albums_data } from '../gallery.js';

// Mock data imports
vi.mock('../gallery.js', () => ({
  albums_data: {
    'vacation-2024': {
      name: 'Vacation 2024',
      slug: 'vacation-2024',
      photos: [
        {
          name: 'Beach Photo',
          slug: 'beach-photo',
          src: '/path/to/beach.jpg',
          width: 1600,
          height: 1200,
          originalSrc: '/path/to/original_beach.jpg',
          // Built with custom gallery.photo_sizes, so there is no 500px size
          thumb: '/path/to/beach-320.jpg',
          srcSet: { '320w': '/path/to/beach-320.jpg', '1200w': '/path/to/beach.jpg' }
        },
        {
          name: 'Mountain Photo',
          slug: 'mountain-photo',
          src: '/path/to/mountain.jpg',
          width: 1200,
          height: 1600,
          thumb: '/path/to/mountain-500.jpg'
          // No srcSet: the grid must not depend on it
        }
      ]
    },
    'big-album': {
      name: 'Big Album',
      slug: 'big-album',
      photos: Array.from({ length: 200 }, (_, i) => ({
        name: `Photo ${i}`,
        slug: `photo-${i}`,
        src: `/path/to/photo-${i}.jpg`,
        width: 1600,
        height: 1200,
        srcSet: { '(500, 500)w': `/path/to/photo-${i}-500.jpg` }
      }))
    }
  },
  people_data: {
    'john-doe': {
      name: 'John Doe',
      slug: 'john-doe',
      photos: []
    }
  },
  photos_data: [],
  site_data: { allow_download: true }
}));

// Mock Swiper
// What the mocked Swiper reports: the slide it starts on, and the slide-change callback to call
const swiperState = vi.hoisted(() => ({ activeIndex: 0, onSlideChange: null }));

vi.mock('swiper/react', () => ({
  Swiper: ({ children, className, pagination, onSwiper, onSlideChange }) => {
    swiperState.onSlideChange = onSlideChange;
    // Like the real Swiper, hand the instance to onSwiper once mounted.
    React.useEffect(() => {
      onSwiper?.({ slideTo() {}, slides: [], activeIndex: swiperState.activeIndex });
    }, []);
    return (
      <div className={className} data-testid="swiper" data-pagination={pagination?.type}>
        {children}
      </div>
    );
  },
  SwiperSlide: ({ children, slug, 'data-hash': dataHash }) => (
    <div data-testid="swiper-slide" data-slug={slug} data-hash={dataHash}>
      {children}
    </div>
  )
}));

vi.mock('swiper/modules', () => ({
  Keyboard: {},
  Pagination: {},
  HashNavigation: {},
  Navigation: {}
}));

// react-photo-album is not mocked: a mock that accepts any prop hid that the
// v2 renderPhoto prop was ignored by v3 (#237). It only needs a container width,
// which jsdom reports as 0.
Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, get: () => 1000 });

vi.mock('react-photo-album/masonry.css', () => ({}));

// Mock react-modal
vi.mock('react-modal', () => {
  const MockModal = ({ isOpen, children, onRequestClose, style }) => {
    if (!isOpen) return null;
    return (
      <div data-testid="modal" onClick={onRequestClose} style={style}>
        {children}
      </div>
    );
  };
  MockModal.setAppElement = vi.fn();
  return { default: MockModal };
});

// Mock withRouter
const mockNavigate = vi.fn();
vi.mock('./withRouter', () => ({
  default: (Component) => {
    return function WrappedComponent(props) {
      const mockParams = props.params || { collectionType: 'albums', collection: 'vacation-2024' };
      return <Component {...props} params={mockParams} navigate={mockNavigate} />;
    };
  }
}));

describe('Collection', () => {
  const originalLocation = window.location;

  beforeEach(() => {
    mockNavigate.mockClear();
    // Reset window.location.hash
    delete window.location;
    window.location = { hash: '' };
  });

  afterEach(() => {
    window.location = originalLocation;
  });

  it('should render collection title', () => {
    render(
      <HashRouter>
        <Collection params={{ collectionType: 'albums', collection: 'vacation-2024' }} />
      </HashRouter>
    );

    expect(screen.getByText('Vacation 2024')).toBeInTheDocument();
  });

  it('should render breadcrumb navigation', () => {
    render(
      <HashRouter>
        <Collection params={{ collectionType: 'albums', collection: 'vacation-2024' }} />
      </HashRouter>
    );

    const albumsLink = screen.getByText('Albums');
    expect(albumsLink).toBeInTheDocument();
    expect(albumsLink.closest('a')).toHaveAttribute('href', '#/collections/albums');
  });

  it('should render photos in masonry layout', () => {
    render(
      <HashRouter>
        <Collection params={{ collectionType: 'albums', collection: 'vacation-2024' }} />
      </HashRouter>
    );

    const beachImage = screen.getByAltText('Beach Photo');
    expect(beachImage).toBeInTheDocument();
    expect(beachImage).toHaveAttribute('src', '/path/to/beach-320.jpg');

    const mountainImage = screen.getByAltText('Mountain Photo');
    expect(mountainImage).toBeInTheDocument();
  });

  it('uses the thumb field for grid thumbnails whatever the photo sizes', () => {
    render(
      <HashRouter>
        <Collection params={{ collectionType: 'albums', collection: 'vacation-2024' }} />
      </HashRouter>
    );

    expect(screen.getByAltText('Beach Photo')).toHaveAttribute('src', '/path/to/beach-320.jpg');
    expect(screen.getByAltText('Mountain Photo')).toHaveAttribute('src', '/path/to/mountain-500.jpg');
  });

  it('should open modal when photo is clicked', () => {
    render(
      <HashRouter>
        <Collection params={{ collectionType: 'albums', collection: 'vacation-2024' }} />
      </HashRouter>
    );

    const beachImage = screen.getByAltText('Beach Photo');
    fireEvent.click(beachImage);

    expect(mockNavigate).toHaveBeenCalledWith('/collections/albums/vacation-2024/beach-photo');
  });

  it('should render modal when image param is provided', () => {
    render(
      <HashRouter>
        <Collection
          params={{
            collectionType: 'albums',
            collection: 'vacation-2024',
            image: 'beach-photo'
          }}
        />
      </HashRouter>
    );

    const modal = screen.getByTestId('modal');
    expect(modal).toBeInTheDocument();
  });

  it('should render Swiper in modal when open', () => {
    render(
      <HashRouter>
        <Collection
          params={{
            collectionType: 'albums',
            collection: 'vacation-2024',
            image: 'beach-photo'
          }}
        />
      </HashRouter>
    );

    const swiper = screen.getByTestId('swiper');
    expect(swiper).toBeInTheDocument();

    const slides = screen.getAllByTestId('swiper-slide');
    expect(slides.length).toBeGreaterThan(0);
  });

  it('should close modal when close button is clicked', () => {
    render(
      <HashRouter>
        <Collection
          params={{
            collectionType: 'albums',
            collection: 'vacation-2024',
            image: 'beach-photo'
          }}
        />
      </HashRouter>
    );

    const closeButton = document.querySelector('.modal-close-button');
    fireEvent.click(closeButton);

    expect(mockNavigate).toHaveBeenCalledWith('/collections/albums/vacation-2024');
  });

  it('shows the download button for a photo with an original', () => {
    render(
      <HashRouter>
        <Collection params={{ collectionType: 'albums', collection: 'vacation-2024', image: 'beach-photo' }} />
      </HashRouter>
    );

    expect(screen.getByTitle('Download original photo')).toBeInTheDocument();
  });

  it('hides the download button when the photo has no original', () => {
    // The generator leaves originalSrc out when gallery.allow_download is False
    const beach = albums_data['vacation-2024'].photos[0];
    const originalSrc = beach.originalSrc;
    delete beach.originalSrc;
    try {
      render(
        <HashRouter>
          <Collection params={{ collectionType: 'albums', collection: 'vacation-2024', image: 'beach-photo' }} />
        </HashRouter>
      );

      expect(screen.getByTestId('modal')).toBeInTheDocument();
      expect(screen.queryByTitle('Download original photo')).not.toBeInTheDocument();
    } finally {
      beach.originalSrc = originalSrc;
    }
  });

  it('should render title for albums collection type', () => {
    render(
      <HashRouter>
        <Collection params={{ collectionType: 'albums', collection: 'vacation-2024' }} />
      </HashRouter>
    );

    // Title method is used internally, verify it works through breadcrumb
    const albumsLink = screen.getByText('Albums');
    expect(albumsLink).toBeInTheDocument();
  });

  it('should render title for people collection type', () => {
    render(
      <HashRouter>
        <Collection params={{ collectionType: 'people', collection: 'john-doe' }} />
      </HashRouter>
    );

    // People title should appear in breadcrumb
    const peopleLink = screen.getByText('People');
    expect(peopleLink.closest('a')).toHaveAttribute('href', '#/collections/people');
  });

  it('should render Not Found for an unknown album slug', () => {
    render(
      <HashRouter>
        <Collection params={{ collectionType: 'albums', collection: 'does-not-exist' }} />
      </HashRouter>
    );

    expect(screen.getByText('Not Found')).toBeInTheDocument();
  });

  it('should render empty state when a collection has no photos', () => {
    render(
      <HashRouter>
        <Collection params={{ collectionType: 'people', collection: 'john-doe' }} />
      </HashRouter>
    );

    expect(screen.getByText('No photos here yet')).toBeInTheDocument();
  });

  it('should render empty-filter state and clear filter when no photos match selected people', () => {
    render(
      <HashRouter>
        <Collection params={{ collectionType: 'photos' }} />
      </HashRouter>
    );

    fireEvent.click(screen.getByRole('button', { name: /Select people/ }));
    fireEvent.click(screen.getByText('John Doe'));

    expect(screen.getByText('No photos match all selected people')).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole('button', { name: 'Clear filter' })[0]);
    expect(screen.queryByText('No photos match all selected people')).not.toBeInTheDocument();
  });
});

// Tracks live listeners per target the way the DOM dedupes them
// (type + capture flag + listener), so leaks show up as a growing count.
function trackListeners() {
  const live = new Map();
  const ids = new WeakMap();
  let nextId = 0;
  const idOf = (fn) => {
    if (!ids.has(fn)) ids.set(fn, ++nextId);
    return ids.get(fn);
  };
  const keyOf = (type, fn, opts) => `${type}|${typeof opts === 'boolean' ? opts : !!opts?.capture}|${idOf(fn)}`;
  const add = EventTarget.prototype.addEventListener;
  const remove = EventTarget.prototype.removeEventListener;
  vi.spyOn(EventTarget.prototype, 'addEventListener').mockImplementation(function (type, fn, opts) {
    if (!live.has(this)) live.set(this, new Set());
    live.get(this).add(keyOf(type, fn, opts));
    return add.call(this, type, fn, opts);
  });
  vi.spyOn(EventTarget.prototype, 'removeEventListener').mockImplementation(function (type, fn, opts) {
    live.get(this)?.delete(keyOf(type, fn, opts));
    return remove.call(this, type, fn, opts);
  });
  return (target, type) => [...(live.get(target) || [])].filter((k) => k.startsWith(`${type}|`)).length;
}

describe('Collection viewer pan listeners', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('keeps a single press listener on the zoomed image across re-renders', () => {
    vi.spyOn(console, 'log').mockImplementation(() => {});
    const countListeners = trackListeners();
    render(
      <HashRouter>
        <Collection params={{ collectionType: 'albums', collection: 'vacation-2024', image: 'beach-photo' }} />
      </HashRouter>
    );

    const img = document.querySelector('.swiper-image[data-slug="beach-photo"]');
    fireEvent.doubleClick(img);
    expect(img).toHaveClass('zoomed');

    // A drag re-renders on press and on every move.
    fireEvent.pointerDown(img, { clientX: 10, clientY: 10 });
    // The press reaches the drag handler (the image follows the pointer with no transition)
    expect(img.style.transition).toBe('none');
    for (let i = 0; i < 5; i++) {
      fireEvent.pointerMove(document, { clientX: 10 + i, clientY: 10 });
    }
    fireEvent.pointerUp(document);

    // Exactly one: none would leave the image with no way to start a drag, many is the leak
    expect(countListeners(img, 'pointerdown')).toBe(1);
  });
});

describe('Collection grid images', () => {
  it('passes our attributes to the react-photo-album images', async () => {
    // Set the flag this test depends on; other tests may want another default
    const { site_data } = await import('../gallery.js');
    const allowDownload = site_data.allow_download;
    site_data.allow_download = false;
    onTestFinished(() => {
      site_data.allow_download = allowDownload;
    });

    render(
      <HashRouter>
        <Collection params={{ collectionType: 'albums', collection: 'vacation-2024' }} />
      </HashRouter>
    );

    const beach = screen.getByAltText('Beach Photo');
    const mountain = screen.getByAltText('Mountain Photo');
    expect(beach).toHaveClass('react-photo-album--image', 'gallery-image');
    expect(beach).toHaveAttribute('data-photo-index', '0');
    expect(beach).toHaveAttribute('data-photo-slug', 'beach-photo');
    expect(mountain).toHaveAttribute('data-photo-index', '1');
    // allow_download is off, so right-click is blocked.
    expect(fireEvent.contextMenu(beach)).toBe(false);
  });
});

describe('Collection viewer slides', () => {
  it('renders full-size images only around the current photo', () => {
    vi.spyOn(console, 'log').mockImplementation(() => {});
    render(
      <HashRouter>
        <Collection params={{ collectionType: 'albums', collection: 'big-album', image: 'photo-100' }} />
      </HashRouter>
    );

    const modal = screen.getByTestId('modal');
    // Every slide stays in place so hash navigation can find it...
    expect(screen.getAllByTestId('swiper-slide')).toHaveLength(200);
    // ...but only the current photo and its neighbours get an <img>.
    const slugs = Array.from(modal.querySelectorAll('img'), (img) => img.getAttribute('data-slug'));
    expect(slugs).toEqual(['photo-99', 'photo-100', 'photo-101']);
    for (const img of modal.querySelectorAll('img')) expect(img).toHaveAttribute('loading', 'lazy');
    // The counter lives in the viewer top bar instead of 200 Swiper pagination bullets.
    expect(screen.getByText('101 / 200')).toBeInTheDocument();
    vi.restoreAllMocks();
  });

  const shownSlugs = () =>
    Array.from(screen.getByTestId('modal').querySelectorAll('img'), (img) => img.getAttribute('data-slug'));

  it('moves the three-image window when the slide changes', () => {
    vi.spyOn(console, 'log').mockImplementation(() => {});
    render(
      <HashRouter>
        <Collection params={{ collectionType: 'albums', collection: 'big-album', image: 'photo-100' }} />
      </HashRouter>
    );
    expect(shownSlugs()).toEqual(['photo-99', 'photo-100', 'photo-101']);

    act(() => swiperState.onSlideChange({ activeIndex: 5, slides: [] }));

    expect(shownSlugs()).toEqual(['photo-4', 'photo-5', 'photo-6']);
    vi.restoreAllMocks();
  });

  it('shows images around the slide Swiper picked when the URL photo is not in the list', () => {
    // e.g. Back to a photo that the people filter has since removed
    vi.spyOn(console, 'log').mockImplementation(() => {});
    swiperState.activeIndex = 7;
    try {
      render(
        <HashRouter>
          <Collection params={{ collectionType: 'albums', collection: 'big-album', image: 'not-in-this-list' }} />
        </HashRouter>
      );

      expect(shownSlugs()).toEqual(['photo-6', 'photo-7', 'photo-8']);
    } finally {
      swiperState.activeIndex = 0;
      vi.restoreAllMocks();
    }
  });
});

describe('Collection viewer drag start', () => {
  it('starts a drag when pressing beside the zoomed image', () => {
    vi.spyOn(console, 'log').mockImplementation(() => {});
    const errors = [];
    const onError = (e) => {
      errors.push(e.error);
      e.preventDefault();
    };
    window.addEventListener('error', onError);
    render(
      <HashRouter>
        <Collection params={{ collectionType: 'albums', collection: 'vacation-2024', image: 'beach-photo' }} />
      </HashRouter>
    );

    const img = document.querySelector('.swiper-image[data-slug="beach-photo"]');
    fireEvent.doubleClick(img);
    expect(img).toHaveClass('zoomed');

    // The press lands on the slide content around the image, which goes
    // through React's onPointerDown rather than the image's native listener.
    fireEvent.pointerDown(img.parentElement, { clientX: 5, clientY: 5 });

    window.removeEventListener('error', onError);
    vi.restoreAllMocks();
    expect(errors).toEqual([]);
    // While dragging, the image transform is applied without a transition.
    expect(img.style.transition).toBe('none');
  });
});
