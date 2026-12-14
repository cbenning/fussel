import React, { Component } from "react";
import { MasonryPhotoAlbum } from "react-photo-album";
import "react-photo-album/masonry.css";
import withRouter from './withRouter';
import { albums_data } from "../gallery.js"
import { people_data } from "../gallery.js"
import { photos_data } from "../gallery.js"
import { site_data } from "../gallery.js"
import { Keyboard, Pagination, HashNavigation, Navigation } from "swiper/modules";
import { Swiper, SwiperSlide } from 'swiper/react';
import 'swiper/css';
import 'swiper/css/navigation'
import 'swiper/css/pagination'
import Modal from 'react-modal';
import { Scheduler, readSetting, saveSetting } from "./browser";

import { Link } from "react-router";
import "./Collection.css";
import TimelineScrollbar from "./TimelineScrollbar";
import Icon from "./Icon";

Modal.setAppElement('#app');

// Photo slugs are unique only within an album, so views that mix albums key
// photos on album and slug. Photos in albums.json and people.json carry no
// albumSlug; their src (which includes the album folder) is unique instead.
const photoKey = (photo) =>
  photo.albumSlug ? `${photo.albumSlug}/${photo.slug}` : (photo.src || photo.slug);

// FaceTagOverlay component for displaying face rectangles
export class FaceTagOverlay extends Component {
  constructor(props) {
    super(props);
    this.state = {
      offsetX: 0,
      offsetY: 0,
      scale: 1
    };
    this.scheduler = new Scheduler();
  }

  componentDidMount() {
    // Wait for next frame to ensure DOM is ready
    this.scheduler.frame(() => {
      this.scheduler.frame(() => {
        this.calculateDimensions();
      });
    });
    
    this.resizeHandler = () => {
      this.calculateDimensions();
    };
    window.addEventListener('resize', this.resizeHandler);
  }

  componentDidUpdate(prevProps) {
    // Recalculate when image, container refs, or original dimensions change
    if (prevProps.imageRef !== this.props.imageRef || 
        prevProps.containerRef !== this.props.containerRef ||
        prevProps.originalWidth !== this.props.originalWidth ||
        prevProps.originalHeight !== this.props.originalHeight) {
      // Use double requestAnimationFrame to ensure layout is complete
      this.scheduler.frame(() => {
        this.scheduler.frame(() => {
          this.calculateDimensions();
        });
      });
    }
  }

  componentWillUnmount() {
    if (this.resizeHandler) {
      window.removeEventListener('resize', this.resizeHandler);
    }
    this.scheduler.cancelAll();
  }

  calculateDimensions = () => {
    const { imageRef, containerRef, originalWidth, originalHeight } = this.props;
    
    // Validate all required props and refs
    if (!imageRef || !containerRef || !originalWidth || originalWidth === 0 || !originalHeight || originalHeight === 0) {
      return;
    }

    // Ensure image is fully loaded before calculating (naturalWidth/Height are 0 until loaded)
    if (!imageRef.complete || imageRef.naturalWidth === 0 || imageRef.naturalHeight === 0) {
      return;
    }

    // Use getBoundingClientRect to get displayed dimensions and positions (browser-scaled)
    // This accounts for CSS transforms (max-width/max-height) and translate(-50%, -50%)
    const imgRect = imageRef.getBoundingClientRect();
    const containerRect = containerRef.getBoundingClientRect();
    
    // Ensure we have valid dimensions (image must be rendered)
    if (imgRect.width === 0 || imgRect.height === 0 || 
        containerRect.width === 0 || containerRect.height === 0) {
      return;
    }
    
    const displayedWidth = imgRect.width;
    const displayedHeight = imgRect.height;
    
    // Validate that displayed dimensions are reasonable (prevent division by zero or invalid scales)
    if (!isFinite(displayedWidth) || !isFinite(displayedHeight) || displayedWidth <= 0 || displayedHeight <= 0) {
      return;
    }
    
    // Calculate scale: face coords are normalized (0-1) relative to ORIGINAL dimensions
    // Two scales apply:
    // 1. Original -> Generated size (e.g., 4000 -> 1600): This is the file size on disk
    // 2. Generated -> Browser display (e.g., 1600 -> 800): This is CSS scaling
    // Face geometry is relative to ORIGINAL, so scale directly: displayed / original
    // The intermediate generated size doesn't matter because coords are normalized to original
    // Using displayedWidth/originalWidth as uniform scale assumes aspect ratio is preserved (which it is via max-width/max-height)
    const scale = displayedWidth / originalWidth;
    
    // Calculate position of image relative to container
    // Use getBoundingClientRect() directly - it already accounts for transforms, padding, borders, etc.
    // This gives us the actual rendered position of the image's bounding box
    // The image's top-left corner relative to the container is simply:
    const offsetX = imgRect.left - containerRect.left;
    const offsetY = imgRect.top - containerRect.top;
    
    // Validate scale is finite and reasonable
    if (!isFinite(scale) || scale <= 0) {
      return;
    }
    
    // Only update state if values have changed to avoid unnecessary re-renders
    this.setState(prevState => {
      if (prevState && 
          prevState.offsetX === offsetX && 
          prevState.offsetY === offsetY && 
          prevState.scale === scale) {
        return null; // No change needed
      }
      return { offsetX, offsetY, scale };
    });
  }

