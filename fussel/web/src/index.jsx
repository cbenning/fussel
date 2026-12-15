// Bulma and its dark-mode rules come first so the app styles override them, as when they were CDN links.
import 'bulma/css/bulma.min.css';
import 'bulma-prefers-dark/css/bulma-prefers-dark.min.css';
import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './component/App';
import { loadGallery } from './gallery.js';
import './index.css';

import { HashRouter } from 'react-router';

const root = ReactDOM.createRoot(document.getElementById('app'));

loadGallery().then(
  () =>
    root.render(
      <React.StrictMode>
        <HashRouter>
          <App id="appElement" />
        </HashRouter>
      </React.StrictMode>
    ),
  (error) => {
    console.error(error);
    root.render(<p style={{ padding: '2rem' }}>Failed to load the gallery data.</p>);
  }
);
