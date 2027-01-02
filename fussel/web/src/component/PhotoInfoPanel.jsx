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
    <Tag className="photo-info-item flex items-start gap-2 text-xs leading-relaxed">
      <span className="photo-info-label w-20 shrink-0 font-semibold text-white/75">{label}:</span>
      <span className="photo-info-value min-w-0 break-words tabular-nums text-white/95">{children}</span>
    </Tag>
  );
}

function Section({ title, children }) {
  return (
    <div className="photo-info-section border-b border-white/10 px-4 py-3 last:border-b-0">
      <h4 className="photo-info-section-heading mb-2 text-[10px] font-bold uppercase tracking-wider text-white/65">
        {title}
      </h4>
      <div className="flex flex-col gap-1.5">{children}</div>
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
      className="photo-info-person-link text-sky-300 underline decoration-sky-300/60 underline-offset-2 transition-colors hover:text-sky-200"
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

// The details of one photo beside the viewer (side panel on desktop, bottom sheet on mobile).
// onFollow(path) goes to another page of the gallery, onClose hides the panel.
export default function PhotoInfoPanel({ photo, onFollow, onClose }) {
  const people = photoPeople(photo);
  const exif = photo.exif || {};
  const camera = exif.camera;
  const shot = exif.shot || {};
  const album = site_data.albums_enabled && photo.albumSlug && albums_data?.[photo.albumSlug];

  const shotBadges = [
    ['focal_length', shot.focal_length],
    ['aperture', shot.aperture],
    ['exposure', shot.exposure],
    ['iso', shot.iso ? `ISO ${shot.iso}` : null]
  ].filter(([, value]) => Boolean(value));

  return (
    <aside className="photo-info-panel max-h-[45vh] w-full shrink-0 overflow-y-auto rounded-t-2xl border-t border-white/15 bg-neutral-950/95 text-white backdrop-blur-md md:max-h-none md:h-full md:w-72 md:rounded-none md:border-l md:border-t-0">
      <div className="photo-info-panel-header sticky top-0 z-10 flex items-center justify-between gap-2 border-b border-white/10 bg-neutral-950/95 px-4 py-3">
        <span className="photo-info-panel-title text-xs font-bold uppercase tracking-wider text-white/80">Info</span>
        <button
          type="button"
          className="photo-info-panel-close inline-flex h-6 w-6 items-center justify-center rounded-full text-white/75 transition-colors hover:bg-white/10 hover:text-white cursor-pointer"
          onClick={onClose}
          title="Close info panel"
          aria-label="Close info panel"
        >
          <Icon name="times" />
        </button>
      </div>

      {shotBadges.length > 0 && (
        <div className="photo-info-pills flex flex-wrap gap-1.5 border-b border-white/10 px-4 py-3">
          {shotBadges.map(([field, pill]) => (
            <span
              key={field}
              className="rounded-md border border-white/10 bg-white/10 px-2 py-0.5 text-[11px] font-semibold tabular-nums text-white/95"
            >
              {pill}
            </span>
          ))}
        </div>
      )}

      <div className="photo-info-content flex flex-col">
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
    </aside>
  );
}
