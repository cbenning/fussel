import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import PhotoViewer from './PhotoViewer';

const swiper = vi.hoisted(() => ({ slideTo: null }));

vi.mock('../gallery.js', () => ({
  albums_data: {},
  site_data: { allow_download: false }
}));

vi.mock('swiper/react', () => ({
  Swiper: ({ children, onSwiper }) => {
    React.useEffect(() => {
      onSwiper?.({ slideTo: swiper.slideTo, slides: [], activeIndex: 0 });
    }, []);
    return <div>{children}</div>;
  },
  SwiperSlide: ({ children }) => <div>{children}</div>
}));
vi.mock('swiper/modules', () => ({ Keyboard: {}, Pagination: {}, HashNavigation: {}, Navigation: {} }));
vi.mock('react-modal', () => {
  const MockModal = ({ isOpen, children }) => (isOpen ? <div>{children}</div> : null);
  MockModal.setAppElement = vi.fn();
  return { default: MockModal };
});

const photo = (slug) => ({ name: `${slug}.jpg`, slug, src: `/${slug}.jpg`, width: 40, height: 30 });
const PHOTOS = [photo('one'), photo('two'), photo('three')];

const viewer = (props = {}) => (
  <PhotoViewer
    isOpen
    photos={PHOTOS}
    params={{ collectionType: 'albums', collection: 'a' }}
    currentIndex={0}
    onIndexChange={() => {}}
    onClose={() => {}}
    onLeave={() => {}}
    navigate={() => {}}
    {...props}
  />
);

describe('PhotoViewer', () => {
  beforeEach(() => {
    swiper.slideTo = vi.fn();
  });

  it('shows nothing while closed', () => {
    render(viewer({ isOpen: false }));

    expect(screen.queryByTitle('Zoom in (+)')).toBeNull();
  });

  it('counts the photos from the current index', () => {
    render(viewer({ currentIndex: 1 }));

    expect(screen.getByText('2 / 3')).toBeInTheDocument();
  });

  it('closes on Escape, but first resets the zoom', () => {
    const onClose = vi.fn();
    render(viewer({ onClose }));
    fireEvent.click(screen.getByTitle('Zoom in (+)'));

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onClose).not.toHaveBeenCalled();

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('ignores keys while closed', () => {
    const onClose = vi.fn();
    render(viewer({ isOpen: false, onClose }));

    fireEvent.keyDown(window, { key: 'Escape' });

    expect(onClose).not.toHaveBeenCalled();
  });

  it('moves to the URL photo when the list changes under it', () => {
    const onIndexChange = vi.fn();
    const params = { collectionType: 'albums', collection: 'a', image: 'three' };
    const { rerender } = render(viewer({ params, currentIndex: 2, onIndexChange }));

    // A filter or sort change gives a new list, with the photo elsewhere
    rerender(viewer({ params, currentIndex: 2, onIndexChange, photos: [PHOTOS[2], PHOTOS[0], PHOTOS[1]] }));

    expect(onIndexChange).toHaveBeenLastCalledWith(0);
    expect(swiper.slideTo).toHaveBeenCalledWith(0);
  });

  it('leaves the index alone when the URL photo is still the current one', () => {
    const onIndexChange = vi.fn();
    const params = { collectionType: 'albums', collection: 'a', image: 'one' };
    const { rerender } = render(viewer({ params, onIndexChange }));
    onIndexChange.mockClear();

    rerender(viewer({ params, onIndexChange, photos: [...PHOTOS] }));

    expect(onIndexChange).not.toHaveBeenCalled();
  });

  it('stops listening for keys when it unmounts', () => {
    const add = vi.spyOn(window, 'addEventListener');
    const remove = vi.spyOn(window, 'removeEventListener');
    const { unmount } = render(viewer());
    unmount();

    const listener = add.mock.calls.find(([type]) => type === 'keydown')[1];
    expect(remove).toHaveBeenCalledWith('keydown', listener, true);
    add.mockRestore();
    remove.mockRestore();
  });

  it('disables zoom out at 1x and shows zoom percentage on reset button when zoomed', () => {
    render(viewer());

    const zoomOut = screen.getByTitle('Zoom out (-)');
    const zoomIn = screen.getByTitle('Zoom in (+)');
    expect(zoomOut).toBeDisabled();

    fireEvent.click(zoomIn);
    expect(zoomOut).not.toBeDisabled();
    expect(screen.getByTitle('Reset zoom (Escape)')).toHaveTextContent('125%');
  });

  it('resets zoom when the viewer closes and reopens', () => {
    const { rerender } = render(viewer({ isOpen: true }));
    fireEvent.click(screen.getByTitle('Zoom in (+)'));
    expect(screen.getByTitle('Reset zoom (Escape)')).toHaveTextContent('125%');

    rerender(viewer({ isOpen: false }));
    rerender(viewer({ isOpen: true }));
    expect(screen.queryByTitle('Reset zoom (Escape)')).toBeNull();
    expect(screen.getByTitle('Zoom out (-)')).toBeDisabled();
  });
});
