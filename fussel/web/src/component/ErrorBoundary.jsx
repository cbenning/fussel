import React, { Component } from 'react';
import { Outlet, useLocation } from 'react-router';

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
        <div className="message" role="alert">
          Something went wrong showing this page.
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
