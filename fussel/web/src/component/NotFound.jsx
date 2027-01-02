import { Component } from 'react';
import { Link } from 'react-router';
import withRouter from './withRouter';

class NotFound extends Component {
  render() {
    return (
      <div className="fussel-container flex min-h-[55vh] items-center justify-center">
        <div className="card w-full max-w-md border border-base-300 bg-base-100 shadow-sm">
          <div className="card-body items-center text-center">
            <div className="message text-2xl font-bold text-base-content">Not Found</div>
            <p className="text-sm text-base-content/85">
              The album, person, or photo you are looking for could not be found.
            </p>
            <div className="card-actions mt-3">
              <Link to="/" className="btn btn-primary btn-sm">
                Back to gallery
              </Link>
            </div>
          </div>
        </div>
      </div>
    );
  }
}

export default withRouter(NotFound);
