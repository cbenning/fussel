import { Component } from 'react';
import { Scheduler } from './browser';

// Draws a labelled rectangle over each tagged face of the photo in the viewer
export default class FaceTagOverlay extends Component {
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
    this.observeContainer(this.props.containerRef);
  }

  observeContainer = (containerRef) => {
    if (this.resizeObserver) {
      this.resizeObserver.disconnect();
      this.resizeObserver = null;
    }
    if (typeof ResizeObserver !== 'undefined' && containerRef) {
      this.resizeObserver = new ResizeObserver(() => {
        this.calculateDimensions();
      });
      this.resizeObserver.observe(containerRef);
    }
  };

  componentDidUpdate(prevProps) {
    if (prevProps.containerRef !== this.props.containerRef) {
      this.observeContainer(this.props.containerRef);
    }
    // Recalculate when image, container refs, or original dimensions change
    if (
      prevProps.imageRef !== this.props.imageRef ||
      prevProps.containerRef !== this.props.containerRef ||
      prevProps.originalWidth !== this.props.originalWidth ||
      prevProps.originalHeight !== this.props.originalHeight
    ) {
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
    if (this.resizeObserver) {
      this.resizeObserver.disconnect();
      this.resizeObserver = null;
    }
    this.scheduler.cancelAll();
  }

  calculateDimensions = () => {
    const { imageRef, containerRef, originalWidth, originalHeight } = this.props;

    // Validate all required props and refs
    if (
      !imageRef ||
      !containerRef ||
      !originalWidth ||
      originalWidth === 0 ||
      !originalHeight ||
      originalHeight === 0
    ) {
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
    if (imgRect.width === 0 || imgRect.height === 0 || containerRect.width === 0 || containerRect.height === 0) {
      return;
    }

    const displayedWidth = imgRect.width;
    const displayedHeight = imgRect.height;

    // Validate that displayed dimensions are reasonable (prevent division by zero or invalid scales)
    if (
      !Number.isFinite(displayedWidth) ||
      !Number.isFinite(displayedHeight) ||
      displayedWidth <= 0 ||
      displayedHeight <= 0
    ) {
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
    if (!Number.isFinite(scale) || scale <= 0) {
      return;
    }

    // Only update state if values have changed to avoid unnecessary re-renders
    this.setState((prevState) => {
      if (prevState && prevState.offsetX === offsetX && prevState.offsetY === offsetY && prevState.scale === scale) {
        return null; // No change needed
      }
      return { offsetX, offsetY, scale };
    });
  };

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
          const faceX = faceCenterX - faceW / 2;
          const faceY = faceCenterY - faceH / 2;

          // Add the image's position within the container to get final position
          const x = faceX + offsetX;
          const y = faceY + offsetY;

          return (
            <div
              // biome-ignore lint/suspicious/noArrayIndexKey: the same person can be tagged twice, so the slug is not unique
              key={idx}
              className="face-tag-rectangle"
              style={{
                left: `${x}px`,
                top: `${y}px`,
                width: `${faceW}px`,
                height: `${faceH}px`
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
