import { Component } from 'react';
import { albums_data } from '../gallery.js';
import { people_data } from '../gallery.js';
import { Link } from 'react-router';
import './Collections.css';

import withRouter from './withRouter';
import Icon from './Icon';
import NotFound from './NotFound';

class Collections extends Component {
  constructor(props) {
    super(props);
    this.state = {};
  }

  generateCards = (collectionType, subjects) => {
    return (
      <div className="columns is-multiline">
        {Object.keys(subjects).map((subject) => {
          return this.generateCard(collectionType, subjects[subject]);
        })}
      </div>
    );
  };

  generateCard = (collectionType, subject) => {
    return (
      <Link key={subject.slug} className="column is-one-quarter" to={`/collections/${collectionType}/${subject.slug}`}>
        <div className="card">
          <div className="card-image">
            <figure className="image is-4by3 subject-photo">
              <img className="subject-photo" src={subject.src} alt={subject.name} />
            </figure>
          </div>
          <div className="card-content">
            <div className="media-content">
              <p className="title is-5">{subject.name}</p>
              <p className="subtitle is-7">
                {subject.photos.length} Photo{subject.photos.length === 1 ? '' : 's'}
              </p>
            </div>
          </div>
        </div>
      </Link>
    );
  };

  title = (collectionType) => {
    let titleStr = 'Unknown';
    if (collectionType === 'albums') {
      titleStr = 'Albums';
    } else if (collectionType === 'people') {
      titleStr = 'People';
    }
    return titleStr;
  };

  collections = (collectionType) => {
    if (collectionType === 'albums') {
      return albums_data;
    } else if (collectionType === 'people') {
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
    return (
      <div className="container">
        <section className="hero is-small">
          <div className="hero-body">
            <nav className="breadcrumb" aria-label="breadcrumbs">
              <ul>
                <li key="1" className="is-active">
                  <Icon name="book" className="fa-lg" />
                  <Link className="title is-5" to={`/collections/${collectionType}`} aria-current="page">
                    &nbsp;&nbsp;{this.title(collectionType)}
                  </Link>
                </li>
              </ul>
            </nav>
          </div>
        </section>
        {this.generateCards(collectionType, subjects)}
      </div>
    );
  }
}

export default withRouter(Collections);