  render() {
    const { faces, imageRef, containerRef, originalWidth, originalHeight, navigate, onLeaveViewer } = this.props;
    if (!imageRef || !containerRef || !faces || faces.length === 0) return null;

    // Use cached dimensions from state to avoid expensive getBoundingClientRect in render
    const { offsetX = 0, offsetY = 0, scale = 1 } = this.state || {};

    return (
      <div className="face-tag-overlay">
        {faces.map((face, idx) => {
          // XMP coordinates are normalized (0-1) relative to original image dimensions
          // IMPORTANT: x and y represent the CENTER of the face, not the top-left corner
          // Convert to pixels and adjust to get top-left corner
          const faceCenterX = face.geometry.x * originalWidth * scale;
          const faceCenterY = face.geometry.y * originalHeight * scale;
          const faceW = face.geometry.w * originalWidth * scale;
          const faceH = face.geometry.h * originalHeight * scale;
          
          // Calculate top-left corner: center - (width/2, height/2)
          const faceX = faceCenterX - (faceW / 2);
          const faceY = faceCenterY - (faceH / 2);
          
          // Add the image's position within the container to get final position
          const x = faceX + offsetX;
          const y = faceY + offsetY;

          return (
            <div
              key={idx}
              className="face-tag-rectangle"
              style={{
                left: `${x}px`,
                top: `${y}px`,
                width: `${faceW}px`,
                height: `${faceH}px`,
              }}
            >
              <a 
                className="face-tag-label" 
                href={`#/collections/people/${face.slug}`}
                onClick={(e) => {
                  e.stopPropagation();
                  e.preventDefault();
                  // Close the viewer and go to the person's gallery
                  if (onLeaveViewer) {
                    onLeaveViewer(`/collections/people/${face.slug}`);
                  } else if (navigate) {
                    navigate(`/collections/people/${face.slug}`);
                  }
                }}
              >
                {face.name}
              </a>
            </div>
          );
        })}
      </div>
    );
  }
}

class Collection extends Component {

  constructor(props) {
    super(props);
    // Load toggle states from localStorage
    const savedShowFaceTags = readSetting('fussel_showFaceTags') === 'true';
    const savedShowPhotoInfo = readSetting('fussel_showPhotoInfo') === 'true';
    this.state = {
      viewerIsOpen: true ? this.props.params.image != undefined : false,
      currentPhotoIndex: 0,
      showPhotoInfo: savedShowPhotoInfo,
      showFaceTags: savedShowFaceTags,
      zoomLevel: 1.0,
      panX: 0,
      panY: 0,
      isDragging: false,
      // Photos-specific state
      sortOrder: readSetting('fussel_photos_sortOrder') || 'desc',
      selectedPeople: [],
      peopleFilterOpen: false,
      peopleFilterSearch: '',
      headerHeight: 0
    };
    this.swiperRef = null;
    this.dragStartX = 0;
    this.dragStartY = 0;
    this.dragStartPanX = 0;
    this.dragStartPanY = 0;
    this.currentImageRef = null;
    this._isDragging = false; // Synchronous flag for dragging state
    this.galleryContainerRef = React.createRef();
    this.headerRef = React.createRef();
    this.scheduler = new Scheduler();
  }

  modalStateTracker = (event) => {
    var newPath = event.newURL.split("#", 2)
    if (newPath.length < 2) {
      return
    }
    var oldPath = event.oldURL.split("#", 2)
    if (oldPath.length < 2) {
      return
    }

    const collectionType = this.props.params.collectionType || 'photos';
    const collection = this.props.params.collection;
    
    // For photos view, there's no collection name - URL is /collections/photos
    // For albums/people, URL is /collections/{type}/{collection}
    var closedModalUrl;
    if (collectionType === 'photos') {
      closedModalUrl = "/collections/photos";
    } else {
      closedModalUrl = `/collections/${collectionType}/${collection}`;
    }

    if (this.state.viewerIsOpen) {
      if (
        oldPath[1] != closedModalUrl &&
        newPath[1] == closedModalUrl
      ) {
        this.setState({
          viewerIsOpen: false
        })
      }
    }

    // Reopen only for a photo of this collection (e.g. the forward button), not
    // for a move to another collection that reuses this component
    if (!this.state.viewerIsOpen) {
      if (
        oldPath[1] == closedModalUrl &&
        newPath[1].startsWith(closedModalUrl + "/")
      ) {
        this.setState({
          viewerIsOpen: true
        })
      }
    }
  }

  openModal = (event, index) => {

    const collectionType = this.props.params.collectionType || 'photos';
    const collection = this.props.params.collection;
    const photoSlug = event.target.attributes.slug.value;
    const albumSlug = event.target.attributes['data-album-slug']?.value;
    
    // For photos view, include albumSlug to avoid name collisions
    // URL format: /collections/photos/{albumSlug}/{slug}
    // For albums/people, URL is /collections/{type}/{collection}/{slug}
    let url;
    if (collectionType === 'photos') {
      if (albumSlug) {
        url = `/collections/photos/${albumSlug}/${photoSlug}`;
      } else {
        // Fallback for backward compatibility
        url = `/collections/photos/${photoSlug}`;
      }
    } else {
      url = `/collections/${collectionType}/${collection}/${photoSlug}`;
    }
    
    this.props.navigate(url);
    // The clicked index is exact; the URL alone can match several photos
    this.setState(index === undefined ? { viewerIsOpen: true } : { viewerIsOpen: true, currentPhotoIndex: index })
  };

  closeModal = () => {

    const collectionType = this.props.params.collectionType || 'photos';
    const collection = this.props.params.collection;
    
    // For photos view, there's no collection name - URL is /collections/photos
    // For albums/people, URL is /collections/{type}/{collection}
    let url;
    if (collectionType === 'photos') {
      url = '/collections/photos';
    } else {
      url = `/collections/${collectionType}/${collection}`;
    }
    
    this.leaveViewer(url);
  };

  // Close the viewer and go to url
  leaveViewer = (...to) => {
    this.props.navigate(...to);
    this.setState({
      viewerIsOpen: false
    })
  };

  // Follow a link out of the viewer. It replaces the photo's history entry, so
  // Back returns to the grid and not to a photo URL with no viewer.
  followViewerLink = (url) => {
    this.leaveViewer(url, { replace: true });
  };

  title = (collectionType) => {
    var titleStr = "Unknown"
    if (collectionType == "albums") {
      titleStr = "Albums"
    }
    else if (collectionType == "people") {
      titleStr = "People"
    }
    else if (collectionType == "photos") {
      titleStr = "Photos"
    }
    return titleStr
  }

  collection = (collectionType, collection) => {
    // Handle photos specially - it doesn't have a collection name
    if (collectionType == "photos") {
      return {
        name: "Photos",
        slug: "photos",
        photos: photos_data || []
      }
    }
    
    let data = {}
    if (collectionType == "albums") {
      data = albums_data
    }
    else if (collectionType == "people") {
      data = people_data
    }
    if (collection in data) {
      return data[collection]
    }
    return {}
  }

