import { Component } from 'react';
import Navbar from './Navbar';
import Collections from './Collections';
import Collection from './Collection';
import NotFound from './NotFound';
import RouteErrorBoundary from './ErrorBoundary';
import { site_data } from '../gallery.js';
import { Navigate, Routes, Route, useParams } from 'react-router';
import { Helmet, HelmetProvider } from 'react-helmet-async';

// Renders its children only for a collection type that exists and is enabled
// (albums or people; photos has its own routes), and Not Found otherwise.
function EnabledCollectionType({ enabled, children }) {
  const { collectionType } = useParams();
  return Object.hasOwn(enabled, collectionType) && enabled[collectionType] ? children : <NotFound />;
}

export default class App extends Component {
  render() {
    const albums = !!site_data.albums_enabled;
    const photos = !!site_data.photos_enabled;
    const people = !!site_data.people_enabled;
    const collectionTypes = { albums, people };

    // The first enabled view is the home page
    let index = <NotFound />;
    if (albums) {
      index = <Collections collectionType="albums" />;
    } else if (photos) {
      // The viewer closes when Back returns to the Photos URL, so use that URL
      index = <Navigate to="/collections/photos" replace />;
    } else if (people) {
      index = <Collections collectionType="people" />;
    }

    return (
      <HelmetProvider>
        <div>
          <Helmet>
            <title>{site_data.site_name}</title>
          </Helmet>
          <Routes>
            <Route path="/" element={<Navbar hasPeople={people} hasAlbums={albums} hasPhotos={photos} />}>
              <Route element={<RouteErrorBoundary />}>
                <Route index element={index} />
                {photos && <Route path="collections/photos" element={<Collection />} />}
                {photos && <Route path="collections/photos/:albumSlug/:image" element={<Collection />} />}
                {photos && <Route path="collections/photos/:image" element={<Collection />} />}
                <Route
                  path="collections/:collectionType"
                  element={
                    <EnabledCollectionType enabled={collectionTypes}>
                      <Collections />
                    </EnabledCollectionType>
                  }
                />
                <Route
                  path="collections/:collectionType/:collection"
                  element={
                    <EnabledCollectionType enabled={collectionTypes}>
                      <Collection />
                    </EnabledCollectionType>
                  }
                />
                <Route
                  path="collections/:collectionType/:collection/:image"
                  element={
                    <EnabledCollectionType enabled={collectionTypes}>
                      <Collection />
                    </EnabledCollectionType>
                  }
                />

                {/* Using path="*"" means "match anything", so this route
                    acts like a catch-all for URLs that we don't have explicit
                    routes for. */}
                <Route path="*" element={<NotFound />} />
              </Route>
            </Route>
          </Routes>
        </div>
      </HelmetProvider>
    );
  }
}
