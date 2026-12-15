// Photo slugs are unique only within an album, so views that mix albums key
// photos on album and slug. Photos in albums.json and people.json carry no
// albumSlug; their src (which includes the album folder) is unique instead.
export const photoKey = (photo) =>
  photo.albumSlug ? `${photo.albumSlug}/${photo.slug}` : (photo.src || photo.slug);

// The page of a collection: /collections/photos has no collection name,
// albums and people are /collections/{type}/{collection}.
export const collectionPath = (collectionType, collection) =>
  collectionType === 'photos' ? '/collections/photos' : `/collections/${collectionType}/${collection}`;

// The page of one photo in the viewer. The photos view includes the album slug,
// as the same photo slug can occur in several albums.
export const photoPath = (collectionType, collection, { slug, albumSlug }) => {
  if (collectionType === 'photos' && albumSlug) {
    return `/collections/photos/${albumSlug}/${slug}`;
  }
  return `${collectionPath(collectionType, collection)}/${slug}`;
};
