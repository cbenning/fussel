import React, { Component } from 'react';
import './Collection.css';
import { Scheduler } from './browser';
import {
  evenLabelTop, groupByMonth, labelTop, maxLabelsFor, pagePosition, selectLabels, thumbGeometry, trackHeight
} from './timeline';

class TimelineScrollbar extends Component {
  constructor(props) {
    super(props);
    this.state = {
      scrollTop: 0,
      scrollHeight: 0,
      clientHeight: 0,
      navbarHeight: 0,
      datePositions: [],
      visibleLabels: []
    };
    this.timelineRef = React.createRef();
    this.scrollTimeout = null;
    this.rafId = null;
    this.cachedHeaderHeight = null; // Cache header height to prevent recalculation
    this.scheduler = new Scheduler(); // Delayed recalculations, cancelled on unmount
  }

  componentDidMount() {
    // Cache header height immediately
    this.cachedHeaderHeight = this.props.headerHeight;
    // Initial scroll position update
    this.updateScrollPosition();
    // Calculate positions after a short delay to ensure DOM is ready
    this.scheduler.timeout(() => {
      // Re-cache header height after DOM is ready
      this.cachedHeaderHeight = this.props.headerHeight;
      this.calculateDatePositions();
      this.updateScrollPosition();
    }, 500); // Increased delay to ensure images are loaded
    this.setupScrollListener();
    window.addEventListener('resize', this.handleResize);
  }

  componentDidUpdate(prevProps) {
    if (prevProps.photos !== this.props.photos || 
        prevProps.sortOrder !== this.props.sortOrder) {
      // Delay to ensure DOM is ready
      this.scheduler.timeout(() => {
        this.calculateDatePositions();
        this.updateScrollPosition();
      }, 100);
    }
    // Update cached header height if it changed, but don't recalculate positions
    if (prevProps.headerHeight !== this.props.headerHeight) {
      this.cachedHeaderHeight = this.props.headerHeight;
    }
  }

  componentWillUnmount() {
    this.removeScrollListener();
    window.removeEventListener('resize', this.handleResize);
    if (this.rafId) {
      cancelAnimationFrame(this.rafId);
    }
    if (this.scrollTimeout) {
      clearTimeout(this.scrollTimeout);
    }
    this.scheduler.cancelAll();
  }

  handleResize = () => {
    if (this.scrollTimeout) {
      clearTimeout(this.scrollTimeout);
    }
    this.scrollTimeout = setTimeout(() => {
      this.calculateDatePositions();
      this.updateScrollPosition();
    }, 100);
  }

  setupScrollListener = () => {
    // Always use window scroll for the gallery
    window.addEventListener('scroll', this.handleScroll, { passive: true });
  }

  removeScrollListener = () => {
    window.removeEventListener('scroll', this.handleScroll);
  }

  handleScroll = () => {
    if (this.rafId) {
      cancelAnimationFrame(this.rafId);
    }
    this.rafId = requestAnimationFrame(() => {
      // Only update scroll position, don't recalculate date positions
      this.updateScrollPosition();
    });
  }

  updateScrollPosition = () => {
    const scrollTop = window.pageYOffset || document.documentElement.scrollTop;
    const scrollHeight = document.documentElement.scrollHeight;
    const clientHeight = window.innerHeight;
    
    // Get navbar height
    const navbar = document.querySelector('.navbar');
    const navbarHeight = navbar ? navbar.getBoundingClientRect().height : 0;

    this.setState({
      scrollTop,
      scrollHeight,
      clientHeight,
      navbarHeight
    });
  }

