import { describe, it, expect } from 'vitest';
import { collectionPath, photoKey, photoPath } from './photoPaths';

describe('collectionPath', () => {
  it('has no collection name for photos', () => {
    expect(collectionPath('photos', undefined)).toBe('/collections/photos');
  });

  it('names the collection for albums and people', () => {
    expect(collectionPath('albums', 'trip')).toBe('/collections/albums/trip');
    expect(collectionPath('people', 'ada')).toBe('/collections/people/ada');
  });
});

describe('photoPath', () => {
  it('includes the album for the photos view', () => {
    expect(photoPath('photos', undefined, { slug: 'beach', albumSlug: 'trip' })).toBe('/collections/photos/trip/beach');
  });

  it('falls back to the slug alone for a photo without an album', () => {
    expect(photoPath('photos', undefined, { slug: 'beach' })).toBe('/collections/photos/beach');
  });

  it('ignores the album slug outside the photos view', () => {
    expect(photoPath('albums', 'trip', { slug: 'beach', albumSlug: 'other' })).toBe('/collections/albums/trip/beach');
    expect(photoPath('people', 'ada', { slug: 'beach' })).toBe('/collections/people/ada/beach');
  });
});

describe('photoKey', () => {
  it('uses album and slug when the photo has an album', () => {
    expect(photoKey({ albumSlug: 'trip', slug: 'beach', src: 'x' })).toBe('trip/beach');
  });

  it('uses the src, which includes the album folder, when there is none', () => {
    expect(photoKey({ slug: 'beach', src: 'photos/trip/beach.jpg' })).toBe('photos/trip/beach.jpg');
  });

  it('uses the slug when there is no src either', () => {
    expect(photoKey({ slug: 'beach' })).toBe('beach');
  });
});
