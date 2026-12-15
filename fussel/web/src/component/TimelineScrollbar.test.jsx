/**
 * Tests for the timeline scrollbar: month labels from the photo list, label thinning,
 * thumb and label positions, and clicking a label.
 *
 * jsdom has no layout, so the page geometry is set by hand: the viewport and document
 * heights, the navbar, and the top of each grid image.
 */
import { render, screen, fireEvent, act } from '@testing-library/react';
import TimelineScrollbar from './TimelineScrollbar';

const FAKE = { toFake: ['setTimeout', 'clearTimeout', 'requestAnimationFrame', 'cancelAnimationFrame'] };
const NAVBAR_HEIGHT = 60;
const HEADER_HEIGHT = 100;

const setPage = ({ scrollHeight, innerHeight, scrollTop = 0 }) => {
  Object.defineProperty(document.documentElement, 'scrollHeight', { configurable: true, value: scrollHeight });
  Object.defineProperty(window, 'innerHeight', { configurable: true, value: innerHeight });
  Object.defineProperty(window, 'pageYOffset', { configurable: true, value: scrollTop });
};

const addNavbar = () => {
  const navbar = document.createElement('div');
  navbar.className = 'navbar';
  navbar.getBoundingClientRect = () => ({ height: NAVBAR_HEIGHT });
  document.body.appendChild(navbar);
};

// One grid image per photo index, `tops[index]` pixels below the top of the viewport
const addImages = (tops) => {
  tops.forEach((top, index) => {
    const img = document.createElement('img');
    img.setAttribute('data-photo-index', String(index));
    img.getBoundingClientRect = () => ({ top });
    document.body.appendChild(img);
  });
};

const pad = (n) => String(n).padStart(2, '0');
const dateIn = (year, month) => `${year}-${pad(month + 1)}-15T12:00:00`;

// Four months, newest first: May (3 photos), April (1), March (2), February (1)
const FOUR_MONTHS = [
  ...Array(3).fill({ date: dateIn(2024, 4) }),
  { date: dateIn(2024, 3) },
  ...Array(2).fill({ date: dateIn(2024, 2) }),
  { date: dateIn(2024, 1) }
];
// The first photo of each month sits 1000px further down: document positions 0, 1000, 2000, 3000
const FOUR_MONTH_TOPS = [100, 0, 0, 1100, 2100, 0, 3100];

const renderTimeline = (photos, props = {}) => {
  const view = render(<TimelineScrollbar photos={photos} sortOrder="desc" headerHeight={HEADER_HEIGHT} {...props} />);
  act(() => vi.advanceTimersByTime(600));
  return view;
};

const labelTops = () => screen.queryAllByRole('button').map((button) => button.style.top);
const labelTexts = () => screen.queryAllByRole('button').map((button) => button.textContent);
const thumb = (container) => container.querySelector('.timeline-thumb');

