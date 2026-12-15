import React, { Component } from 'react';
import { MasonryPhotoAlbum } from 'react-photo-album';
import 'react-photo-album/masonry.css';
import withRouter from './withRouter';
import { albums_data } from '../gallery.js';
import { people_data } from '../gallery.js';
import { photos_data } from '../gallery.js';
import { site_data } from '../gallery.js';
import { readSetting, saveSetting } from './browser';

import { Link } from 'react-router';
import './Collection.css';
import TimelineScrollbar from './TimelineScrollbar';
import PhotoViewer from './PhotoViewer';
import PhotosControls from './PhotosControls';
import { collectionPath, photoKey, photoPath } from './photoPaths';
import { filterByPeople, sortByDate } from './photoList';
import Icon from './Icon';

class Collection extends Component {
  constructor(props) {
    super(props);
    this.state = {
      viewerIsOpen: this.props.params.image !== undefined,
      currentPhotoIndex: 0,
      // Photos-specific state
      sortOrder: readSetting('fussel_photos_sortOrder') || 'desc',
      selectedPeople: [],
      headerHeight: 0
    };
    this.galleryContainerRef = React.createRef();
    this.headerRef = React.createRef();
  }

  modalStateTracker = (event) => {
    const newPath = event.newURL.split('#', 2);
    if (newPath.length < 2) {
      return;
    }
    const oldPath = event.oldURL.split('#', 2);
    if (oldPath.length < 2) {
      return;
    }

    const collectionType = this.props.params.collectionType || 'photos';
    const collection = this.props.params.collection;

    const closedModalUrl = collectionPath(collectionType, collection);

    if (this.state.viewerIsOpen) {
      if (oldPath[1] !== closedModalUrl && newPath[1] === closedModalUrl) {
        this.setState({
          viewerIsOpen: false
        });
      }
    }

    // Reopen only for a photo of this collection (e.g. the forward button), not
    // for a move to another collection that reuses this component
    if (!this.state.viewerIsOpen) {
      if (oldPath[1] === closedModalUrl && newPath[1].startsWith(`${closedModalUrl}/`)) {
        this.setState({
          viewerIsOpen: true
        });
      }
    }
  };

  openModal = (event, index) => {
    const collectionType = this.props.params.collectionType || 'photos';
    const collection = this.props.params.collection;
    const photoSlug = event.target.attributes.slug.value;
    const albumSlug = event.target.attributes['data-album-slug']?.value;

    const url = photoPath(collectionType, collection, { slug: photoSlug, albumSlug });
    this.props.navigate(url);
    // The clicked index is exact; the URL alone can match several photos
    this.setState(index === undefined ? { viewerIsOpen: true } : { viewerIsOpen: true, currentPhotoIndex: index });
  };

  closeModal = () => {
    const collectionType = this.props.params.collectionType || 'photos';
    const collection = this.props.params.collection;

    const url = collectionPath(collectionType, collection);
    this.leaveViewer(url);
  };

  // Close the viewer and go to url
  leaveViewer = (...to) => {
    this.props.navigate(...to);
    this.setState({
      viewerIsOpen: false
    });
  };

  // Follow a link out of the viewer. It replaces the photo's history entry, so
  // Back returns to the grid and not to a photo URL with no viewer.
  followViewerLink = (url) => {
    this.leaveViewer(url, { replace: true });
  };

  title = (collectionType) => {
    let titleStr = 'Unknown';
    if (collectionType === 'albums') {
      titleStr = 'Albums';
    } else if (collectionType === 'people') {
      titleStr = 'People';
    } else if (collectionType === 'photos') {
      titleStr = 'Photos';
    }
    return titleStr;
  };

  collection = (collectionType, collection) => {
    // Handle photos specially - it doesn't have a collection name
    if (collectionType === 'photos') {
      return {
        name: 'Photos',
        slug: 'photos',
        photos: photos_data || []
      };
    }

    let data = {};
    if (collectionType === 'albums') {
      data = albums_data;
    } else if (collectionType === 'people') {
      data = people_data;
    }
    if (collection in data) {
      return data[collection];
    }
    return {};
  };

