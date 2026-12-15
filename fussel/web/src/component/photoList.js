// Plain functions on lists of photos: who is in a photo, which photos to show, where one is in the list.

// The people tagged in a photo, once each
export function photoPeople(photo) {
  if (!photo || !Array.isArray(photo.faces)) return [];
  const people = [];
  for (const face of photo.faces) {
    if (face?.slug && !people.some((p) => p.slug === face.slug)) {
      people.push({ name: face.name, slug: face.slug });
    }
  }
  return people;
}

const faceSlugs = (photo) => {
  if (!photo || !Array.isArray(photo.faces)) return [];
  return photo.faces
    .map((face) => (face && typeof face === 'object' ? face.slug : null))
    .filter((slug) => slug !== null && slug !== undefined && slug !== '');
};

// The photos that show all of the selected people (not just any of them)
export function filterByPeople(photos, selectedPeople) {
  if (selectedPeople.length === 0) return photos;
  return photos.filter((photo) => {
    const slugs = faceSlugs(photo);
    return selectedPeople.every((slug) => slugs.includes(slug));
  });
}

// A copy of the photos sorted by date, 'asc' for oldest first and otherwise newest first.
// Photos without a date count as the oldest. The input is not changed: photos_data is
// shared module state. Each date is parsed once instead of in every comparison.
export function sortByDate(photos, sortOrder) {
  const direction = sortOrder === 'asc' ? 1 : -1;
  return photos
    .map((photo) => ({ photo, time: photo.date ? new Date(photo.date).getTime() : 0 }))
    .sort((a, b) => (a.time > b.time ? direction : a.time < b.time ? -direction : 0))
    .map((entry) => entry.photo);
}

// The index of the photo with this slug. A slug alone can match photos from several
// albums, so the album slug picks between them when there is one, and the current
// index is kept when that photo already matches. -1 if there is no such photo.
export function findPhotoIndex(photos, slug, albumSlug, currentIndex) {
  const current = photos[currentIndex];
  if (current && current.slug === slug && (!albumSlug || current.albumSlug === albumSlug)) {
    return currentIndex;
  }
  if (albumSlug) {
    const exact = photos.findIndex((p) => p.slug === slug && p.albumSlug === albumSlug);
    if (exact !== -1) return exact;
  }
  return photos.findIndex((p) => p.slug === slug);
}
