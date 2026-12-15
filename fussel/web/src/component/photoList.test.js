import { describe, it, expect } from 'vitest';
import { filterByPeople, findPhotoIndex, photoPeople, sortByDate } from './photoList';

const face = (slug, name = slug.toUpperCase()) => ({ slug, name });

describe('photoPeople', () => {
  it('lists each tagged person once', () => {
    const photo = { faces: [face('ada'), face('bob'), face('ada')] };

    expect(photoPeople(photo)).toEqual([
      { slug: 'ada', name: 'ADA' },
      { slug: 'bob', name: 'BOB' }
    ]);
  });

  it('skips faces without a slug', () => {
    expect(photoPeople({ faces: [null, { name: 'Nobody' }, face('ada')] })).toEqual([{ slug: 'ada', name: 'ADA' }]);
  });

  it('is empty for a photo with no faces', () => {
    expect(photoPeople({})).toEqual([]);
    expect(photoPeople({ faces: 'x' })).toEqual([]);
    expect(photoPeople(null)).toEqual([]);
  });
});

describe('filterByPeople', () => {
  const ada = { slug: 'p1', faces: [face('ada')] };
  const both = { slug: 'p2', faces: [face('ada'), face('bob')] };
  const bob = { slug: 'p3', faces: [face('bob')] };
  const none = { slug: 'p4' };
  const photos = [ada, both, bob, none];

  it('keeps every photo when nobody is selected', () => {
    expect(filterByPeople(photos, [])).toBe(photos);
  });

  it('keeps the photos that show a selected person', () => {
    expect(filterByPeople(photos, ['ada'])).toEqual([ada, both]);
  });

  it('keeps only the photos that show all of the selected people', () => {
    expect(filterByPeople(photos, ['ada', 'bob'])).toEqual([both]);
  });

  it('drops photos with no usable faces', () => {
    expect(filterByPeople([none, { faces: [] }, { faces: [null, {}] }, null], ['ada'])).toEqual([]);
  });
});

describe('sortByDate', () => {
  const old = { slug: 'old', date: '2020-01-01' };
  const mid = { slug: 'mid', date: '2022-06-01' };
  const recent = { slug: 'recent', date: '2024-03-01' };
  const undated = { slug: 'undated' };

  it('puts the newest first by default', () => {
    expect(sortByDate([mid, recent, old], 'desc')).toEqual([recent, mid, old]);
  });

  it('puts the oldest first for asc', () => {
    expect(sortByDate([mid, recent, old], 'asc')).toEqual([old, mid, recent]);
  });

  it('counts a photo without a date as the oldest', () => {
    expect(sortByDate([mid, undated, old], 'asc')).toEqual([undated, old, mid]);
    expect(sortByDate([mid, undated, old], 'desc')).toEqual([mid, old, undated]);
  });

  it('keeps the order of photos with the same date', () => {
    const a = { slug: 'a', date: '2021-01-01' };
    const b = { slug: 'b', date: '2021-01-01' };

    expect(sortByDate([a, b], 'asc')).toEqual([a, b]);
    expect(sortByDate([a, b], 'desc')).toEqual([a, b]);
  });

  it('does not change the list it is given', () => {
    const photos = [mid, recent, old];

    sortByDate(photos, 'asc');

    expect(photos).toEqual([mid, recent, old]);
  });
});

describe('findPhotoIndex', () => {
  const photos = [
    { slug: 'img', albumSlug: 'a' },
    { slug: 'img', albumSlug: 'b' },
    { slug: 'other', albumSlug: 'b' }
  ];

  it('finds a photo by slug', () => {
    expect(findPhotoIndex(photos, 'other', undefined, -1)).toBe(2);
  });

  it('takes the first match when the slug is in several albums', () => {
    expect(findPhotoIndex(photos, 'img', undefined, -1)).toBe(0);
  });

  it('uses the album slug to choose between them', () => {
    expect(findPhotoIndex(photos, 'img', 'b', 0)).toBe(1);
  });

  it('keeps the current index when that photo already matches', () => {
    expect(findPhotoIndex(photos, 'img', undefined, 1)).toBe(1);
    expect(findPhotoIndex(photos, 'img', 'b', 1)).toBe(1);
  });

  it('falls back to the slug alone when no photo has that album', () => {
    expect(findPhotoIndex(photos, 'other', 'zzz', -1)).toBe(2);
  });

  it('is -1 when there is no such photo', () => {
    expect(findPhotoIndex(photos, 'missing', undefined, 0)).toBe(-1);
    expect(findPhotoIndex([], 'img', 'a', 0)).toBe(-1);
  });
});