  // Helper function to find photo by slug, optionally using albumSlug for disambiguation.
  // A slug alone can match photos from several albums, so keep currentIndex when that
  // photo already matches.
  findPhotoIndex = (photos, slug, albumSlug, currentIndex) => {
    const current = photos[currentIndex];
    if (current && current.slug === slug && (!albumSlug || current.albumSlug === albumSlug)) {
      return currentIndex;
    }
    if (!albumSlug) {
      // No albumSlug provided - find first match (backward compatibility)
      return photos.findIndex(p => p.slug === slug);
    }
    
    // Try to find exact match with albumSlug first
    const exactMatch = photos.findIndex(p => p.slug === slug && p.albumSlug === albumSlug);
    if (exactMatch !== -1) {
      return exactMatch;
    }
    
    // Fallback: if no exact match, find first with matching slug
    return photos.findIndex(p => p.slug === slug);
  }

  // Swiper's own lookup takes the first slide with the URL's hash. People views
  // can hold several photos with that URL, so stay on the current one if it matches.
  getSlideIndexForHash = (swiper, hash) => {
    const matches = (slide) => slide?.getAttribute('data-hash') === hash;
    const current = this.state.currentPhotoIndex;
    if (matches(swiper.slides[current])) {
      return current;
    }
    return Math.max(0, Array.from(swiper.slides).findIndex(matches));
  }

