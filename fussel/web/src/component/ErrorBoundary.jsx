import { Component } from 'react';
import { Link, Outlet, useLocation } from 'react-router';

// Shows a message instead of a blank page when a page throws while rendering.
// A change of resetKey (the URL path) clears the error, so the navbar still works.
export class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    console.error(error, info.componentStack);
  }

  componentDidUpdate(prevProps) {
    if (this.state.error && prevProps.resetKey !== this.props.resetKey) {
      this.setState({ error: null });
    }
  }

  render() {
    if (this.state.error) {
      return (
        <div className="fussel-container flex min-h-[55vh] items-center justify-center">
          <div className="card w-full max-w-md border border-error/30 bg-base-100 shadow-sm">
            <div className="card-body items-center text-center">
              <div className="message text-lg font-semibold text-base-content" role="alert">
                Something went wrong showing this page.
              </div>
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
    return this.props.children;
  }
}

// Layout route element: wraps the child routes in an ErrorBoundary.
export default function RouteErrorBoundary() {
  const location = useLocation();
  return (
    <ErrorBoundary resetKey={location.pathname}>
      <Outlet />
    </ErrorBoundary>
  );
}
