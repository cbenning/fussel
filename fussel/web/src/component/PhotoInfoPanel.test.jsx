import { render, screen, fireEvent } from '@testing-library/react';
import PhotoInfoPanel from './PhotoInfoPanel';

vi.mock('../gallery.js', () => ({
  albums_data: { trip: { name: 'Trip', slug: 'trip' } },
  site_data: { albums_enabled: true }
}));

const FULL = {
  name: 'full.jpg',
  width: 4000,
  height: 3000,
  albumSlug: 'trip',
  exif: {
    camera: { make: 'Canon', model: 'R5', lens: 'RF 50', software: 'Fw 1' },
    shot: { exposure: '1/100', aperture: 'f/2', iso: '100', flash: 'Off' },
    image: { color_space: 'sRGB' },
    rights: { artist: 'Ada', copyright: '(c) Ada' },
    gps: { latitude: '1', longitude: '2', altitude: '3' }
  }
};

const show = (photo, props = {}) =>
  render(<PhotoInfoPanel photo={photo} onFollow={() => {}} onClose={() => {}} {...props} />);

// The text of each labelled row, such as "ISO:100"
const rows = () => [...document.querySelectorAll('.photo-info-item')].map((row) => row.textContent);
const headings = () => [...document.querySelectorAll('.photo-info-section-heading')].map((h) => h.textContent);

describe('PhotoInfoPanel', () => {
  it('lists every group of a fully described photo, in order', () => {
    show(FULL);

    expect(headings()).toEqual(['General', 'Camera', 'Shot', 'Image', 'Rights', 'Location']);
    expect(rows()).toEqual([
      'File:full.jpg',
      'Dimensions:4000 × 3000',
      'Album:Trip',
      'Camera:Canon R5',
      'Lens:RF 50',
      'Software:Fw 1',
      'Exposure:1/100',
      'Aperture:f/2',
      'ISO:100',
      'Flash:Off',
      'Color space:sRGB',
      'Artist:Ada',
      'Copyright:(c) Ada',
      'Latitude:1',
      'Longitude:2',
      'Altitude:3'
    ]);
  });

  it('shows only the general section for a photo with no exif', () => {
    show({ name: 'bare.jpg' });

    expect(headings()).toEqual(['General']);
    expect(rows()).toEqual(['File:bare.jpg']);
  });

  it('leaves out rows with no value, and the dimensions when one is missing', () => {
    show({ name: 'a.jpg', width: 0, height: 5, exif: { camera: { model: 'M' }, shot: { iso: '5', flash: '' } } });

    expect(rows()).toEqual(['File:a.jpg', 'Camera:M', 'ISO:5']);
  });

  it('keeps a group that has fields we do not show as an empty section', () => {
    show({ name: 'a.jpg', exif: { rights: { other: 'x' } } });

    expect(headings()).toEqual(['General', 'Rights']);
  });

  it('shows the album only when albums are enabled and it exists', () => {
    show({ name: 'a.jpg', albumSlug: 'gone' });

    expect(rows()).toEqual(['File:a.jpg']);
  });

  it('shows an unreadable date as it is', () => {
    show({ name: 'a.jpg', date: 'not a date' });

    expect(rows()).toContain('Date:Invalid Date');
  });

  it('follows the link of an album and of each person without following the href', () => {
    const onFollow = vi.fn();
    show(
      {
        ...FULL,
        faces: [
          { name: 'Ada', slug: 'ada' },
          { name: 'Bob', slug: 'bob' },
          { name: 'Ada', slug: 'ada' }
        ]
      },
      { onFollow }
    );

    expect(screen.getByRole('link', { name: /Ada/ }).getAttribute('href')).toBe('#/collections/people/ada');
    fireEvent.click(screen.getByRole('link', { name: 'Trip' }));
    fireEvent.click(screen.getByRole('link', { name: 'Bob' }));

    expect(onFollow.mock.calls).toEqual([['/collections/albums/trip'], ['/collections/people/bob']]);
  });

  it('closes from its button', () => {
    const onClose = vi.fn();
    show(FULL, { onClose });

    fireEvent.click(screen.getByTitle('Close info panel'));

    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