  // The derived photo lists depend only on the collection, the people filter and
  // the sort order, so rebuild them only when one of those changes, not on every
  // pan or toggle re-render.
  getDisplayPhotos = () => {
    const collectionType = this.props.params.collectionType || 'photos';
    const source = this.collection(collectionType, this.props.params.collection).photos || [];
    const { selectedPeople, sortOrder } = this.state;
    const memo = this._displayPhotos;
    if (
      memo &&
      memo.source === source &&
      memo.collectionType === collectionType &&
      memo.selectedPeople === selectedPeople &&
      memo.sortOrder === sortOrder
    ) {
      return memo;
    }
    const photos = collectionType === 'photos' ? sortByDate(filterByPeople(source, selectedPeople), sortOrder) : source;
    const albumPhotos = photos.map((image) => ({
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
  };

  handleSortOrderChange = (sortOrder) => {
    this.setState({ sortOrder });
    saveSetting('fussel_photos_sortOrder', sortOrder);
  };

  togglePersonSelection = (personSlug) => {
    this.setState((prevState) => {
      const isSelected = prevState.selectedPeople.includes(personSlug);
      const newSelected = isSelected
        ? prevState.selectedPeople.filter((slug) => slug !== personSlug)
        : [...prevState.selectedPeople, personSlug];
      return { selectedPeople: newSelected };
    });
  };

  componentDidMount() {
    // Detect the back button closing the viewer, whether it was opened by a click or a deep link
    window.addEventListener('hashchange', this.modalStateTracker, false);
    window.addEventListener('resize', this.updateHeaderHeight);
    this.updateHeaderHeight();
  }

  componentDidUpdate(prevProps, prevState) {
    // The photo controls can change height when the filter changes
    if (
      prevState.selectedPeople !== this.state.selectedPeople ||
      prevProps.params.collectionType !== this.props.params.collectionType
    ) {
      this.updateHeaderHeight();
    }
  }

  componentWillUnmount() {
    window.removeEventListener('hashchange', this.modalStateTracker, false);
    window.removeEventListener('resize', this.updateHeaderHeight);
  }

  getHeaderHeight = () => {
    let height = 0;
    // Always query the DOM directly since refs might not be ready during render
    const header = document.querySelector('.hero.is-small');
    if (header) {
      const headerRect = header.getBoundingClientRect();
      height += headerRect.height;
    } else if (this.headerRef?.current) {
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
  };

  // Measure the header after commit and on resize, not during render
  updateHeaderHeight = () => {
    const headerHeight = this.getHeaderHeight();
    if (headerHeight !== this.state.headerHeight) {
      this.setState({ headerHeight });
    }
  };

  render() {
    const collectionType = this.props.params.collectionType || 'photos'; // Default to photos if not in params
    const collection = this.props.params.collection;
    const collection_data = this.collection(collectionType, collection);
    const isPhotos = collectionType === 'photos';

    // For photos, apply filtering and sorting
    const { photos: displayPhotos, albumPhotos } = this.getDisplayPhotos();

    const allowDownload = site_data.allow_download;

    return (
      <div className="container">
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
                      <Link className="title is-5" to={`/collections/${collectionType}`}>
                        &nbsp;&nbsp;{this.title(collectionType)}
                      </Link>
                    </li>
                    <li className="is-active">
                      <Link
                        className="title is-5"
                        to={`/collections/${collectionType}/${collection}`}
                        aria-current="page"
                      >
                        {collection_data.name}
                      </Link>
                    </li>
                  </>
                )}
              </ul>
            </nav>
          </div>
        </section>
        {isPhotos && (
          <PhotosControls
            sortOrder={this.state.sortOrder}
            onSortOrderChange={this.handleSortOrderChange}
            selectedPeople={this.state.selectedPeople}
            onTogglePerson={this.togglePersonSelection}
            onClearPeople={() => this.setState({ selectedPeople: [] })}
          />
        )}
        <div ref={this.galleryContainerRef} style={{ position: 'relative' }}>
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
            render={{
              image: (imageProps, { photo, index }) => {
                // Use the index from react-photo-album, which matches displayPhotos array order
                // react-photo-album calculates width/height for masonry - don't override
                // Merge className to ensure both react-photo-album's class and ours are applied
                const className = imageProps.className ? `${imageProps.className} gallery-image` : 'gallery-image';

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
                  // biome-ignore lint/a11y/useAltText: react-photo-album passes alt in imageProps
                  <img {...finalProps} />
                );
              }
            }}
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
        <PhotoViewer
          isOpen={this.state.viewerIsOpen}
          photos={displayPhotos}
          params={this.props.params}
          currentIndex={this.state.currentPhotoIndex}
          onIndexChange={(currentPhotoIndex) => this.setState({ currentPhotoIndex })}
          onClose={this.closeModal}
          onLeave={this.followViewerLink}
        />
      </div>
    );
  }
}

export default withRouter(Collection);