  calculateDatePositions = () => {
    const months = groupByMonth(this.props.photos || []);

    if (months.length === 0) {
      this.setState({ datePositions: [], visibleLabels: [] });
      return;
    }

    // Wait for images to be rendered, then calculate positions
    // Use multiple requestAnimationFrame calls to ensure layout is complete
    const tryCalculate = (attempt = 0) => {
      this.scheduler.frame(() => {
        this.scheduler.frame(() => {
          // Grid images carry data-photo-index. Do not fall back to DOM order:
          // the masonry layout is column-major, so DOM order is not photo order.
          const galleryImages = document.querySelectorAll('img[data-photo-index]');

          if (galleryImages.length === 0 && attempt < 15) {
            // Images not ready yet, try again after a short delay
            this.scheduler.timeout(() => tryCalculate(attempt + 1), 200);
            return;
          }

          if (galleryImages.length === 0) {
            // Give up after attempts
            return;
          }

          const { headerHeight } = this.props;
          const scrollTop = window.pageYOffset || document.documentElement.scrollTop;
          // Use cached header height for consistency
          const effectiveHeaderHeight = this.cachedHeaderHeight !== null ? this.cachedHeaderHeight : (headerHeight || 0);

          const datePositions = [];
          months.forEach((month) => {
            const firstPhotoImage = Array.from(galleryImages).find(img => {
              const photoIndex = parseInt(img.getAttribute('data-photo-index') || '-1', 10);
              return photoIndex === month.firstIndex;
            });

            if (firstPhotoImage) {
              const imageTop = firstPhotoImage.getBoundingClientRect().top;
              datePositions.push({ ...month, position: pagePosition(imageTop, scrollTop, effectiveHeaderHeight) });
            }
          });

          datePositions.sort((a, b) => a.position - b.position);

          // Select visible labels based on available space
          const track = this.timelineRef.current?.clientHeight || window.innerHeight;
          const visibleLabels = selectLabels(datePositions, maxLabelsFor(track));

          this.setState({ datePositions, visibleLabels });
        });
      });
    };

    tryCalculate();
  }

  handleLabelClick = (datePosition) => {
    // Simply scroll to the position where this date's photos are
    // The label is already positioned where the scroll indicator will be for this scroll position
    window.scrollTo({
      top: datePosition.position,
      behavior: 'smooth'
    });
  }

  render() {
    const { scrollTop, scrollHeight, clientHeight, navbarHeight, visibleLabels } = this.state;
    const { photos } = this.props;

    // Always render if we have photos, even if scroll calculations aren't ready yet
    if (!photos || photos.length === 0) {
      return null;
    }

    const timelineTop = navbarHeight;
    const track = trackHeight(clientHeight, navbarHeight);

    // If scrollHeight isn't calculated yet, show a minimal timeline
    if (!scrollHeight || scrollHeight <= clientHeight) {
      return (
        <div
          ref={this.timelineRef}
          className="timeline-scrollbar"
          style={{ top: `${timelineTop}px`, bottom: '0' }}
        >
          <div className="timeline-track" style={{ height: `${track}px` }}>
            {visibleLabels.map((label, index) => (
              <button
                key={label.key}
                className="timeline-label"
                style={{
                  top: `${evenLabelTop(index, visibleLabels.length, track)}px`
                }}
                onClick={() => this.handleLabelClick(label)}
                title={`${label.label} (${label.photoCount} photo${label.photoCount !== 1 ? 's' : ''})`}
              >
                {label.label}
              </button>
            ))}
          </div>
        </div>
      );
    }

    const page = { scrollTop, scrollHeight, clientHeight };
    const thumb = thumbGeometry(page, track);

    return (
      <div
        ref={this.timelineRef}
        className="timeline-scrollbar"
        style={{ top: `${timelineTop}px`, bottom: '0' }}
      >
        <div className="timeline-track" style={{ height: `${track}px`, marginTop: '20px', marginBottom: '20px' }}>
          <div
            className="timeline-thumb"
            style={{
              top: `${thumb.top}px`,
              height: `${thumb.height}px`
            }}
          />
          {visibleLabels.map((label) => (
            <button
              key={label.key}
              className="timeline-label"
              style={{
                top: `${labelTop(label.position, page, track)}px`
              }}
              onClick={() => this.handleLabelClick(label)}
              title={`${label.label} (${label.photoCount} photo${label.photoCount !== 1 ? 's' : ''})`}
            >
              {label.label}
            </button>
          ))}
        </div>
      </div>
    );
  }
}

export default TimelineScrollbar;
