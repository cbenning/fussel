import React from 'react';
import ReactDOM from 'react-dom/client';
import { HashRouter } from 'react-router';
import App from './component/App';
import { applyTheme } from './component/theme';
import { loadGallery, site_data } from './gallery.js';
import './index.css';

const root = ReactDOM.createRoot(document.getElementById('app'));

loadGallery().then(
  () => {
    applyTheme(site_data);
    root.render(
      <React.StrictMode>
        <HashRouter>
          <App id="appElement" />
        </HashRouter>
      </React.StrictMode>
    );
  },
  (error) => {
    console.error(error);
    root.render(<p className="p-8 text-base-content">Failed to load the gallery data.</p>);
  }
);
