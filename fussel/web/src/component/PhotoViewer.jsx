import { Component } from 'react';
import Modal from 'react-modal';
import { HashNavigation, Keyboard, Navigation } from 'swiper/modules';
import { Swiper, SwiperSlide } from 'swiper/react';
import 'swiper/css';
import 'swiper/css/navigation';
import { site_data } from '../gallery.js';
import { readSetting, Scheduler, saveSetting } from './browser';
import FaceTagOverlay from './FaceTagOverlay';
import Icon from './Icon';
import PhotoInfoPanel from './PhotoInfoPanel';
import { findPhotoIndex } from './photoList';
import { photoKey, photoPath } from './photoPaths';

Modal.setAppElement('#app');

const toolbarBtnClass = (active = false) =>
  [
    'inline-flex h-8 w-8 sm:h-9 sm:w-9 items-center justify-center rounded-full border text-sm text-white transition-all cursor-pointer disabled:cursor-not-allowed disabled:opacity-35 disabled:hover:scale-100',
    active
      ? 'border-white/50 bg-white/25'
      : 'border-white/15 bg-white/10 hover:border-white/30 hover:bg-white/20 hover:scale-105'
  ].join(' ');

// The full screen photo viewer: a Swiper of the photos with zoom, pan, face tags and an info panel.
// Which photo is shown (currentIndex) is held by the parent, so a click in the grid can pick it.
//   isOpen, photos, params (the route's params), currentIndex, onIndexChange(index),
//   onClose() to go back to the grid, onLeave(path) to follow a link out of the viewer
export default class PhotoViewer extends Component {
  constructor(props) {
    super(props);
    this.state = {
      showPhotoInfo: readSetting('fussel_showPhotoInfo') === 'true',
      showFaceTags: readSetting('fussel_showFaceTags') === 'true',
      zoomLevel: 1.0,
      panX: 0,
      panY: 0,
      isDragging: false
    };
    this.swiperRef = null;
    this.dragStartX = 0;
    this.dragStartY = 0;
    this.dragStartPanX = 0;
    this.dragStartPanY = 0;
    this.currentImageRef = null;
    this._isDragging = false; // Synchronous flag for dragging state
    this.scheduler = new Scheduler();
  }

  // Swiper's own lookup takes the first slide with the URL's hash. People views
  // can hold several photos with that URL, so stay on the current one if it matches.
  getSlideIndexForHash = (swiper, hash) => {
    const matches = (slide) => slide?.getAttribute('data-hash') === hash;
    const current = this.props.currentIndex;
    if (matches(swiper.slides[current])) {
      return current;
    }
    return Math.max(0, Array.from(swiper.slides).findIndex(matches));
  };

  handleSlideChange = (swiper) => {
    const newIndex = swiper.activeIndex;
    // Reset zoom when slide changes
    this._isDragging = false;
    this.props.onIndexChange(newIndex);
    this.setState({
      zoomLevel: 1.0,
      panX: 0,
      panY: 0,
      isDragging: false
    });

    // Update refs when slide changes - find the new active image
    // Use requestAnimationFrame to ensure slide transition is complete
    this.scheduler.frame(() => {
      this.scheduler.frame(() => {
        // Back can close the viewer, destroying the Swiper, before this runs
        const activeSlide = swiper.slides?.[newIndex];
        if (activeSlide) {
          const img = activeSlide.querySelector('.swiper-image');
          const container = activeSlide.querySelector('.swiper-slide-content');
          if (img && container) {
            this.imageRef = img;
            this.currentImageRef = img;
            this.slideContentRef = container;
            // Trigger recalculation after refs are updated
            if (this.state.showFaceTags) {
              this.forceUpdate();
            }
          }
        }
      });
    });
  };

  togglePhotoInfo = () => {
    this.setState((prevState) => {
      const newState = { showPhotoInfo: !prevState.showPhotoInfo };
      // Persist photo info toggle state to localStorage
      saveSetting('fussel_showPhotoInfo', newState.showPhotoInfo.toString());
      return newState;
    });
  };

