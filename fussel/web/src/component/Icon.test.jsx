/**
 * Tests for the bundled icons and for loading no third-party assets
 */
import fs from 'node:fs';
import path from 'node:path';
import { render } from '@testing-library/react';
import { HashRouter } from 'react-router';
import Icon from './Icon';
import Navbar from './Navbar';

describe('Icon', () => {
  it('renders an inline SVG sized like Font Awesome', () => {
    const { container } = render(<Icon name="book" className="fa-lg" />);
    const svg = container.querySelector('svg');
    expect(svg).toHaveClass('svg-inline--fa', 'fa-book', 'fa-w-14', 'fa-lg');
    expect(svg).toHaveAttribute('viewBox', '0 0 448 512');
    expect(svg).toHaveAttribute('aria-hidden', 'true');
    expect(svg.querySelector('path').getAttribute('d')).toMatch(/^M448 360V24/);
  });

  it('has every icon the app uses', () => {
    const names = [
      'book',
      'images',
      'user-friends',
      'chevron-up',
      'chevron-down',
      'times',
      'search-plus',
      'search-minus',
      'compress',
      'download',
      'info-circle',
      'sun',
      'moon'
    ];
    for (const name of names) {
      const { container } = render(<Icon name={name} />);
      expect(container.querySelector(`svg.fa-${name} path`)).not.toBeNull();
    }
  });

  it('is used by the navbar instead of Font Awesome <i> tags', () => {
    const { container } = render(
      <HashRouter>
        <Navbar hasAlbums hasPhotos hasPeople />
      </HashRouter>
    );
    expect(container.querySelectorAll('i.fas')).toHaveLength(0);
    // 3 navigation icons + 1 theme toggle icon
    expect(container.querySelectorAll('svg.svg-inline--fa')).toHaveLength(4);
  });
});

describe('index.html', () => {
  it('loads no stylesheets or scripts from other hosts', () => {
    const html = fs.readFileSync(path.resolve(__dirname, '../../index.html'), 'utf8');
    expect(html).not.toMatch(/<link[^>]+href="(https?:)?\/\//);
    expect(html).not.toMatch(/<script[^>]+src="(https?:)?\/\//);
  });
});

describe('third-party licences', () => {
  // The build copies public/ into the site, which is the only place the attribution can ship
  // (a comment in Icon.jsx is stripped by the build).
  it('ships the notices that Font Awesome, Tailwind CSS and daisyUI require', () => {
    const text = fs.readFileSync(path.resolve(__dirname, '../../public/third-party-licenses.txt'), 'utf8');
    expect(text).toContain('Font Awesome Free');
    expect(text).toContain('CC BY 4.0');
    expect(text).toContain('Tailwind Labs');
    expect(text).toContain('Pouya Saadeghi');
  });
});