describe('TimelineScrollbar', () => {
  beforeEach(() => {
    vi.useFakeTimers(FAKE);
    window.scrollTo = vi.fn();
    addNavbar();
  });

  afterEach(() => {
    vi.useRealTimers();
    document.body.innerHTML = '';
    delete document.documentElement.scrollHeight;
    // jsdom's own values
    Object.defineProperty(window, 'innerHeight', { configurable: true, value: 768 });
    Object.defineProperty(window, 'pageYOffset', { configurable: true, value: 0 });
  });

  it('renders nothing without photos', () => {
    setPage({ scrollHeight: 5000, innerHeight: 1000 });
    const { container } = renderTimeline([]);
    expect(container).toBeEmptyDOMElement();
  });

  describe('labels', () => {
    beforeEach(() => {
      setPage({ scrollHeight: 5000, innerHeight: 1000 });
      addImages(FOUR_MONTH_TOPS);
    });

    it('shows one label per month, in page order, with the photo count as the title', () => {
      renderTimeline(FOUR_MONTHS);
      expect(labelTexts()).toEqual(['2024 May', '2024 Apr', '2024 Mar', '2024 Feb']);
      expect(screen.getByTitle('2024 May (3 photos)')).toBeInTheDocument();
      expect(screen.getByTitle('2024 Apr (1 photo)')).toBeInTheDocument();
    });

    it('puts each label where the thumb is when the page is scrolled to that month', () => {
      // Track: viewport 1000 - navbar 60 - 40 margin = 900. Thumb: 1000/5000 of it = 180.
      // Thumb travel is 900 - 180 = 720 over 4000px of scrolling; labels sit at the thumb's centre.
      renderTimeline(FOUR_MONTHS);
      expect(labelTops()).toEqual(['90px', '270px', '450px', '630px']);
    });

    it('skips photos with a missing or invalid date', () => {
      renderTimeline([...FOUR_MONTHS, { date: null }, { date: 'not a date' }]);
      expect(labelTexts()).toEqual(['2024 May', '2024 Apr', '2024 Mar', '2024 Feb']);
    });

    it('shows no labels when no photo has a usable date', () => {
      renderTimeline([{ date: null }, { date: 'not a date' }]);
      expect(screen.queryAllByRole('button')).toHaveLength(0);
    });

    it('measures a month at its first photo in the list', () => {
      document.body.querySelectorAll('img').forEach((img) => {
        img.remove();
      });
      addImages([100, 1100, 4100]);
      renderTimeline([{ date: dateIn(2024, 3) }, { date: dateIn(2024, 4) }, { date: dateIn(2024, 3) }]);
      expect(screen.getByTitle('2024 Apr (2 photos)').style.top).toBe('90px');
      expect(screen.getByTitle('2024 May (1 photo)').style.top).toBe('270px');
    });

    it('never places a label above the start of the page', () => {
      // First image is closer to the top than the header is tall
      document.body.querySelectorAll('img').forEach((img) => {
        img.remove();
      });
      addImages([40, 0, 0, 1100, 2100, 0, 3100]);
      renderTimeline(FOUR_MONTHS);
      expect(labelTops()[0]).toBe('90px');
    });

    it('adds the scroll position to the image position', () => {
      setPage({ scrollHeight: 5000, innerHeight: 1000, scrollTop: 500 });
      renderTimeline(FOUR_MONTHS);
      // Document position of May: 100 (viewport) + 500 (scrolled) - 100 (header) = 500
      expect(labelTops()[0]).toBe(`${(500 / 4000) * 720 + 90}px`);
    });

    it('scrolls the page to the month when a label is clicked', () => {
      renderTimeline(FOUR_MONTHS);
      fireEvent.click(screen.getByTitle('2024 Mar (2 photos)'));
      expect(window.scrollTo).toHaveBeenCalledWith({ top: 2000, behavior: 'smooth' });
    });
  });

  describe('when there are more months than fit', () => {
    // 40 months, newest first; month m has a different number of photos
    const MONTHS = 40;
    const counts = Array.from({ length: MONTHS }, (_, m) => 1 + ((m * 7) % 13));
    const photos = counts.flatMap((count, m) => Array(count).fill({ date: dateIn(2020 + Math.floor(m / 12), m % 12) }));
    const firstIndexes = counts.map((_, m) => counts.slice(0, m).reduce((sum, n) => sum + n, 0));

    beforeEach(() => {
      setPage({ scrollHeight: 50000, innerHeight: 1000 });
      const tops = Array(photos.length).fill(0);
      firstIndexes.forEach((index, m) => {
        tops[index] = HEADER_HEIGHT + m * 1000;
      });
      addImages(tops);
    });

    it('keeps one label per 60px of track, always the first and last month', () => {
      renderTimeline(photos);
      // floor(1000 / 60) = 16 labels
      expect(labelTexts()).toHaveLength(16);
      expect(labelTexts()[0]).toBe('2020 Jan');
      expect(labelTexts().at(-1)).toBe('2023 Apr');
    });

    it('fills the rest with the months that have the most photos', () => {
      renderTimeline(photos);
      const shown = new Set(labelTexts());
      const label = (m) =>
        `${2020 + Math.floor(m / 12)} ${['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][m % 12]}`;
      const middle = counts.map((count, m) => ({ count, m })).slice(1, -1);
      const shownCounts = middle.filter(({ m }) => shown.has(label(m))).map(({ count }) => count);
      const hiddenCounts = middle.filter(({ m }) => !shown.has(label(m))).map(({ count }) => count);
      expect(shownCounts).toHaveLength(14);
      expect(Math.max(...hiddenCounts)).toBeLessThanOrEqual(Math.min(...shownCounts));
    });

    it('keeps every month when the track is tall enough', () => {
      setPage({ scrollHeight: 50000, innerHeight: 2600 });
      renderTimeline(photos);
      expect(labelTexts()).toHaveLength(MONTHS);
    });

    it('keeps only the first and last when the track is very short', () => {
      setPage({ scrollHeight: 50000, innerHeight: 150 });
      renderTimeline(photos);
      expect(labelTexts()).toEqual(['2020 Jan', '2023 Apr']);
    });
  });

  describe('thumb', () => {
    beforeEach(() => {
      setPage({ scrollHeight: 5000, innerHeight: 1000 });
      addImages(FOUR_MONTH_TOPS);
    });

    it('is as tall as the visible share of the page, at the top of the track at first', () => {
      const { container } = renderTimeline(FOUR_MONTHS);
      expect(thumb(container).style.height).toBe('180px');
      expect(thumb(container).style.top).toBe('0px');
    });

    it('follows the page scroll', () => {
      const { container } = renderTimeline(FOUR_MONTHS);
      setPage({ scrollHeight: 5000, innerHeight: 1000, scrollTop: 2000 });
      fireEvent.scroll(window);
      act(() => vi.advanceTimersByTime(20));
      expect(thumb(container).style.top).toBe('360px');
    });

    it('stays at least 20px tall', () => {
      setPage({ scrollHeight: 500000, innerHeight: 1000 });
      const { container } = renderTimeline(FOUR_MONTHS);
      expect(thumb(container).style.height).toBe('20px');
    });

    it('moves only after the next animation frame, once per burst of scrolling', () => {
      const { container } = renderTimeline(FOUR_MONTHS);
      setPage({ scrollHeight: 5000, innerHeight: 1000, scrollTop: 2000 });
      fireEvent.scroll(window);
      expect(thumb(container).style.top).toBe('0px');
      fireEvent.scroll(window);
      act(() => vi.advanceTimersByTime(20));
      expect(thumb(container).style.top).toBe('360px');
    });
  });

  describe('before the page is taller than the window', () => {
    beforeEach(() => {
      setPage({ scrollHeight: 1000, innerHeight: 1000 });
      addImages(FOUR_MONTH_TOPS);
    });

    it('spreads the labels evenly over the track and draws no thumb', () => {
      const { container } = renderTimeline(FOUR_MONTHS);
      expect(thumb(container)).toBeNull();
      expect(labelTexts()).toEqual(['2024 May', '2024 Apr', '2024 Mar', '2024 Feb']);
      expect(labelTops()).toEqual(['0px', '300px', '600px', '900px']);
    });

    it('still scrolls to the month when a label is clicked', () => {
      renderTimeline(FOUR_MONTHS);
      fireEvent.click(screen.getByTitle('2024 Apr (1 photo)'));
      expect(window.scrollTo).toHaveBeenCalledWith({ top: 1000, behavior: 'smooth' });
    });
  });

  describe('measuring the grid', () => {
    beforeEach(() => setPage({ scrollHeight: 5000, innerHeight: 1000 }));

    it('draws the track without labels until the months are measured', () => {
      const { container } = render(
        <TimelineScrollbar photos={FOUR_MONTHS} sortOrder="desc" headerHeight={HEADER_HEIGHT} />
      );
      expect(container.querySelector('.timeline-track')).toBeInTheDocument();
      expect(screen.queryAllByRole('button')).toHaveLength(0);
    });

    it('tries again while the grid has no images yet', () => {
      renderTimeline(FOUR_MONTHS);
      expect(screen.queryAllByRole('button')).toHaveLength(0);
      addImages(FOUR_MONTH_TOPS);
      act(() => vi.advanceTimersByTime(400));
      expect(labelTexts()).toHaveLength(4);
    });

    it('gives up after 15 tries', () => {
      renderTimeline(FOUR_MONTHS);
      act(() => vi.advanceTimersByTime(10000));
      addImages(FOUR_MONTH_TOPS);
      act(() => vi.advanceTimersByTime(10000));
      expect(screen.queryAllByRole('button')).toHaveLength(0);
    });

    it('leaves out months whose first photo is not in the grid', () => {
      addImages([100, 0, 0, 1100]);
      renderTimeline(FOUR_MONTHS);
      expect(labelTexts()).toEqual(['2024 May', '2024 Apr']);
    });

    it('measures again 100ms after the photos change', () => {
      addImages(FOUR_MONTH_TOPS);
      const { rerender } = renderTimeline(FOUR_MONTHS);
      rerender(<TimelineScrollbar photos={FOUR_MONTHS.slice(0, 4)} sortOrder="desc" headerHeight={HEADER_HEIGHT} />);
      act(() => vi.advanceTimersByTime(200));
      expect(labelTexts()).toEqual(['2024 May', '2024 Apr']);
    });

    it('clears the labels when the photos become empty', () => {
      addImages(FOUR_MONTH_TOPS);
      const { rerender } = renderTimeline(FOUR_MONTHS);
      rerender(<TimelineScrollbar photos={[]} sortOrder="desc" headerHeight={HEADER_HEIGHT} />);
      act(() => vi.advanceTimersByTime(200));
      expect(screen.queryAllByRole('button')).toHaveLength(0);
    });

    it('measures again 100ms after the window is resized', () => {
      addImages(FOUR_MONTH_TOPS);
      renderTimeline(FOUR_MONTHS);
      document.body.querySelectorAll('img').forEach((img) => {
        img.remove();
      });
      addImages([100, 0, 0, 2100, 3100, 0, 4100]);
      fireEvent(window, new Event('resize'));
      fireEvent(window, new Event('resize'));
      act(() => vi.advanceTimersByTime(200));
      expect(labelTops()).toEqual(['90px', '450px', '630px', '810px']);
    });
  });
});
