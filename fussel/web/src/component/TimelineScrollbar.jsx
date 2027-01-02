import React, { Component } from 'react';
import './Collection.css';
import { Scheduler } from './browser';
import {
  evenLabelTop,
  groupByMonth,
  labelTop,
  maxLabelsFor,
  pagePosition,
  selectLabels,
  TRACK_MARGIN,
  thumbGeometry,
  trackHeight
} from './timeline';

const FIRST_MEASURE_DELAY = 500; // ms; lets the grid render its images first
const REMEASURE_DELAY = 100; // ms; after the photos change or the window is resized
const MEASURE_RETRY_DELAY = 200; // ms; while the grid has no images yet
const MAX_MEASURE_TRIES = 15;
const SCROLL_ACTIVE_TIMEOUT = 1200; // ms; keep labels visible briefly while scrolling

const currentScrollTop = () => window.pageYOffset || document.documentElement.scrollTop;

const photoCountText = (count) => `${count} photo${count !== 1 ? 's' : ''}`;

function TimelineLabel({ month, top, onSelect }) {
  return (
    <button
      type="button"
      className="timeline-label"
      style={{ top: `${top}px` }}
      onClick={() => onSelect(month)}
      title={`${month.label} (${photoCountText(month.photoCount)})`}
    >
      {month.label}
    </button>
  );
}

// A track down the right edge of the photos view: a thumb that follows the page scroll, and
// a label for some of the months. Clicking a label scrolls the page to that month.
class TimelineScrollbar extends Component {
  constructor(props) {
    super(props);
    this.state = {
      scrollTop: 0,
      scrollHeight: 0,
      clientHeight: 0,
      navbarHeight: 0,
      isScrolling: false,
      labels: [] // months to label, each with its position on the page
    };
    this.timelineRef = React.createRef();
    this.scheduler = new Scheduler(); // Delayed measuring and scroll updates, cancelled on unmount
    this.scrollFrame = null;
    this.resizeTimeout = null;
    this.scrollActiveTimeout = null;
  }

  componentDidMount() {
    this.updateScrollPosition();
    this.scheduler.timeout(this.refresh, FIRST_MEASURE_DELAY);
    window.addEventListener('scroll', this.handleScroll, { passive: true });
    window.addEventListener('resize', this.handleResize);
  }

  componentDidUpdate(prevProps) {
    if (prevProps.photos !== this.props.photos || prevProps.sortOrder !== this.props.sortOrder) {
      this.scheduler.timeout(this.refresh, REMEASURE_DELAY);
    }
  }

  componentWillUnmount() {
    window.removeEventListener('scroll', this.handleScroll);
    window.removeEventListener('resize', this.handleResize);
    this.scheduler.cancelAll();
  }

  refresh = () => {
    this.measureMonths();
    this.updateScrollPosition();
  };

  handleResize = () => {
    this.scheduler.cancelTimeout(this.resizeTimeout);
    this.resizeTimeout = this.scheduler.timeout(this.refresh, REMEASURE_DELAY);
  };

  // Scrolling only moves the thumb: where the months are on the page does not change
  handleScroll = () => {
    if (!this.state.isScrolling) {
      this.setState({ isScrolling: true });
    }
    this.scheduler.cancelTimeout(this.scrollActiveTimeout);
    this.scrollActiveTimeout = this.scheduler.timeout(() => {
      this.setState({ isScrolling: false });
    }, SCROLL_ACTIVE_TIMEOUT);

    this.scheduler.cancelFrame(this.scrollFrame);
    this.scrollFrame = this.scheduler.frame(this.updateScrollPosition);
  };

  updateScrollPosition = () => {
    const navbar = document.querySelector('.navbar');

    this.setState({
      scrollTop: currentScrollTop(),
      scrollHeight: document.documentElement.scrollHeight,
      clientHeight: window.innerHeight,
      navbarHeight: navbar ? navbar.getBoundingClientRect().height : 0
    });
  };

  measureMonths = () => {
    const months = groupByMonth(this.props.photos || []);

    if (months.length === 0) {
      this.setState({ labels: [] });
      return;
    }

    this.measureAfterLayout(months, 0);
  };

  // Wait two animation frames so the layout is complete, then measure.
  // The grid may not have its images yet, so try again a few times.
  measureAfterLayout = (months, attempt) => {
    this.scheduler.frame(() => {
      this.scheduler.frame(() => {
        // Grid images carry data-photo-index. Do not fall back to DOM order:
        // the masonry layout is column-major, so DOM order is not photo order.
        const images = document.querySelectorAll('img[data-photo-index]');

        if (images.length === 0) {
          if (attempt < MAX_MEASURE_TRIES) {
            this.scheduler.timeout(() => this.measureAfterLayout(months, attempt + 1), MEASURE_RETRY_DELAY);
          }
          return;
        }

        this.setState({ labels: this.labelsFor(months, images) });
      });
    });
  };

  // The months whose first photo is in the grid, each with its position on the page, thinned to fit
  labelsFor(months, images) {
    const imageByIndex = new Map();
    images.forEach((img) => {
      const index = parseInt(img.getAttribute('data-photo-index') || '-1', 10);
      if (!imageByIndex.has(index)) imageByIndex.set(index, img);
    });

    const scrollTop = currentScrollTop();
    const { headerHeight } = this.props;
    const positioned = months
      .filter((month) => imageByIndex.has(month.firstIndex))
      .map((month) => {
        const imageTop = imageByIndex.get(month.firstIndex).getBoundingClientRect().top;
        return { ...month, position: pagePosition(imageTop, scrollTop, headerHeight) };
      })
      .sort((a, b) => a.position - b.position);

    const track = this.timelineRef.current?.clientHeight || window.innerHeight;
    return selectLabels(positioned, maxLabelsFor(track));
  }

  handleLabelClick = (month) => {
    window.scrollTo({ top: month.position, behavior: 'smooth' });
  };

  render() {
    const { scrollTop, scrollHeight, clientHeight, navbarHeight, isScrolling, labels } = this.state;
    const { photos } = this.props;

    // Always render if we have photos, even if scroll calculations aren't ready yet
    if (!photos || photos.length === 0) {
      return null;
    }

    const track = trackHeight(clientHeight, navbarHeight);
    const page = { scrollTop, scrollHeight, clientHeight };
    // Until the page is known to be taller than the window there is no thumb,
    // and the labels are spread evenly down the track
    const scrollable = scrollHeight > clientHeight;
    const thumb = scrollable ? thumbGeometry(page, track) : null;
    const trackStyle = scrollable
      ? { height: `${track}px`, marginTop: `${TRACK_MARGIN / 2}px`, marginBottom: `${TRACK_MARGIN / 2}px` }
      : { height: `${track}px` };

    return (
      <div
        ref={this.timelineRef}
        className={`timeline-scrollbar${isScrolling ? ' is-scrolling' : ''}`}
        style={{ top: `${navbarHeight}px`, bottom: '0' }}
      >
        <div className="timeline-track" style={trackStyle}>
          {thumb && <div className="timeline-thumb" style={{ top: `${thumb.top}px`, height: `${thumb.height}px` }} />}
          {labels.map((month, index) => (
            <TimelineLabel
              key={month.key}
              month={month}
              top={scrollable ? labelTop(month.position, page, track) : evenLabelTop(index, labels.length, track)}
              onSelect={this.handleLabelClick}
            />
          ))}
        </div>
      </div>
    );
  }
}

export default TimelineScrollbar;
