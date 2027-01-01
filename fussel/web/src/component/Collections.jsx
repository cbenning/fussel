import { Component } from 'react';
import { Link } from 'react-router';
import { albums_data, people_data } from '../gallery.js';
import Icon from './Icon';
import NotFound from './NotFound';
import withRouter from './withRouter';

class Collections extends Component {
  photoCountLabel = (count) => `${count} Photo${count === 1 ? '' : 's'}`;

  generateAlbumCard = (collectionType, subject) => {
    const count = subject.photos.length;
    return (
      <Link
        key={subject.slug}
        to={`/collections/${collectionType}/${subject.slug}`}
        className="card group overflow-hidden border border-base-300/80 bg-base-100 shadow-xs transition-all duration-200 hover:-translate-y-1 hover:border-base-content/20 hover:shadow-lg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
      >
        <figure className="relative aspect-[4/3] w-full overflow-hidden bg-base-200">
          <img
            className="subject-photo h-full w-full object-cover transition-transform duration-300 ease-out group-hover:scale-105"
            src={subject.src}
            alt={subject.name}
            loading="lazy"
          />
        </figure>
        <div className="card-body gap-1 p-4">
          <h2 className="card-title line-clamp-2 text-base font-semibold text-base-content group-hover:text-primary transition-colors">
            {subject.name}
          </h2>
          <p className="text-xs font-medium tabular-nums text-base-content/85">{this.photoCountLabel(count)}</p>
        </div>
      </Link>
    );
  };

  generatePersonCard = (collectionType, subject) => {
    const count = subject.photos.length;
    return (
      <Link
        key={subject.slug}
        to={`/collections/${collectionType}/${subject.slug}`}
        className="group flex flex-col items-center rounded-box border border-transparent p-4 text-center transition-all duration-200 hover:-translate-y-1 hover:border-base-300/80 hover:bg-base-100 hover:shadow-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
      >
        <div className="avatar mb-3">
          <div className="h-28 w-28 sm:h-32 sm:w-32 rounded-full bg-base-200 ring-2 ring-base-300 ring-offset-2 ring-offset-base-100 transition-all duration-200 group-hover:ring-primary">
            <img
              className="subject-photo h-full w-full object-cover transition-transform duration-300 ease-out group-hover:scale-105"
              src={subject.src}
              alt={subject.name}
              loading="lazy"
            />
          </div>
        </div>
        <p className="line-clamp-2 text-sm font-semibold text-base-content group-hover:text-primary transition-colors">
          {subject.name}
        </p>
        <p className="mt-0.5 text-xs tabular-nums text-base-content/85">{this.photoCountLabel(count)}</p>
      </Link>
    );
  };

  generateCards = (collectionType, subjects) => {
    const entries = Object.values(subjects);
    if (entries.length === 0) {
      return (
        <div className="rounded-box border border-dashed border-base-300 bg-base-100/60 px-6 py-14 text-center">
          <p className="text-base font-semibold text-base-content">No {this.title(collectionType).toLowerCase()} yet</p>
          <p className="mt-1 text-sm text-base-content/85">
            Add photos and regenerate the gallery to populate this view.
          </p>
        </div>
      );
    }

    if (collectionType === 'people') {
      return (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6">
          {entries.map((subject) => this.generatePersonCard(collectionType, subject))}
        </div>
      );
    }

    return (
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {entries.map((subject) => this.generateAlbumCard(collectionType, subject))}
      </div>
    );
  };

  title = (collectionType) => {
    if (collectionType === 'albums') {
      return 'Albums';
    }
    if (collectionType === 'people') {
      return 'People';
    }
    return 'Unknown';
  };

  iconName = (collectionType) => {
    if (collectionType === 'people') {
      return 'user-friends';
    }
    return 'book';
  };

  collections = (collectionType) => {
    if (collectionType === 'albums') {
      return albums_data;
    }
    if (collectionType === 'people') {
      return people_data;
    }
    return null;
  };

  render() {
    // If this is the index we dont get this info from the route
    // so if we're missing the param we pull it from props which
    // will have been passed in manually
    const collectionType =
      'collectionType' in this.props.params ? this.props.params.collectionType : this.props.collectionType;
    const subjects = this.collections(collectionType);
    if (subjects == null) {
      return <NotFound />;
    }
    const totalCount = Object.keys(subjects).length;

    return (
      <div className="fussel-container">
        <header className="mb-6 flex flex-wrap items-center justify-between gap-3">
          <nav className="breadcrumb" aria-label="breadcrumbs">
            <ul>
              <li key="1" className="is-active">
                <span className="text-base-content/60">
                  <Icon name={this.iconName(collectionType)} className="fa-lg" />
                </span>
                <Link
                  className="text-xl font-semibold tracking-tight text-base-content transition-colors hover:text-primary"
                  to={`/collections/${collectionType}`}
                  aria-current="page"
                >
                  {this.title(collectionType)}
                </Link>
              </li>
            </ul>
          </nav>
          <span className="badge badge-ghost badge-sm font-medium tabular-nums">{totalCount}</span>
        </header>
        {this.generateCards(collectionType, subjects)}
      </div>
    );
  }
}

export default withRouter(Collections);
