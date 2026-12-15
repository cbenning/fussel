// The plain logic behind the timeline scrollbar: which months to label and where
// the thumb and labels go. The component measures the page and draws the result.

const MONTH_NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

// Space kept free above and below the track
export const TRACK_MARGIN = 40;
const MIN_LABEL_SPACING = 60; // pixels between labels
const MIN_THUMB_HEIGHT = 20;

// A label's text, such as "2024 May"
export function formatMonth(date) {
  return `${date.getFullYear()} ${MONTH_NAMES[date.getMonth()]}`;
}

// One entry per calendar month that has photos, in the order each month first appears in the
// list: { key, label, firstIndex, photoCount }. Photos without a usable date are left out.
export function groupByMonth(photos) {
  const months = new Map();

  photos.forEach((photo, index) => {
    if (!photo.date) return;

    const date = new Date(photo.date);
    if (Number.isNaN(date.getTime())) return;

    const key = `${date.getFullYear()}-${date.getMonth()}`;
    if (!months.has(key)) {
      months.set(key, { key, label: formatMonth(date), firstIndex: index, photoCount: 0 });
    }
    months.get(key).photoCount += 1;
  });

  return [...months.values()];
}

// Where a photo starts on the page (not in the window), below the page header.
// `imageTop` is its distance from the top of the window, `scrollTop` how far the page is scrolled.
export function pagePosition(imageTop, scrollTop, headerHeight) {
  return Math.max(0, imageTop + scrollTop - headerHeight);
}

// How many labels fit in a track of this height
export function maxLabelsFor(trackHeight) {
  return Math.floor(trackHeight / MIN_LABEL_SPACING);
}

// Pick the months to label from `months` (sorted by page position, each with photoCount).
// Every month is labelled when they fit. Otherwise the first and last month are kept and the
// remaining places go to the months with the most photos.
export function selectLabels(months, maxLabels) {
  if (months.length <= 3 || months.length <= maxLabels) return months;

  const first = months[0];
  const last = months[months.length - 1];
  const middleLabels = maxLabels - 2;
  if (middleLabels <= 0) return [first, last];

  const middle = [...months.slice(1, -1)]
    .sort((a, b) => b.photoCount - a.photoCount)
    .slice(0, middleLabels)
    .sort((a, b) => a.position - b.position);

  return [first, ...middle, last];
}

// Height of the track the thumb and labels sit in
export function trackHeight(clientHeight, navbarHeight) {
  return clientHeight - navbarHeight - TRACK_MARGIN;
}

// `page` is { scrollTop, scrollHeight, clientHeight }: how far the page is scrolled, how tall it
// is and how tall the window is. The thumb is the window's share of the page, drawn in the track.
function thumbHeightFor(page, track) {
  return Math.max(MIN_THUMB_HEIGHT, (page.clientHeight / page.scrollHeight) * track);
}

function scrollableHeight(page) {
  return page.scrollHeight - page.clientHeight;
}

function clamp(value, max) {
  return Math.max(0, Math.min(max, value));
}

export function thumbGeometry(page, track) {
  const height = thumbHeightFor(page, track);
  const scrollable = scrollableHeight(page);
  const ratio = scrollable > 0 ? page.scrollTop / scrollable : 0;
  return { height, top: clamp(ratio * (track - height), track - height) };
}

// A label sits where the thumb's centre is when the page is scrolled to `position`
export function labelTop(position, page, track) {
  const thumbHeight = thumbHeightFor(page, track);
  const scrollable = scrollableHeight(page);
  const ratio = scrollable > 0 ? position / scrollable : 0;
  return clamp(ratio * (track - thumbHeight) + thumbHeight / 2, track);
}

// Before the page height is known, labels are spread evenly from the top to the bottom of the track
export function evenLabelTop(index, count, track) {
  return clamp((index / Math.max(1, count - 1)) * track, track);
}
