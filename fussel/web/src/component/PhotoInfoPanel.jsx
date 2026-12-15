import { albums_data, site_data } from '../gallery.js';
import Icon from './Icon';
import { photoPeople } from './photoList';

// Fields of each exif group in display order: [key in the photo's exif data, label]
const SHOT_FIELDS = [
  ['exposure', 'Exposure'],
  ['aperture', 'Aperture'],
  ['iso', 'ISO'],
  ['focal_length', 'Focal length'],
  ['exposure_program', 'Program'],
  ['exposure_compensation', 'EV comp'],
  ['metering_mode', 'Metering'],
  ['white_balance', 'White bal'],
  ['flash', 'Flash']
];
const RIGHTS_FIELDS = [
  ['artist', 'Artist'],
  ['copyright', 'Copyright']
];
const GPS_FIELDS = [
  ['latitude', 'Latitude'],
  ['longitude', 'Longitude'],
  ['altitude', 'Altitude']
];

const hasEntries = (group) => Boolean(group) && Object.keys(group).length > 0;

const formatDate = (date) => {
  try {
    return new Date(date).toLocaleString();
  } catch {
    return date;
  }
};

// A labelled value. Only rows with a value are shown.
function InfoRow({ label, children, as: Tag = 'p' }) {
  if (!children) return null;
  return (
    <Tag className="photo-info-item">
      <span className="photo-info-label">{label}:</span>
      <span className="photo-info-value">{children}</span>
    </Tag>
  );
}

function Section({ title, children }) {
  return (
    <div className="photo-info-section">
      <h4 className="photo-info-section-heading">{title}</h4>
      {children}
    </div>
  );
}

// A section of one exif group: the fields that have a value
function ExifSection({ title, group, fields }) {
  return (
    <Section title={title}>
      {fields.map(([key, label]) => (
        <InfoRow key={key} label={label}>
          {group[key]}
        </InfoRow>
      ))}
    </Section>
  );
}

// A link to another page of the gallery. It closes the viewer, so it does not follow the href itself.
function ViewerLink({ path, onFollow, children }) {
  return (
    <a
      className="photo-info-person-link"
      href={`#${path}`}
      onClick={(e) => {
        e.stopPropagation();
        e.preventDefault();
        onFollow(path);
      }}
    >
      {children}
    </a>
  );
}

// The details of one photo beside the viewer.
// onFollow(path) goes to another page of the gallery, onClose hides the panel.
export default function PhotoInfoPanel({ photo, onFollow, onClose }) {
  const people = photoPeople(photo);
  const exif = photo.exif || {};
  const camera = exif.camera;
  const album = site_data.albums_enabled && photo.albumSlug && albums_data?.[photo.albumSlug];

  return (
    <div className="photo-info-panel">
      <div className="photo-info-panel-header">
        <button type="button" className="photo-info-panel-close" onClick={onClose} title="Close info panel">
          <Icon name="times" />
        </button>
        <span className="photo-info-panel-title">Info</span>
      </div>
      <div className="photo-info-content">
        <Section title="General">
          <InfoRow label="File">{photo.name}</InfoRow>
          {photo.width && photo.height && (
            <InfoRow label="Dimensions">
              {photo.width} × {photo.height}
            </InfoRow>
          )}
          {photo.date && <InfoRow label="Date">{formatDate(photo.date)}</InfoRow>}
          {album && (
            <InfoRow label="Album" as="div">
              <ViewerLink path={`/collections/albums/${photo.albumSlug}`} onFollow={onFollow}>
                {album.name}
              </ViewerLink>
            </InfoRow>
          )}
          {people.length > 0 && (
            <InfoRow label="People" as="div">
              {people.map((person, idx) => (
                <ViewerLink key={person.slug} path={`/collections/people/${person.slug}`} onFollow={onFollow}>
                  {person.name}
                  {idx < people.length - 1 ? ', ' : ''}
                </ViewerLink>
              ))}
            </InfoRow>
          )}
        </Section>
        {hasEntries(camera) && (
          <Section title="Camera">
            <InfoRow label="Camera">{[camera.make, camera.model].filter(Boolean).join(' ')}</InfoRow>
            <InfoRow label="Lens">{camera.lens}</InfoRow>
            <InfoRow label="Software">{camera.software}</InfoRow>
          </Section>
        )}
        {hasEntries(exif.shot) && <ExifSection title="Shot" group={exif.shot} fields={SHOT_FIELDS} />}
        {exif.image?.color_space && (
          <Section title="Image">
            <InfoRow label="Color space">{exif.image.color_space}</InfoRow>
          </Section>
        )}
        {hasEntries(exif.rights) && <ExifSection title="Rights" group={exif.rights} fields={RIGHTS_FIELDS} />}
        {hasEntries(exif.gps) && <ExifSection title="Location" group={exif.gps} fields={GPS_FIELDS} />}
      </div>
    </div>
  );
}