  handleSlideChange = (swiper) => {
    const newIndex = swiper.activeIndex;
    // Reset zoom when slide changes
    this._isDragging = false;
    this.setState({
      currentPhotoIndex: newIndex,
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
  }

  togglePhotoInfo = () => {
    this.setState(prevState => {
      const newState = { showPhotoInfo: !prevState.showPhotoInfo };
      // Persist photo info toggle state to localStorage
      saveSetting('fussel_showPhotoInfo', newState.showPhotoInfo.toString());
      return newState;
    });
  }

  handleDownload = (photo) => {
    if (!photo || !photo.originalSrc) return;
    
    // Create a temporary anchor element to trigger download
    const link = document.createElement('a');
    link.href = photo.originalSrc;
    link.download = photo.name;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  }

  toggleFaceTags = () => {
    this.setState(prevState => {
      const newState = { showFaceTags: !prevState.showFaceTags };
      // Persist face tag toggle state to localStorage
      saveSetting('fussel_showFaceTags', newState.showFaceTags.toString());
      return newState;
    });
  }

  getPhotoPeople = (photo) => {
    if (!photo || !Array.isArray(photo.faces)) return [];
    const people = [];
    for (const face of photo.faces) {
      if (face && face.slug && !people.some(p => p.slug === face.slug)) {
        people.push({ name: face.name, slug: face.slug });
      }
    }
    return people;
  }

  // Photos filtering and sorting
  getFilteredPhotos = (photos) => {
    if (!photos) return [];
    if (this.state.selectedPeople.length === 0) {
      return photos;
    }
    return photos.filter(photo => {
      // Check if photo has ALL selected people (AND logic, not OR)
      if (!photo || !Array.isArray(photo.faces) || photo.faces.length === 0) {
        return false;
      }
      
      // Get all face slugs in this photo (filter out any undefined/null/invalid slugs)
      const photoFaceSlugs = photo.faces
        .map(face => (face && typeof face === 'object' ? face.slug : null))
        .filter(slug => slug !== null && slug !== undefined && slug !== '');
      
      // Check that every selected person is present in the photo
      return this.state.selectedPeople.every(slug => photoFaceSlugs.includes(slug));
    });
  }

  getSortedAndFilteredPhotos = (photos) => {
    const filtered = this.getFilteredPhotos(photos);
    
    // Sort a copy by date only: photos_data is shared module state. Parse each
    // date once instead of in every comparison.
    const direction = this.state.sortOrder === 'asc' ? 1 : -1;
    return filtered
      .map(photo => ({ photo, time: photo.date ? new Date(photo.date).getTime() : 0 }))
      .sort((a, b) => (a.time > b.time ? direction : (a.time < b.time ? -direction : 0)))
      .map(entry => entry.photo);
  }

  // The derived photo lists depend only on the collection, the people filter and
  // the sort order, so rebuild them only when one of those changes, not on every
  // pan or toggle re-render.
  getDisplayPhotos = () => {
    const collectionType = this.props.params.collectionType || 'photos';
    const source = this.collection(collectionType, this.props.params.collection)["photos"] || [];
    const { selectedPeople, sortOrder } = this.state;
    const memo = this._displayPhotos;
    if (memo && memo.source === source && memo.collectionType === collectionType &&
        memo.selectedPeople === selectedPeople && memo.sortOrder === sortOrder) {
      return memo;
    }
    const photos = collectionType === 'photos' ? this.getSortedAndFilteredPhotos(source) : source;
    const albumPhotos = photos.map((image, i) => ({
      src: image.thumb || image.src,
      width: image.width,
      height: image.height,
      alt: image.name,
      key: photoKey(image),
      // Store original image data for onClick handler
      originalImage: image
    }));
    this._displayPhotos = { source, collectionType, selectedPeople, sortOrder, photos, albumPhotos };
    return this._displayPhotos;
  }

  handleSortOrderChange = (e) => {
    const newSortOrder = e.target.value;
    this.setState({ sortOrder: newSortOrder });
    saveSetting('fussel_photos_sortOrder', newSortOrder);
  }

  handlePeopleFilterChange = (e) => {
    const selectedOptions = Array.from(e.target.selectedOptions, option => option.value);
    this.setState({ selectedPeople: selectedOptions });
  }

  togglePeopleFilter = () => {
    this.setState(prevState => ({ 
      peopleFilterOpen: !prevState.peopleFilterOpen,
      peopleFilterSearch: '' // Clear search when closing
    }));
  }

  handlePeopleFilterKeyDown = (e) => {
    if (e.key === 'Escape' && this.state.peopleFilterOpen) {
      e.stopPropagation();
      this.setState({ peopleFilterOpen: false, peopleFilterSearch: '' });
      this.peopleFilterRef?.querySelector('.people-filter-trigger')?.focus();
    }
  }

  handlePeopleFilterSearch = (e) => {
    this.setState({ peopleFilterSearch: e.target.value });
  }

  togglePersonSelection = (personSlug) => {
    this.setState(prevState => {
      const isSelected = prevState.selectedPeople.includes(personSlug);
      const newSelected = isSelected
        ? prevState.selectedPeople.filter(slug => slug !== personSlug)
        : [...prevState.selectedPeople, personSlug];
      return { selectedPeople: newSelected };
    });
  }

  handleClickOutside = (e) => {
    if (this.peopleFilterRef && !this.peopleFilterRef.contains(e.target)) {
      this.setState({ peopleFilterOpen: false, peopleFilterSearch: '' });
    }
  }

  // Keep the pan offset within the zoomed image's overflow at the given zoom
  // level; at 1x there is nothing to pan, so it resets to the centre.
  clampPan = (zoomLevel, panX, panY) => {
    const img = this.currentImageRef;
    const container = img && img.parentElement;
    if (zoomLevel <= 1.0 || !container) {
      return { panX: 0, panY: 0 };
    }
    const containerRect = container.getBoundingClientRect();
    // offsetWidth/Height are the unscaled layout size; the CSS scale() multiplies them
    const maxPanX = Math.max(0, (img.offsetWidth * zoomLevel - containerRect.width) / 2);
    const maxPanY = Math.max(0, (img.offsetHeight * zoomLevel - containerRect.height) / 2);
    return {
      panX: Math.max(-maxPanX, Math.min(maxPanX, panX)),
      panY: Math.max(-maxPanY, Math.min(maxPanY, panY))
    };
  }

  // Zoom handlers
  handleZoomIn = () => {
    this.setState(prevState => {
      const zoomLevel = Math.min(4.0, prevState.zoomLevel + 0.25);
      return { zoomLevel, ...this.clampPan(zoomLevel, prevState.panX, prevState.panY) };
    });
  }

  handleZoomOut = () => {
    this.setState(prevState => {
      const zoomLevel = Math.max(1.0, prevState.zoomLevel - 0.25);
      return { zoomLevel, ...this.clampPan(zoomLevel, prevState.panX, prevState.panY) };
    });
  }

  handleResetZoom = () => {
    this._isDragging = false;
    this.setState({
      zoomLevel: 1.0,
      panX: 0,
      panY: 0,
      isDragging: false
    });
  }

  // Keyboard handlers
  handleKeyDown = (e) => {
    if (!this.state.viewerIsOpen) return;

    // Escape key behavior:
    // - If zoomed in: reset zoom
    // - If not zoomed: close modal
    if (e.key === 'Escape') {
      e.preventDefault();
      e.stopPropagation();
      if (this.state.zoomLevel > 1.0) {
        this.handleResetZoom();
      } else {
        this.closeModal();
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
      const container = this.currentImageRef.parentElement;
      if (container) {
        const [stepX, stepY] = panSteps[e.key];
        const containerRect = container.getBoundingClientRect();
        const imgRect = this.currentImageRef.getBoundingClientRect();
        const maxPanX = Math.max(0, (imgRect.width - containerRect.width) / 2);
        const maxPanY = Math.max(0, (imgRect.height - containerRect.height) / 2);
        this.setState({
          panX: Math.max(-maxPanX, Math.min(maxPanX, this.state.panX + stepX)),
          panY: Math.max(-maxPanY, Math.min(maxPanY, this.state.panY + stepY))
        });
      }
    }
  }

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
  }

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
  }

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
    
    const container = this.currentImageRef.parentElement;
    if (!container) return;

    const deltaX = e.clientX - this.dragStartX;
    const deltaY = e.clientY - this.dragStartY;
    
    const containerRect = container.getBoundingClientRect();
    const imgRect = this.currentImageRef.getBoundingClientRect();
    
    const zoomedWidth = imgRect.width;
    const zoomedHeight = imgRect.height;
    const maxPanX = Math.max(0, (zoomedWidth - containerRect.width) / 2);
    const maxPanY = Math.max(0, (zoomedHeight - containerRect.height) / 2);

    const newPanX = Math.max(-maxPanX, Math.min(maxPanX, this.dragStartPanX + deltaX));
    const newPanY = Math.max(-maxPanY, Math.min(maxPanY, this.dragStartPanY + deltaY));

    this.setState({ panX: newPanX, panY: newPanY });
  }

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
  }

  componentDidMount() {
    window.addEventListener('keydown', this.handleKeyDown, true);
    // Close people filter dropdown when clicking outside
    document.addEventListener('click', this.handleClickOutside);
    // Detect the back button closing the viewer, whether it was opened by a click or a deep link
    window.addEventListener('hashchange', this.modalStateTracker, false);
    window.addEventListener('resize', this.updateHeaderHeight);
    this.updateHeaderHeight();
  }
  
  componentDidUpdate(prevProps, prevState) {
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
    
    // Update photo index if URL changed (e.g., clicking a photo in gallery)
    if (this.swiperRef && this.props.params.image && 
        (prevProps.params.image !== this.props.params.image || 
         prevState.selectedPeople !== this.state.selectedPeople ||
         prevState.sortOrder !== this.state.sortOrder)) {
      const displayPhotos = this.getDisplayPhotos().photos;
      
      // Use albumSlug from URL params if available for disambiguation
      const albumSlug = this.props.params.albumSlug;
      const photoIndex = this.findPhotoIndex(displayPhotos, this.props.params.image, albumSlug, this.state.currentPhotoIndex);
      if (photoIndex !== -1 && photoIndex !== this.state.currentPhotoIndex) {
        this.setState({ currentPhotoIndex: photoIndex });
        this.swiperRef.slideTo(photoIndex);
      }
    }
    
    // The photo controls can change height when the filter changes
    if (prevState.selectedPeople !== this.state.selectedPeople ||
        prevProps.params.collectionType !== this.props.params.collectionType) {
      this.updateHeaderHeight();
    }
  }

  componentWillUnmount() {
    window.removeEventListener('keydown', this.handleKeyDown, true);
    document.removeEventListener('click', this.handleClickOutside);
    window.removeEventListener('hashchange', this.modalStateTracker, false);
    window.removeEventListener('resize', this.updateHeaderHeight);
    // Clean up drag listeners and pending frames and timers
    document.removeEventListener('pointercancel', this.handlePointerUp, { capture: true });
    document.removeEventListener('pointermove', this.handlePointerMove, { capture: true });
    document.removeEventListener('pointerup', this.handlePointerUp, { capture: true });
    this.scheduler.cancelAll();
  }

  getHeaderHeight = () => {
    let height = 0;
    // Always query the DOM directly since refs might not be ready during render
    const header = document.querySelector('.hero.is-small');
    if (header) {
      const headerRect = header.getBoundingClientRect();
      height += headerRect.height;
    } else if (this.headerRef && this.headerRef.current) {
      const headerRect = this.headerRef.current.getBoundingClientRect();
      height += headerRect.height;
    }
    // Also account for photos-controls if it exists
    const photosControls = document.querySelector('.photos-controls');
    if (photosControls) {
      const controlsRect = photosControls.getBoundingClientRect();
      height += controlsRect.height + 20; // 20px is the margin-bottom
    }
    return height;
  }

  // Measure the header after commit and on resize, not during render
  updateHeaderHeight = () => {
    const headerHeight = this.getHeaderHeight();
    if (headerHeight !== this.state.headerHeight) {
      this.setState({ headerHeight });
    }
  }

  render() {
    const collectionType = this.props.params.collectionType || 'photos'; // Default to photos if not in params
    const collection = this.props.params.collection;
    let collection_data = this.collection(collectionType, collection)
    const isPhotos = collectionType === 'photos';
    
    // For photos, apply filtering and sorting
    const { photos: displayPhotos, albumPhotos } = this.getDisplayPhotos();
    
    const totalPhotos = displayPhotos.length;
    const currentPhoto = displayPhotos[this.state.currentPhotoIndex] || null;
    const photoPeople = currentPhoto ? this.getPhotoPeople(currentPhoto) : [];
    const allowDownload = site_data.allow_download;
    
    return (
      <div className="container" >
        <section className="hero is-small" ref={this.headerRef}>
          <div className="hero-body">
            <nav className="breadcrumb" aria-label="breadcrumbs">
              <ul>
                {isPhotos ? (
                  // For Photos view, just show the title without subheading
                  <li className="is-active">
                    <Icon name="images" className="fa-lg" />
                    <span className="title is-5">&nbsp;&nbsp;{this.title(collectionType)}</span>
                  </li>
                ) : (
                  // For Albums/People, show the collection type and subheading
                  <>
                    <li>
                      <Icon name="book" className="fa-lg" />
                      <Link className="title is-5" to={"/collections/" + collectionType}>&nbsp;&nbsp;{this.title(collectionType)}</Link>
                    </li>
                    <li className="is-active">
                      <Link className="title is-5" to={"/collections/" + collectionType + "/" + collection} aria-current="page">{collection_data["name"]}</Link>
                    </li>
                  </>
                )}
              </ul>
            </nav>
          </div>
        </section>
        {isPhotos && (
          <div className="photos-controls field is-grouped is-grouped-multiline" style={{ marginBottom: '20px' }}>
            <div className="field">
              <label className="label" style={{ fontSize: '0.85rem', marginBottom: '0.25rem' }}>Date order</label>
              <div className="control">
                <div className="select is-small">
                  <select value={this.state.sortOrder} onChange={this.handleSortOrderChange}>
                    <option value="desc">Newest first</option>
                    <option value="asc">Oldest first</option>
                  </select>
                </div>
              </div>
            </div>
            {people_data && Object.keys(people_data).length > 0 && (
              <div className="field">
                <label className="label" style={{ fontSize: '0.85rem', marginBottom: '0.25rem' }}>Filter by people</label>
                <div className="control">
                  <div 
                    ref={el => this.peopleFilterRef = el}
                    className="people-filter-dropdown" 
                    onKeyDown={this.handlePeopleFilterKeyDown}
                    style={{ position: 'relative', minWidth: '200px' }}
                  >
                    <button
                      type="button"
                      className="people-filter-trigger"
                      aria-expanded={this.state.peopleFilterOpen}
                      onClick={(e) => {
                        e.stopPropagation();
                        this.togglePeopleFilter();
                      }}
                    >
                      {this.state.selectedPeople.length === 0 
                        ? 'Select people...'
                        : `${this.state.selectedPeople.length} ${this.state.selectedPeople.length === 1 ? 'person' : 'people'} selected`
                      }
                      <span style={{ position: 'absolute', right: '0.625em', top: '50%', transform: 'translateY(-50%)' }}>
                        <Icon name={`chevron-${this.state.peopleFilterOpen ? 'up' : 'down'}`} style={{ fontSize: '0.75rem' }} />
                      </span>
                    </button>
                    {this.state.peopleFilterOpen && (
                      <div 
                        className="people-filter-dropdown-menu" 
                        tabIndex={-1}
                        onClick={(e) => e.stopPropagation()}
                      >
                        <div className="people-filter-search">
                          <input
                            type="text"
                            className="input is-small"
                            placeholder="Search people..."
                            value={this.state.peopleFilterSearch}
                            onChange={this.handlePeopleFilterSearch}
                            style={{
                              width: '100%',
                              fontSize: '0.875rem',
                              padding: '0.375em 0.625em'
                            }}
                            autoFocus
                          />
                        </div>
                        <div style={{ overflowY: 'auto', maxHeight: '250px' }}>
                          {(() => {
                            // Get all people, sorted alphabetically
                            const allPeople = Object.keys(people_data)
                              .map(slug => ({ slug, name: people_data[slug].name }))
                              .sort((a, b) => a.name.localeCompare(b.name));
                            
                            // Filter by search query
                            const filtered = this.state.peopleFilterSearch
                              ? allPeople.filter(p => 
                                  p.name.toLowerCase().includes(this.state.peopleFilterSearch.toLowerCase())
                                )
                              : allPeople;
                            
                            // Show selected first, then others
                            const selected = filtered.filter(p => this.state.selectedPeople.includes(p.slug));
                            const unselected = filtered.filter(p => !this.state.selectedPeople.includes(p.slug));
                            const sorted = [...selected, ...unselected];
                            
                            return sorted.map(({ slug, name }) => (
                              <div
                                key={slug}
                                className={`people-filter-option${this.state.selectedPeople.includes(slug) ? ' is-selected' : ''}`}
                                onClick={() => this.togglePersonSelection(slug)}
                              >
                                <input
                                  type="checkbox"
                                  checked={this.state.selectedPeople.includes(slug)}
                                  onChange={() => {}} // Handled by parent onClick
                                  style={{ cursor: 'pointer' }}
                                />
                                <span>{name}</span>
                              </div>
                            ));
                          })()}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}
            {this.state.selectedPeople.length > 0 && (
              <div className="field is-align-self-flex-end">
                <div className="control">
                  <button 
                    className="button is-small is-light"
                    onClick={() => this.setState({ selectedPeople: [] })}
                  >
                    Clear filter
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
        <div 
          ref={this.galleryContainerRef}
          style={{ position: 'relative' }}
        >
          <MasonryPhotoAlbum
            key={`gallery-${this.state.selectedPeople.join(',')}-${this.state.sortOrder}-${displayPhotos.length}`}
            photos={albumPhotos}
            columns={(containerWidth) => {
              if (containerWidth < 600) return 1;
              if (containerWidth < 900) return 2;
              if (containerWidth < 1200) return 3;
              if (containerWidth < 1500) return 4;
              return 5;
            }}
            spacing={10}
            padding={0}
            onClick={({ index, photo }) => {
              const clickedPhoto = photo.originalImage;
              if (!clickedPhoto) {
                return;
              }
              
              // Create a synthetic event for openModal using the clicked photo's slug and albumSlug
              const syntheticEvent = {
                target: {
                  attributes: {
                    slug: { value: clickedPhoto.slug },
                    'data-album-slug': clickedPhoto.albumSlug ? { value: clickedPhoto.albumSlug } : undefined
                  }
                }
              };
              
              this.openModal(syntheticEvent, index);
            }}
            render={{ image: (imageProps, { photo, index }) => {
              // Use the index from react-photo-album, which matches displayPhotos array order
              // react-photo-album calculates width/height for masonry - don't override
              // Merge className to ensure both react-photo-album's class and ours are applied
              const className = imageProps.className 
                ? `${imageProps.className} gallery-image`
                : 'gallery-image';
              
              const originalImage = photo.originalImage;
              
              // Create a new props object to ensure data-photo-index is set
              const finalProps = {
                ...imageProps,
                className: className,
                'data-photo-index': String(index),
                'data-photo-slug': originalImage?.slug || '',
                'data-album-slug': originalImage?.albumSlug || '',
                draggable: allowDownload,
                onContextMenu: allowDownload ? undefined : (e) => e.preventDefault()
              };
              
              return (
                <img {...finalProps} />
              );
            } }}
          />
        </div>
        {isPhotos && (
          <TimelineScrollbar
            photos={displayPhotos}
            sortOrder={this.state.sortOrder}
            scrollContainerRef={this.galleryContainerRef}
            headerHeight={this.state.headerHeight}
          />
        )}
        <Modal
          isOpen={this.state.viewerIsOpen}
          onRequestClose={this.closeModal}
          contentLabel="Photo viewer"
          preventScroll={true}
          // react-modal adds these classes while open; index.css locks scrolling with them
          htmlOpenClassName="ReactModal__Html--open"
          
          style={{
            overlay: {
              backgroundColor: 'rgba(0, 0, 0, 0.85)',
              zIndex: 9999
            },
            content: {
              inset: '10px',
              padding: '10px',
              backgroundColor: 'rgba(0, 0, 0, 1)',
              border: 'none',
              outline: 'none',
              zIndex: 10000
            }
          }}
        >
          <button className="button is-text modal-close-button" onClick={this.closeModal} aria-label="Close viewer" title="Close viewer">
            <span className="icon is-small">
              <Icon name="times" />
            </span>
          </button>
          <div className="modal-info-bar">
            <span className="photo-counter">{this.state.currentPhotoIndex + 1} / {totalPhotos}</span>
            <button className="button is-text modal-info-button" onClick={this.handleZoomIn} title="Zoom in (+)">
              <span className="icon is-small">
                <Icon name="search-plus" />
              </span>
            </button>
            <button className="button is-text modal-info-button" onClick={this.handleZoomOut} title="Zoom out (-)">
              <span className="icon is-small">
                <Icon name="search-minus" />
              </span>
            </button>
            {this.state.zoomLevel > 1.0 && (
              <button className="button is-text modal-info-button" onClick={this.handleResetZoom} title="Reset zoom (Escape)">
                <span className="icon is-small">
                  <Icon name="compress" />
                </span>
              </button>
            )}
            {currentPhoto && currentPhoto.faces && currentPhoto.faces.length > 0 && (
              <button className={`button is-text modal-info-button ${this.state.showFaceTags ? 'is-active' : ''}`} onClick={this.toggleFaceTags} title="Toggle face tags">
                <span className="icon is-small">
                  <Icon name="user-friends" />
                </span>
              </button>
            )}
            {site_data.allow_download && currentPhoto && currentPhoto.originalSrc && (
              <button className="button is-text modal-info-button" onClick={() => this.handleDownload(currentPhoto)} title="Download original photo">
                <span className="icon is-small">
                  <Icon name="download" />
                </span>
              </button>
            )}
            <button className={`button is-text modal-info-button ${this.state.showPhotoInfo ? 'is-active' : ''}`} onClick={this.togglePhotoInfo} title="Toggle photo info">
              <span className="icon is-small">
                <Icon name="info-circle" />
              </span>
            </button>
          </div>
          <div className="modal-body">
          <div className="modal-photo-area">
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
                const photoIndex = this.findPhotoIndex(displayPhotos, this.props.params.image, albumSlug, this.state.currentPhotoIndex);
                if (photoIndex !== -1) {
                  this.setState({ currentPhotoIndex: photoIndex });
                  // Use requestAnimationFrame to ensure DOM is ready
                  this.scheduler.frame(() => {
                    swiper.slideTo(photoIndex);
                  });
                } else {
                  // The URL's photo is not in this list (a filter removed it): the viewer shows
                  // the slide Swiper picked, and only that slide and its neighbours have an image
                  this.setState({ currentPhotoIndex: swiper.activeIndex });
                }
              }
            }}
            navigation={{
              enabled: this.state.zoomLevel === 1.0,
            }}
            keyboard={{ 
              enabled: this.state.zoomLevel === 1.0,
            }}
            allowTouchMove={this.state.zoomLevel === 1.0}
            simulateTouch={this.state.zoomLevel === 1.0}
            pagination={{ type: 'fraction' }}
            hashNavigation={{
              watchState: true,
              getSlideIndex: this.getSlideIndexForHash,
              // One history entry for the viewer, not one per slide
              replaceState: true,
            }}
            modules={[Keyboard, HashNavigation, Pagination, Navigation]}
            className={`swiper ${this.state.zoomLevel > 1.0 ? 'swiper-zoomed' : ''}`}
          >
            {
              displayPhotos.map((x, i) => {
                const isCurrent = i === this.state.currentPhotoIndex;
                // Only the current photo and its neighbours get an <img>, so opening
                // one photo does not download the whole collection at full size.
                const nearCurrent = Math.abs(i - this.state.currentPhotoIndex) <= 1;
                const collectionType = this.props.params.collectionType || 'photos';
                const collection = this.props.params.collection;
                
                // For photos view, include albumSlug to avoid name collisions
                // URL format: /collections/photos/{albumSlug}/{slug}
                // For albums/people, URL is /collections/{type}/{collection}/{slug}
                let hashUrl;
                if (collectionType === 'photos') {
                  if (x.albumSlug) {
                    hashUrl = `/collections/photos/${x.albumSlug}/${x.slug}`;
                  } else {
                    // Fallback for backward compatibility
                    hashUrl = `/collections/photos/${x.slug}`;
                  }
                } else {
                  hashUrl = `/collections/${collectionType}/${collection}/${x.slug}`;
                }
                
                return (
                  <SwiperSlide key={photoKey(x)} slug={x.slug} data-hash={hashUrl}>
                  <div 
                    className="swiper-slide-content"
                    onPointerDown={this.state.zoomLevel > 1.0 && isCurrent ? this.handlePointerDown : undefined}
                    style={this.state.zoomLevel > 1.0 && isCurrent ? { cursor: 'grab', touchAction: 'none' } : undefined}
                  >
                    {nearCurrent && <img 
                      title={x.name} 
                      alt={x.name}
                      src={x.src}
                      loading="lazy"
                      className={`swiper-image ${this.state.zoomLevel > 1.0 && isCurrent ? 'zoomed' : ''}`}
                      data-slug={x.slug}
                      draggable={allowDownload && this.state.zoomLevel === 1.0}
                      onContextMenu={allowDownload ? undefined : (e) => e.preventDefault()}
                      onDoubleClick={this.handleDoubleClick}
                      style={this.state.zoomLevel > 1.0 && isCurrent ? {
                        transform: `translate(calc(-50% + ${this.state.panX}px), calc(-50% + ${this.state.panY}px)) scale(${this.state.zoomLevel})`,
                        transition: this._isDragging ? 'none' : 'transform 0.2s ease',
                        // Panning is handled by the pointer handlers, so the browser must not scroll or zoom
                        touchAction: 'none'
                      } : undefined}
                      ref={(imgEl) => {
                        // Attach native event listeners directly to bypass React/Swiper
                        if (imgEl && this.state.zoomLevel > 1.0 && isCurrent) {
                          // Remove the old listener if there is one (options must match the add)
                          if (imgEl._panHandler) {
                            imgEl.removeEventListener('pointerdown', imgEl._panHandler, { capture: true });
                          }
                          // Create new handler
                          imgEl._panHandler = (e) => {
                            this.handlePointerDown(e);
                          };
                          imgEl.addEventListener('pointerdown', imgEl._panHandler, { capture: true });
                          this.currentImageRef = imgEl;
                        }
                      }}
                      onLoad={(e) => {
                        // Update refs for the currently active photo when its image loads
                        // Check both slug and index to ensure we're updating the right image
                        const currentPhoto = displayPhotos[this.state.currentPhotoIndex];
                        if (currentPhoto === x) {
                          this.imageRef = e.target;
                          this.currentImageRef = e.target;
                          this.slideContentRef = e.target.parentElement;
                          // Force update when image loads so FaceTagOverlay can recalculate
                          // Use multiple requestAnimationFrame calls and a small delay to ensure image is fully rendered and dimensions are stable
                          if (this.state.showFaceTags) {
                            this.scheduler.frame(() => {
                              this.scheduler.frame(() => {
                                // Additional delay to ensure browser has finished layout calculations
                                this.scheduler.timeout(() => {
                                  this.forceUpdate();
                                }, 50);
                              });
                            });
                          }
                        }
                      }}
                    />}
                    {this.state.showFaceTags && this.state.zoomLevel === 1.0 && x.faces && x.faces.length > 0 && isCurrent && this.imageRef && this.slideContentRef && 
                     this.imageRef.complete && this.imageRef.naturalWidth > 0 && this.imageRef.naturalHeight > 0 && (
                      <FaceTagOverlay 
                        key={photoKey(x)}
                        faces={x.faces} 
                        imageRef={this.imageRef}
                        containerRef={this.slideContentRef}
                        originalWidth={x.width} 
                        originalHeight={x.height}
                        navigate={this.props.navigate}
                        onLeaveViewer={this.followViewerLink}
                      />
                    )}
                  </div>
                  </SwiperSlide>
                );
              })
            }
          </Swiper>
          </div>
          {this.state.showPhotoInfo && currentPhoto && (
            <div className="photo-info-panel">
              <div className="photo-info-panel-header">
                <button className="photo-info-panel-close" onClick={this.togglePhotoInfo} title="Close info panel">
                  <Icon name="times" />
                </button>
                <span className="photo-info-panel-title">Info</span>
              </div>
              <div className="photo-info-content">
                <div className="photo-info-section">
                  <h4 className="photo-info-section-heading">General</h4>
                  <p className="photo-info-item">
                    <span className="photo-info-label">File:</span>
                    <span className="photo-info-value">{currentPhoto.name}</span>
                  </p>
                  {currentPhoto.width && currentPhoto.height && (
                    <p className="photo-info-item">
                      <span className="photo-info-label">Dimensions:</span>
                      <span className="photo-info-value">{currentPhoto.width} × {currentPhoto.height}</span>
                    </p>
                  )}
                  {currentPhoto.date && (
                    <p className="photo-info-item">
                      <span className="photo-info-label">Date:</span>
                      <span className="photo-info-value">{(() => { try { return new Date(currentPhoto.date).toLocaleString(); } catch(e) { return currentPhoto.date; } })()}</span>
                    </p>
                  )}
                  {site_data.albums_enabled && currentPhoto.albumSlug && albums_data && albums_data[currentPhoto.albumSlug] && (
                    <div className="photo-info-item">
                      <span className="photo-info-label">Album:</span>
                      <span className="photo-info-value">
                        <a
                          className="photo-info-person-link"
                          href={`#/collections/albums/${currentPhoto.albumSlug}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            e.preventDefault();
                            this.followViewerLink(`/collections/albums/${currentPhoto.albumSlug}`);
                          }}
                        >
                          {albums_data[currentPhoto.albumSlug].name}
                        </a>
                      </span>
                    </div>
                  )}
                  {photoPeople.length > 0 && (
                    <div className="photo-info-item">
                      <span className="photo-info-label">People:</span>
                      <span className="photo-info-value">
                        {photoPeople.map((person, idx) => (
                          <a
                            key={person.slug}
                            className="photo-info-person-link"
                            href={`#/collections/people/${person.slug}`}
                            onClick={(e) => {
                              e.stopPropagation();
                              e.preventDefault();
                              this.followViewerLink(`/collections/people/${person.slug}`);
                            }}
                          >
                            {person.name}
                            {idx < photoPeople.length - 1 ? ', ' : ''}
                          </a>
                        ))}
                      </span>
                    </div>
                  )}
                </div>
                {currentPhoto.exif && currentPhoto.exif.camera && Object.keys(currentPhoto.exif.camera).length > 0 && (
                  <div className="photo-info-section">
                    <h4 className="photo-info-section-heading">Camera</h4>
                    {(currentPhoto.exif.camera.make || currentPhoto.exif.camera.model) && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">Camera:</span>
                        <span className="photo-info-value">{[currentPhoto.exif.camera.make, currentPhoto.exif.camera.model].filter(Boolean).join(' ')}</span>
                      </p>
                    )}
                    {currentPhoto.exif.camera.lens && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">Lens:</span>
                        <span className="photo-info-value">{currentPhoto.exif.camera.lens}</span>
                      </p>
                    )}
                    {currentPhoto.exif.camera.software && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">Software:</span>
                        <span className="photo-info-value">{currentPhoto.exif.camera.software}</span>
                      </p>
                    )}
                  </div>
                )}
                {currentPhoto.exif && currentPhoto.exif.shot && Object.keys(currentPhoto.exif.shot).length > 0 && (
                  <div className="photo-info-section">
                    <h4 className="photo-info-section-heading">Shot</h4>
                    {currentPhoto.exif.shot.exposure && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">Exposure:</span>
                        <span className="photo-info-value">{currentPhoto.exif.shot.exposure}</span>
                      </p>
                    )}
                    {currentPhoto.exif.shot.aperture && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">Aperture:</span>
                        <span className="photo-info-value">{currentPhoto.exif.shot.aperture}</span>
                      </p>
                    )}
                    {currentPhoto.exif.shot.iso && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">ISO:</span>
                        <span className="photo-info-value">{currentPhoto.exif.shot.iso}</span>
                      </p>
                    )}
                    {currentPhoto.exif.shot.focal_length && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">Focal length:</span>
                        <span className="photo-info-value">{currentPhoto.exif.shot.focal_length}</span>
                      </p>
                    )}
                    {currentPhoto.exif.shot.exposure_program && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">Program:</span>
                        <span className="photo-info-value">{currentPhoto.exif.shot.exposure_program}</span>
                      </p>
                    )}
                    {currentPhoto.exif.shot.exposure_compensation && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">EV comp:</span>
                        <span className="photo-info-value">{currentPhoto.exif.shot.exposure_compensation}</span>
                      </p>
                    )}
                    {currentPhoto.exif.shot.metering_mode && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">Metering:</span>
                        <span className="photo-info-value">{currentPhoto.exif.shot.metering_mode}</span>
                      </p>
                    )}
                    {currentPhoto.exif.shot.white_balance && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">White bal:</span>
                        <span className="photo-info-value">{currentPhoto.exif.shot.white_balance}</span>
                      </p>
                    )}
                    {currentPhoto.exif.shot.flash && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">Flash:</span>
                        <span className="photo-info-value">{currentPhoto.exif.shot.flash}</span>
                      </p>
                    )}
                  </div>
                )}
                {currentPhoto.exif && currentPhoto.exif.image && currentPhoto.exif.image.color_space && (
                  <div className="photo-info-section">
                    <h4 className="photo-info-section-heading">Image</h4>
                    <p className="photo-info-item">
                      <span className="photo-info-label">Color space:</span>
                      <span className="photo-info-value">{currentPhoto.exif.image.color_space}</span>
                    </p>
                  </div>
                )}
                {currentPhoto.exif && currentPhoto.exif.rights && Object.keys(currentPhoto.exif.rights).length > 0 && (
                  <div className="photo-info-section">
                    <h4 className="photo-info-section-heading">Rights</h4>
                    {currentPhoto.exif.rights.artist && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">Artist:</span>
                        <span className="photo-info-value">{currentPhoto.exif.rights.artist}</span>
                      </p>
                    )}
                    {currentPhoto.exif.rights.copyright && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">Copyright:</span>
                        <span className="photo-info-value">{currentPhoto.exif.rights.copyright}</span>
                      </p>
                    )}
                  </div>
                )}
                {currentPhoto.exif && currentPhoto.exif.gps && Object.keys(currentPhoto.exif.gps).length > 0 && (
                  <div className="photo-info-section">
                    <h4 className="photo-info-section-heading">Location</h4>
                    {currentPhoto.exif.gps.latitude && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">Latitude:</span>
                        <span className="photo-info-value">{currentPhoto.exif.gps.latitude}</span>
                      </p>
                    )}
                    {currentPhoto.exif.gps.longitude && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">Longitude:</span>
                        <span className="photo-info-value">{currentPhoto.exif.gps.longitude}</span>
                      </p>
                    )}
                    {currentPhoto.exif.gps.altitude && (
                      <p className="photo-info-item">
                        <span className="photo-info-label">Altitude:</span>
                        <span className="photo-info-value">{currentPhoto.exif.gps.altitude}</span>
                      </p>
                    )}
                  </div>
                )}
              </div>
            </div>
          )}
          </div>
        </Modal>
      </div>
    );
  }
}

export default withRouter(Collection)