import {
  evenLabelTop,
  formatMonth,
  groupByMonth,
  labelTop,
  maxLabelsFor,
  pagePosition,
  selectLabels,
  thumbGeometry,
  trackHeight
} from './timeline';

describe('formatMonth', () => {
  it('writes the year and a short month name', () => {
    expect(formatMonth(new Date(2024, 0, 31))).toBe('2024 Jan');
    expect(formatMonth(new Date(1999, 11, 1))).toBe('1999 Dec');
  });
});

describe('groupByMonth', () => {
  const photo = (date) => ({ date });

  it('groups photos by calendar month, in the order the months first appear', () => {
    const months = groupByMonth([
      photo('2024-05-10T10:00:00'),
      photo('2024-04-02T10:00:00'),
      photo('2024-05-01T10:00:00'),
      photo('2023-05-01T10:00:00')
    ]);
    expect(months).toEqual([
      { key: '2024-4', label: '2024 May', firstIndex: 0, photoCount: 2 },
      { key: '2024-3', label: '2024 Apr', firstIndex: 1, photoCount: 1 },
      { key: '2023-4', label: '2023 May', firstIndex: 3, photoCount: 1 }
    ]);
  });

  it('records the first photo of a month as it appears in the list', () => {
    const months = groupByMonth([
      photo('2024-04-02T10:00:00'),
      photo('2024-05-02T10:00:00'),
      photo('2024-04-30T10:00:00')
    ]);
    expect(months.find((month) => month.key === '2024-3').firstIndex).toBe(0);
  });

  it('skips photos with no date or a date that does not parse', () => {
    const months = groupByMonth([
      photo(null),
      photo(undefined),
      photo(''),
      photo('not a date'),
      photo('2024-05-10T10:00:00')
    ]);
    expect(months).toEqual([{ key: '2024-4', label: '2024 May', firstIndex: 4, photoCount: 1 }]);
  });

  it('returns nothing for an empty list', () => {
    expect(groupByMonth([])).toEqual([]);
  });
});

describe('pagePosition', () => {
  it('adds the scroll offset and takes off the header', () => {
    expect(pagePosition(300, 500, 100)).toBe(700);
  });

  it('is never above the top of the page', () => {
    expect(pagePosition(40, 0, 100)).toBe(0);
  });
});

describe('selectLabels', () => {
  const month = (i, photoCount = 1) => ({ key: `m${i}`, position: i * 100, photoCount });
  const months = (count) => Array.from({ length: count }, (_, i) => month(i));

  it('keeps all months when they fit', () => {
    expect(selectLabels(months(5), 5)).toEqual(months(5));
    expect(selectLabels([], 0)).toEqual([]);
  });

  it('keeps up to three months however little room there is', () => {
    expect(selectLabels(months(3), 0)).toEqual(months(3));
  });

  it('keeps the first and last month and those with the most photos', () => {
    const list = months(8);
    list[2].photoCount = 9;
    list[5].photoCount = 4;
    expect(selectLabels(list, 4).map((m) => m.key)).toEqual(['m0', 'm2', 'm5', 'm7']);
  });

  it('keeps the chosen months in page order', () => {
    const list = months(8);
    list[6].photoCount = 9;
    list[1].photoCount = 5;
    expect(selectLabels(list, 4).map((m) => m.key)).toEqual(['m0', 'm1', 'm6', 'm7']);
  });

  it('keeps only the first and last month when there is room for two or fewer', () => {
    expect(selectLabels(months(8), 2).map((m) => m.key)).toEqual(['m0', 'm7']);
    expect(selectLabels(months(8), 0).map((m) => m.key)).toEqual(['m0', 'm7']);
  });
});

describe('maxLabelsFor', () => {
  it('allows one label per 60px', () => {
    expect(maxLabelsFor(600)).toBe(10);
    expect(maxLabelsFor(659)).toBe(10);
    expect(maxLabelsFor(59)).toBe(0);
  });
});

describe('track geometry', () => {
  // Window 1000px of a 5000px page, navbar 60px: the track is 1000 - 60 - 40 = 900px
  const page = { scrollTop: 0, scrollHeight: 5000, clientHeight: 1000 };
  const track = trackHeight(1000, 60);

  it('leaves room for the navbar and the margins', () => {
    expect(track).toBe(900);
  });

  describe('thumb', () => {
    it('is the window height as a share of the page height', () => {
      expect(thumbGeometry(page, track).height).toBe(180);
    });

    it('is never shorter than 20px', () => {
      expect(thumbGeometry({ ...page, scrollHeight: 500000 }, track).height).toBe(20);
    });

    it('moves down the track as the page scrolls', () => {
      // Thumb travel: 900 - 180 = 720, over 4000px of scrolling
      expect(thumbGeometry(page, track).top).toBe(0);
      expect(thumbGeometry({ ...page, scrollTop: 2000 }, track).top).toBe(360);
      expect(thumbGeometry({ ...page, scrollTop: 4000 }, track).top).toBe(720);
    });

    it('stays inside the track when the page is overscrolled', () => {
      expect(thumbGeometry({ ...page, scrollTop: -300 }, track).top).toBe(0);
      expect(thumbGeometry({ ...page, scrollTop: 9000 }, track).top).toBe(720);
    });

    it('stays at the top when the page cannot scroll', () => {
      expect(thumbGeometry({ scrollTop: 0, scrollHeight: 1000, clientHeight: 1000 }, track).top).toBe(0);
    });
  });

  describe('label', () => {
    it('sits at the thumb centre for the scroll position that shows its month', () => {
      expect(labelTop(0, page, track)).toBe(90);
      expect(labelTop(2000, page, track)).toBe(450);
      expect(labelTop(4000, page, track)).toBe(810);
    });

    it('stays inside the track', () => {
      expect(labelTop(40000, page, track)).toBe(900);
    });

    it('is at the centre of the track when the page cannot scroll', () => {
      // The thumb fills the whole track, so its centre is the middle
      expect(labelTop(500, { scrollTop: 0, scrollHeight: 1000, clientHeight: 1000 }, track)).toBe(450);
    });
  });

  describe('evenly spread label', () => {
    it('puts the first at the top and the last at the bottom', () => {
      expect([0, 1, 2, 3].map((i) => evenLabelTop(i, 4, 900))).toEqual([0, 300, 600, 900]);
    });

    it('puts a single label at the top', () => {
      expect(evenLabelTop(0, 1, 900)).toBe(0);
    });

    it('stays at the top of a track with no height', () => {
      expect(evenLabelTop(2, 4, -20)).toBe(0);
    });
  });
});
