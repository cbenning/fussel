/**
 * Photo slugs are unique only within an album (#245): two albums can each hold
 * an "img-0001". Views that mix albums must tell those photos apart.
 */
import { render, screen, fireEvent, act } from '@testing-library/react';
import { HashRouter } from 'react-router';
import Collection from './Collection';

vi.mock('../gallery.js', () => {
  const face = (name, slug) => ({ name, slug, geometry: { x: 0.5, y: 0.5, w: 0.1, h: 0.1 } });
  const photo = (albumSlug, date, person) => ({
    name: 'IMG_0001.jpg',
    slug: 'img-0001',
    albumSlug,
    src: `/${albumSlug}/img-0001.jpg`,
    srcSet: { '(500, 500)w': `/${albumSlug}/img-0001-500.jpg` },
    width: 100,
    height: 100,
    date,
    faces: [face(person.name, person.slug)]
  });
  const inA = photo('a', '2024-01-02T00:00:00', { name: 'Alice', slug: 'alice' });
  const inB = photo('b', '2024-01-01T00:00:00', { name: 'Bob', slug: 'bob' });
  // albums.json and people.json are written before photos get their albumSlug
  const withoutAlbum = (p) => {
    const { albumSlug, ...rest } = p;
    return rest;
  };
  return {
    albums_data: {
      a: { name: 'A', slug: 'a', photos: [withoutAlbum(inA)] },
      b: { name: 'B', slug: 'b', photos: [withoutAlbum(inB)] }
    },
    people_data: {
      alice: { name: 'Alice', slug: 'alice', photos: [withoutAlbum(inA)] },
      bob: { name: 'Bob', slug: 'bob', photos: [withoutAlbum(inB)] },
      both: { name: 'Both', slug: 'both', photos: [withoutAlbum(inA), withoutAlbum(inB)] }
    },
    photos_data: [inA, inB],
    site_data: {}
  };
});

vi.mock('swiper/react', async () => {
  const React = await import('react');
  return {
    Swiper: ({ children, className, onSwiper }) => {
      React.useEffect(() => {
        if (onSwiper) onSwiper({ slideTo: () => {}, slides: [] });
      }, []);
      return (
        <div className={className} data-testid="swiper">
          {children}
        </div>
      );
    },
    SwiperSlide: ({ children }) => <div data-testid="swiper-slide">{children}</div>
  };
});

vi.mock('swiper/modules', () => ({ Keyboard: {}, Pagination: {}, HashNavigation: {}, Navigation: {} }));

vi.mock('react-photo-album', () => ({
  MasonryPhotoAlbum: ({ photos, onClick }) => (
    <div data-testid="photo-album">
      {photos.map((photo, index) => (
        <img key={photo.key} src={photo.src} alt={photo.alt} onClick={() => onClick({ photo, index })} />
      ))}
    </div>
  )
}));

vi.mock('react-photo-album/masonry.css', () => ({}));

vi.mock('react-modal', () => {
  const MockModal = ({ isOpen, children }) => (isOpen ? <div data-testid="modal">{children}</div> : null);
  MockModal.setAppElement = vi.fn();
  return { default: MockModal };
});

vi.mock('./withRouter', () => ({
  default: (Component) => (props) => <Component {...props} navigate={() => {}} />
}));

const view = (params) => (
  <HashRouter>
    <Collection params={params} />
  </HashRouter>
);

describe('Collection with the same photo slug in two albums', () => {
  let consoleError;

  beforeEach(() => {
    localStorage.setItem('fussel_showPhotoInfo', 'true');
    consoleError = vi.spyOn(console, 'error').mockImplementation(() => {});
  });

  afterEach(() => {
    localStorage.clear();
    consoleError.mockRestore();
  });

  const duplicateKeyWarnings = () => consoleError.mock.calls.filter((args) => args.join(' ').includes('same key'));

  it('gives grid photos and slides distinct React keys', () => {
    render(view({ collectionType: 'photos', albumSlug: 'b', image: 'img-0001' }));

    expect(screen.getAllByTestId('swiper-slide')).toHaveLength(2);
    expect(duplicateKeyWarnings()).toEqual([]);
  });

  it('shows the people of the open photo only', () => {
    render(view({ collectionType: 'photos', albumSlug: 'b', image: 'img-0001' }));

    // Newest first: album a's photo is slide 1, album b's is slide 2
    expect(screen.getByText('2 / 2')).toBeInTheDocument();
    const panel = document.querySelector('.photo-info-panel');
    expect(panel).toHaveTextContent('Bob');
    expect(panel).not.toHaveTextContent('Alice');
  });

  it('zooms only the open photo', () => {
    render(view({ collectionType: 'photos', albumSlug: 'b', image: 'img-0001' }));

    fireEvent.click(screen.getByTitle('Zoom in (+)'));

    expect(document.querySelectorAll('.swiper-image.zoomed')).toHaveLength(1);
  });

  it('opens the clicked photo in a people view, whose URLs carry no album', () => {
    const { rerender } = render(view({ collectionType: 'people', collection: 'both' }));

    fireEvent.click(screen.getAllByAltText('IMG_0001.jpg')[1]);
    // The router then delivers the new URL, which only names the slug
    act(() => rerender(view({ collectionType: 'people', collection: 'both', image: 'img-0001' })));

    expect(screen.getByText('2 / 2')).toBeInTheDocument();
  });
});
