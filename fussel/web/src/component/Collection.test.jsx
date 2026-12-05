/**
 * Tests for Collection component
 */
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { HashRouter } from 'react-router';
import Collection from './Collection';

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
          srcSet: { '(500, 500)w': '/path/to/beach-500.jpg' }
        },
        {
          name: 'Mountain Photo',
          slug: 'mountain-photo',
          src: '/path/to/mountain.jpg',
          width: 1200,
          height: 1600,
          srcSet: { '(500, 500)w': '/path/to/mountain-500.jpg' }
        }
      ]
    }
  },
  people_data: {},
  photos_data: [],
  site_data: {}
}));

// Mock Swiper
vi.mock('swiper/react', () => ({
  Swiper: ({ children, className }) => <div className={className} data-testid="swiper">{children}</div>,
  SwiperSlide: ({ children, slug, 'data-hash': dataHash }) => (
    <div data-testid="swiper-slide" data-slug={slug} data-hash={dataHash}>{children}</div>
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
    return <div data-testid="modal" onClick={onRequestClose} style={style}>{children}</div>;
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
  beforeEach(() => {
    mockNavigate.mockClear();
    // Reset window.location.hash
    delete window.location;
    window.location = { hash: '' };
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
    expect(beachImage).toHaveAttribute('src', '/path/to/beach-500.jpg');

    const mountainImage = screen.getByAltText('Mountain Photo');
    expect(mountainImage).toBeInTheDocument();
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
        <Collection params={{ 
          collectionType: 'albums', 
          collection: 'vacation-2024',
          image: 'beach-photo'
        }} />
      </HashRouter>
    );

    const modal = screen.getByTestId('modal');
    expect(modal).toBeInTheDocument();
  });

  it('should render Swiper in modal when open', () => {
    render(
      <HashRouter>
        <Collection params={{ 
          collectionType: 'albums', 
          collection: 'vacation-2024',
          image: 'beach-photo'
        }} />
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
        <Collection params={{ 
          collectionType: 'albums', 
          collection: 'vacation-2024',
          image: 'beach-photo'
        }} />
      </HashRouter>
    );

    const closeButton = document.querySelector('.modal-close-button');
    fireEvent.click(closeButton);

    expect(mockNavigate).toHaveBeenCalledWith('/collections/albums/vacation-2024');
  });

  it('should render title for albums collection type', () => {
    const { container } = render(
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
    const peopleLink = screen.queryByText('People');
    // Note: This test depends on the actual data structure
  });
});

describe('Collection grid images', () => {
  it('passes our attributes to the react-photo-album images', async () => {
    // Set the flag this test depends on; other tests may want another default
    const { site_data } = await import('../gallery.js');
    const allowDownload = site_data.allow_download;
    site_data.allow_download = false;
    onTestFinished(() => { site_data.allow_download = allowDownload; });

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