  handleDownload = (photo) => {
    if (!photo?.originalSrc) return;

    // Create a temporary anchor element to trigger download
    const link = document.createElement('a');
    link.href = photo.originalSrc;
    link.download = photo.name;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  toggleFaceTags = () => {
    this.setState((prevState) => {
      const newState = { showFaceTags: !prevState.showFaceTags };
      // Persist face tag toggle state to localStorage
      saveSetting('fussel_showFaceTags', newState.showFaceTags.toString());
      return newState;
    });
  };

  // How far the image can be panned from the centre at this zoom level: its overflow
  // beyond the container, shared between both sides. null when no image is on screen.
  panLimits = (zoomLevel) => {
    const img = this.currentImageRef;
    const container = img?.parentElement;
    if (!container) {
      return null;
    }
    const containerRect = container.getBoundingClientRect();
    // offsetWidth/Height are the unscaled layout size; the CSS scale() multiplies them
    return {
      x: Math.max(0, (img.offsetWidth * zoomLevel - containerRect.width) / 2),
      y: Math.max(0, (img.offsetHeight * zoomLevel - containerRect.height) / 2)
    };
  };

  // Keep the pan offset within the zoomed image's overflow at the given zoom
  // level; at 1x there is nothing to pan, so it resets to the centre.
  clampPan = (zoomLevel, panX, panY) => {
    const limits = zoomLevel > 1.0 ? this.panLimits(zoomLevel) : null;
    if (!limits) {
      return { panX: 0, panY: 0 };
    }
    return {
      panX: Math.max(-limits.x, Math.min(limits.x, panX)),
      panY: Math.max(-limits.y, Math.min(limits.y, panY))
    };
  };

  // Zoom handlers
  handleZoomIn = () => {
    this.setState((prevState) => {
      const zoomLevel = Math.min(4.0, prevState.zoomLevel + 0.25);
      return { zoomLevel, ...this.clampPan(zoomLevel, prevState.panX, prevState.panY) };
    });
  };

  handleZoomOut = () => {
    this.setState((prevState) => {
      const zoomLevel = Math.max(1.0, prevState.zoomLevel - 0.25);
      return { zoomLevel, ...this.clampPan(zoomLevel, prevState.panX, prevState.panY) };
    });
  };

  handleResetZoom = () => {
    this._isDragging = false;
    this.setState({
      zoomLevel: 1.0,
      panX: 0,
      panY: 0,
      isDragging: false
    });
  };

  // Keyboard handlers
  handleKeyDown = (e) => {
    if (!this.props.isOpen) return;

    // Escape key behavior:
    // - If zoomed in: reset zoom
    // - If not zoomed: close modal
    if (e.key === 'Escape') {
      e.preventDefault();
      e.stopPropagation();
      if (this.state.zoomLevel > 1.0) {
        this.handleResetZoom();
      } else {
        this.props.onClose();
      }
      return;
    }

    // + and - zoom (= is + without Shift on many layouts); leave Ctrl/Cmd +/- to the browser
    if (!e.ctrlKey && !e.metaKey && !e.altKey) {
      if (e.key === '+' || e.key === '=') {
        e.preventDefault();
        e.stopPropagation();
        this.handleZoomIn();
        return;
      }
      if (e.key === '-' || e.key === '_') {
        e.preventDefault();
        e.stopPropagation();
        this.handleZoomOut();
        return;
      }
    }

    // Arrow keys for panning when zoomed. Each key reveals that side of the image,
    // so the image moves the other way.
    const panSteps = { ArrowLeft: [50, 0], ArrowRight: [-50, 0], ArrowUp: [0, 50], ArrowDown: [0, -50] };
    if (this.state.zoomLevel > 1.0 && this.currentImageRef && panSteps[e.key]) {
      e.preventDefault();
      e.stopPropagation();
      if (this.currentImageRef.parentElement) {
        const [stepX, stepY] = panSteps[e.key];
        this.setState(this.clampPan(this.state.zoomLevel, this.state.panX + stepX, this.state.panY + stepY));
      }
    }
  };

  // Double-click to zoom
  handleDoubleClick = (e) => {
    // Only handle double-clicks on images
    if (e.target.tagName !== 'IMG') return;

    // Don't handle if double-clicking on a face tag label
    if (e.target.closest('.face-tag-label')) return;

    e.preventDefault();
    e.stopPropagation();

    if (this.state.zoomLevel > 1.0) {
      // If zoomed, reset to normal (fit to screen)
      this.handleResetZoom();
    } else {
      // If not zoomed, zoom to 100% (2.0x)
      this.setState({
        zoomLevel: 2.0,
        panX: 0,
        panY: 0
      });
    }
  };

  // Mouse drag handlers - use pointer events for better compatibility
  handlePointerDown = (e) => {
    // Only handle when zoomed
    if (this.state.zoomLevel <= 1.0) {
      return;
    }

    // Find the image - could be target or within currentTarget
    let imgElement = e.target;
    if (e.target.tagName !== 'IMG') {
      // If clicking on container, find the image
      imgElement = e.currentTarget.querySelector('.swiper-image');
      if (!imgElement) {
        return;
      }
    }

    // Don't handle if clicking on a face tag label (those should navigate)
    if (e.target.closest('.face-tag-label')) {
      return;
    }

    e.preventDefault();
    e.stopPropagation();
    // Called with native events (the image's capture listener) and React
    // SyntheticEvents (onPointerDown/onMouseDown), which lack this method.
    (e.nativeEvent || e).stopImmediatePropagation();

    // Disable Swiper interactions when panning
    if (this.swiperRef) {
      this.swiperRef.allowTouchMove = false;
      this.swiperRef.simulateTouch = false;
      if (this.swiperRef.keyboard) {
        this.swiperRef.keyboard.disable();
      }
      // Disable Swiper's mouse event handling
      if (this.swiperRef.touchEventsData) {
        this.swiperRef.touchEventsData.touchesStart = {};
        this.swiperRef.touchEventsData.touchesCurrent = {};
      }
    }

    // Set synchronous flag immediately (before async setState)
    this._isDragging = true;
    this.dragStartX = e.clientX;
    this.dragStartY = e.clientY;
    this.dragStartPanX = this.state.panX;
    this.dragStartPanY = this.state.panY;
    this.currentImageRef = imgElement;

    // Update state (async)
    this.setState({ isDragging: true });

    // Use capture phase to catch events before Swiper
    document.addEventListener('pointercancel', this.handlePointerUp, { capture: true });
    document.addEventListener('pointermove', this.handlePointerMove, { capture: true, passive: false });
    document.addEventListener('pointerup', this.handlePointerUp, { capture: true });
  };

  handlePointerMove = (e) => {
    // Use synchronous flag since setState is async
    if (!this._isDragging || this.state.zoomLevel <= 1.0) {
      return;
    }

    if (!this.currentImageRef) {
      const currentSlide = document.querySelector('.swiper-slide-active .swiper-image');
      if (currentSlide) {
        this.currentImageRef = currentSlide;
      } else {
        return;
      }
    }

    e.preventDefault();
    e.stopPropagation();
    e.stopImmediatePropagation();

    if (!this.currentImageRef.parentElement) return;

    this.setState(
      this.clampPan(
        this.state.zoomLevel,
        this.dragStartPanX + e.clientX - this.dragStartX,
        this.dragStartPanY + e.clientY - this.dragStartY
      )
    );
  };

  handlePointerUp = () => {
    if (this._isDragging || this.state.isDragging) {
      this._isDragging = false;
      this.setState({ isDragging: false });

      if (this.swiperRef) {
        if (this.state.zoomLevel === 1.0) {
          this.swiperRef.allowTouchMove = true;
          this.swiperRef.simulateTouch = true;
          if (this.swiperRef.keyboard) {
            this.swiperRef.keyboard.enable();
          }
        }
      }

      document.removeEventListener('pointercancel', this.handlePointerUp, { capture: true });
      document.removeEventListener('pointermove', this.handlePointerMove, { capture: true });
      document.removeEventListener('pointerup', this.handlePointerUp, { capture: true });
    }
  };

  componentDidMount() {
    window.addEventListener('keydown', this.handleKeyDown, true);
  }

  componentDidUpdate(prevProps, prevState) {
    // Reset zoom/pan and clear any active drag listeners when the viewer closes
    if (prevProps.isOpen && !this.props.isOpen) {
      if (this._isDragging) {
        this.handlePointerUp();
      }
      if (this.state.zoomLevel !== 1.0 || this.state.panX !== 0 || this.state.panY !== 0) {
        this.setState({ zoomLevel: 1.0, panX: 0, panY: 0, isDragging: false });
      }
      return;
    }

    // Disable/enable Swiper keyboard and touch based on zoom level
    if (this.swiperRef) {
      if (this.swiperRef.keyboard) {
        if (this.state.zoomLevel > 1.0 && prevState.zoomLevel <= 1.0) {
          // Just zoomed in - disable Swiper keyboard
          this.swiperRef.keyboard.disable();
        } else if (this.state.zoomLevel <= 1.0 && prevState.zoomLevel > 1.0) {
          // Just zoomed out - enable Swiper keyboard
          this.swiperRef.keyboard.enable();
        }
      }
      // Update allowTouchMove dynamically
      if (this.state.zoomLevel > 1.0) {
        this.swiperRef.allowTouchMove = false;
      } else {
        this.swiperRef.allowTouchMove = true;
      }
    }

    // Update photo index if the URL changed (e.g., clicking a photo in gallery) or the list did
    // (the people filter or the sort order changed)
    if (
      this.swiperRef &&
      this.props.params.image &&
      (prevProps.params.image !== this.props.params.image || prevProps.photos !== this.props.photos)
    ) {
      // Use albumSlug from URL params if available for disambiguation
      const albumSlug = this.props.params.albumSlug;
      const photoIndex = findPhotoIndex(this.props.photos, this.props.params.image, albumSlug, this.props.currentIndex);
      if (photoIndex !== -1 && photoIndex !== this.props.currentIndex) {
        this.props.onIndexChange(photoIndex);
        this.swiperRef.slideTo(photoIndex);
      }
    }
  }

  componentWillUnmount() {
    window.removeEventListener('keydown', this.handleKeyDown, true);
    // Clean up drag listeners and pending frames and timers
    document.removeEventListener('pointercancel', this.handlePointerUp, { capture: true });
    document.removeEventListener('pointermove', this.handlePointerMove, { capture: true });
    document.removeEventListener('pointerup', this.handlePointerUp, { capture: true });
    this.scheduler.cancelAll();
  }

  render() {
    const { photos: displayPhotos, currentIndex } = this.props;
    const totalPhotos = displayPhotos.length;
    const currentPhoto = displayPhotos[currentIndex] || null;
    const allowDownload = site_data.allow_download;

    return (
      <Modal
        isOpen={this.props.isOpen}
        onRequestClose={this.props.onClose}
        contentLabel="Photo viewer"
        preventScroll={true}
        // react-modal adds these classes while open; index.css locks scrolling with them
        htmlOpenClassName="ReactModal__Html--open"
        style={{
          overlay: {
            backgroundColor: 'rgba(0, 0, 0, 0.94)',
            zIndex: 9999
          },
          content: {
            inset: '0',
            padding: '0',
            backgroundColor: '#000',
            border: 'none',
            borderRadius: '0',
            outline: 'none',
            display: 'flex',
            flexDirection: 'column',
            zIndex: 10000
          }
        }}
      >
        <div className="modal-info-bar flex min-h-14 shrink-0 flex-wrap items-center justify-between gap-x-2 gap-y-1.5 border-b border-white/10 bg-black/80 px-2.5 py-2 backdrop-blur-md sm:flex-nowrap sm:gap-3 sm:px-4">
          <div className="flex min-w-0 items-center gap-2 sm:gap-3">
            <span className="photo-counter shrink-0 rounded-full border border-white/15 bg-white/10 px-2.5 py-0.5 text-xs font-semibold tabular-nums text-white sm:px-3 sm:py-1">
              {currentIndex + 1} / {totalPhotos}
            </span>
            {currentPhoto?.name && (
              <span className="hidden truncate text-sm text-white/80 sm:inline">{currentPhoto.name}</span>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-1 sm:gap-2">
            <button
              type="button"
              className={`modal-info-button ${toolbarBtnClass()}`}
              onClick={this.handleZoomIn}
              disabled={this.state.zoomLevel >= 4.0}
              title="Zoom in (+)"
              aria-label="Zoom in"
            >
              <Icon name="search-plus" />
            </button>
            <button
              type="button"
              className={`modal-info-button ${toolbarBtnClass()}`}
              onClick={this.handleZoomOut}
              disabled={this.state.zoomLevel <= 1.0}
              title="Zoom out (-)"
              aria-label="Zoom out"
            >
              <Icon name="search-minus" />
            </button>
            {this.state.zoomLevel > 1.0 && (
              <button
                type="button"
                className="modal-info-button inline-flex h-8 w-8 items-center justify-center gap-1.5 rounded-full border border-white/20 bg-white/15 text-xs font-semibold tabular-nums text-white transition-all hover:border-white/35 hover:bg-white/25 cursor-pointer sm:h-9 sm:w-auto sm:px-3"
                onClick={this.handleResetZoom}
                title="Reset zoom (Escape)"
                aria-label={`Reset zoom (${Math.round(this.state.zoomLevel * 100)}%)`}
              >
                <Icon name="compress" />
                <span className="hidden sm:inline">{Math.round(this.state.zoomLevel * 100)}%</span>
              </button>
            )}
            {currentPhoto?.faces && currentPhoto.faces.length > 0 && (
              <button
                type="button"
                className={`modal-info-button ${this.state.showFaceTags ? 'is-active' : ''} ${toolbarBtnClass(this.state.showFaceTags)}`}
                onClick={this.toggleFaceTags}
                title="Toggle face tags"
                aria-label="Toggle face tags"
                aria-pressed={this.state.showFaceTags}
              >
                <Icon name="user-friends" />
              </button>
            )}
            {site_data.allow_download && currentPhoto?.originalSrc && (
              <button
                type="button"
                className={`modal-info-button ${toolbarBtnClass()}`}
                onClick={() => this.handleDownload(currentPhoto)}
                title="Download original photo"
                aria-label="Download original photo"
              >
                <Icon name="download" />
              </button>
            )}
            <button
              type="button"
              className={`modal-info-button ${this.state.showPhotoInfo ? 'is-active' : ''} ${toolbarBtnClass(this.state.showPhotoInfo)}`}
              onClick={this.togglePhotoInfo}
              title="Toggle photo info"
              aria-label="Toggle photo info"
              aria-pressed={this.state.showPhotoInfo}
            >
              <Icon name="info-circle" />
            </button>
            <button
              type="button"
              className={`modal-close-button ml-1 ${toolbarBtnClass()}`}
              onClick={this.props.onClose}
              aria-label="Close viewer"
              title="Close viewer"
            >
              <Icon name="times" />
            </button>
          </div>
        </div>

        <div className="modal-body flex min-h-0 flex-1 flex-col md:flex-row">
          <div className="modal-photo-area relative min-h-0 min-w-0 flex-1 overflow-hidden">
            <Swiper
              slidesPerView={1}
              onSlideChange={this.handleSlideChange}
              onSwiper={(swiper) => {
                this.swiperRef = swiper;
                // Set initial photo index if opening from URL hash
                // Use displayPhotos which is already filtered and sorted
                if (this.props.params.image) {
                  // Use albumSlug from URL params if available for disambiguation
                  const albumSlug = this.props.params.albumSlug;
                  const photoIndex = findPhotoIndex(displayPhotos, this.props.params.image, albumSlug, currentIndex);
                  if (photoIndex !== -1) {
                    this.props.onIndexChange(photoIndex);
                    // Use requestAnimationFrame to ensure DOM is ready
                    this.scheduler.frame(() => {
                      swiper.slideTo(photoIndex);
                    });
                  } else {
                    // The URL's photo is not in this list (a filter removed it): the viewer shows
                    // the slide Swiper picked, and only that slide and its neighbours have an image
                    this.props.onIndexChange(swiper.activeIndex);
                  }
                }
              }}
              navigation={{
                enabled: this.state.zoomLevel === 1.0
              }}
              keyboard={{
                enabled: this.state.zoomLevel === 1.0
              }}
              allowTouchMove={this.state.zoomLevel === 1.0}
              simulateTouch={this.state.zoomLevel === 1.0}
              hashNavigation={{
                watchState: true,
                getSlideIndex: this.getSlideIndexForHash,
                // One history entry for the viewer, not one per slide
                replaceState: true
              }}
              modules={[Keyboard, HashNavigation, Navigation]}
              className={`swiper ${this.state.zoomLevel > 1.0 ? 'swiper-zoomed' : ''}`}
            >
              {displayPhotos.map((x, i) => {
                const isCurrent = i === currentIndex;
                // Only the current photo and its neighbours get an <img>, so opening
                // one photo does not download the whole collection at full size.
                const nearCurrent = Math.abs(i - currentIndex) <= 1;
                const collectionType = this.props.params.collectionType || 'photos';
                const collection = this.props.params.collection;

                const hashUrl = photoPath(collectionType, collection, x);

                return (
                  <SwiperSlide key={photoKey(x)} slug={x.slug} data-hash={hashUrl}>
                    <div
                      className="swiper-slide-content"
                      onPointerDown={this.state.zoomLevel > 1.0 && isCurrent ? this.handlePointerDown : undefined}
                      style={
                        this.state.zoomLevel > 1.0 && isCurrent ? { cursor: 'grab', touchAction: 'none' } : undefined
                      }
                    >
                      {nearCurrent && (
                        <img
                          title={x.name}
                          alt={x.name}
                          src={x.src}
                          loading="lazy"
                          className={`swiper-image ${this.state.zoomLevel > 1.0 && isCurrent ? 'zoomed' : ''}`}
                          data-slug={x.slug}
                          draggable={allowDownload && this.state.zoomLevel === 1.0}
                          onContextMenu={allowDownload ? undefined : (e) => e.preventDefault()}
                          onDoubleClick={this.handleDoubleClick}
                          style={
                            this.state.zoomLevel > 1.0 && isCurrent
                              ? {
                                  transform: `translate(calc(-50% + ${this.state.panX}px), calc(-50% + ${this.state.panY}px)) scale(${this.state.zoomLevel})`,
                                  transition: this._isDragging ? 'none' : 'transform 0.2s ease',
                                  // Panning is handled by the pointer handlers, so the browser must not scroll or zoom
                                  touchAction: 'none'
                                }
                              : undefined
                          }
                          ref={(imgEl) => {
                            if (!imgEl) return;
                            if (isCurrent) {
                              this.imageRef = imgEl;
                              this.currentImageRef = imgEl;
                              this.slideContentRef = imgEl.parentElement;
                            }
                            // Remove any previous native capture listener before deciding whether to attach
                            if (imgEl._panHandler) {
                              imgEl.removeEventListener('pointerdown', imgEl._panHandler, { capture: true });
                              imgEl._panHandler = null;
                            }
                            // Attach native event listener directly while zoomed to bypass React/Swiper
                            if (this.state.zoomLevel > 1.0 && isCurrent) {
                              imgEl._panHandler = (e) => {
                                this.handlePointerDown(e);
                              };
                              imgEl.addEventListener('pointerdown', imgEl._panHandler, { capture: true });
                            }
                          }}
                          onLoad={(e) => {
                            // Update refs for the currently active photo when its image loads
                            // Check both slug and index to ensure we're updating the right image
                            const currentPhoto = displayPhotos[currentIndex];
                            if (currentPhoto === x) {
                              this.imageRef = e.target;
                              this.currentImageRef = e.target;
                              this.slideContentRef = e.target.parentElement;
                              // Force update when image loads so FaceTagOverlay can recalculate
                              if (this.state.showFaceTags) {
                                this.scheduler.frame(() => {
                                  this.scheduler.frame(() => {
                                    this.scheduler.timeout(() => {
                                      this.forceUpdate();
                                    }, 50);
                                  });
                                });
                              }
                            }
                          }}
                        />
                      )}
                      {this.state.showFaceTags &&
                        this.state.zoomLevel === 1.0 &&
                        x.faces &&
                        x.faces.length > 0 &&
                        isCurrent &&
                        this.imageRef &&
                        this.slideContentRef &&
                        this.imageRef.complete &&
                        this.imageRef.naturalWidth > 0 &&
                        this.imageRef.naturalHeight > 0 && (
                          <FaceTagOverlay
                            key={photoKey(x)}
                            faces={x.faces}
                            imageRef={this.imageRef}
                            containerRef={this.slideContentRef}
                            originalWidth={x.width}
                            originalHeight={x.height}
                            navigate={this.props.navigate}
                            onLeaveViewer={this.props.onLeave}
                          />
                        )}
                    </div>
                  </SwiperSlide>
                );
              })}
            </Swiper>
          </div>
          {this.state.showPhotoInfo && currentPhoto && (
            <PhotoInfoPanel photo={currentPhoto} onFollow={this.props.onLeave} onClose={this.togglePhotoInfo} />
          )}
        </div>
      </Modal>
    );
  }
}
