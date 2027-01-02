# Fussel

![License Badge](https://img.shields.io/github/license/cbenning/fussel)
![Version Badge](https://img.shields.io/github/v/release/cbenning/fussel)

**Fussel** is a static photo gallery generator that builds beautiful, mobile-friendly photo galleries from a directory of photos. Once generated, your gallery is a completely static site with no server-side code required.

**[View Demo Site](https://benninger.ca/fussel-demo/)**

## ✨ Features

- 🖼️ **Static Site Generation** - No server-side code required once generated
- 📷 **EXIF Info Panel** - View camera, lens, shot settings, and GPS data for each photo
- 👥 **People Detection** - Automatically creates galleries for people found in XMP face tags
- 🏷️ **Face Tag Overlay** - Face rectangles displayed over photos in the modal viewer
- 🔍 **Zoom & Pan** - Pinch/scroll to zoom and drag to pan photos in the viewer
- 🎨 **Watermarking** - Add watermarks to protect your photos
- 📱 **Mobile Friendly** - Responsive design that works on all devices
- 🌗 **Themes & Dark Mode** - 8 curated themes with automatic OS light/dark detection and a navbar toggle
- 🔄 **Upright photos** - Resized copies are rotated by the photo's EXIF orientation
- 🔗 **Clean URLs** - Predictable slug-based URLs for easy sharing
- ⚡ **Fast Generation** - Parallel processing for quick builds
- ⬇️ **Download Control** - Optionally allow/prevent original photo downloads

## 📸 Screenshots

| Albums View | Album View |
|-------------|------------|
| ![Albums Screenshot](https://user-images.githubusercontent.com/153700/81897761-1e904780-956c-11ea-9450-fbdb286b95fc.png?raw=true "Albums Screenshot") | ![Album Screenshot](https://user-images.githubusercontent.com/153700/81897716-120bef00-956c-11ea-9204-b8e90ffb24f8.png?raw=true "Album Screenshot") |

| People View | Person View |
|-------------|-------------|
| ![People Screenshot](https://user-images.githubusercontent.com/153700/81897685-fef91f00-956b-11ea-8df6-9c23fad83bb2.png?raw=true "People Screenshot") | ![Person Screenshot](https://user-images.githubusercontent.com/153700/81897698-091b1d80-956c-11ea-9acb-6195d9673407.png?raw=true "Person Screenshot") |

## 🎬 Demo

![Demo Gif](https://user-images.githubusercontent.com/153700/81898094-d58cc300-956c-11ea-90eb-f8ce5561f63d.gif?raw=true "Modal Screenshot")

## 🚀 Quick Start

### Option 1: Install from PyPI (Recommended)

The quickest way to run Fussel. It needs only Python 3.11.5+ ([uv](https://docs.astral.sh/uv/getting-started/installation/) recommended). No Node.js or npm: the web app ships prebuilt in the package.

```bash
# 1. Get the config template and edit it. At minimum set gallery.input_path and gallery.output_path
curl -O https://raw.githubusercontent.com/cbenning/fussel/main/sample_config.yml
cp sample_config.yml config.yml

# 2. Run it without installing anything
uvx fussel --config config.yml

# or install it once and run it
uv tool install fussel
fussel --config config.yml

# 3. Preview the result
python -m http.server --directory <your output_path>
```

To update, run `uv tool upgrade fussel` (`uvx` fetches the latest version each time it runs). Fussel is a regular PyPI package, so `pipx install fussel` or `pip install fussel` also work.

Relative paths in the config (such as `gallery.output_path`) resolve from the directory you run `fussel` in. Without `--config` it reads `./config.yml`.

`gallery.output_path` must not be `gallery.input_path` or a folder inside it. Fussel stops with an error, because the generated site would be imported as albums on the next run.

### Option 2: Using Docker (No Python Required)

Docker runs Fussel without installing anything else locally.

#### Using Docker Compose (Easiest)

1. **Set your paths** using environment variables:
   ```bash
   export INPUT_DIR=/absolute/path/to/your/photos
   export OUTPUT_DIR=/absolute/path/to/output
   docker-compose up
   ```

   Or edit `docker-compose.yml` directly and replace the path placeholders.


2. **Optional: Customize settings** via environment variables or `.env` file:
   ```bash
   # Example .env file (or export these before running docker-compose)
   INPUT_DIR=/home/user/photos
   OUTPUT_DIR=/home/user/gallery-output
   PUID=1000              # Your user ID (run 'id -u' to find it)
   PGID=1000              # Your group ID (run 'id -g' to find it)
   PARALLEL_TASKS=4
   FACE_TAG_ENABLE=True
   WATERMARK_ENABLE=True
   ```

3. **After generation completes**, your gallery will be in the `OUTPUT_DIR` you specified. You can preview it locally or upload it to a web host.

#### Using Docker Run

```bash
docker run \
  -v <input-dir>:/input:ro \
  -v <output-dir>:/output \
  -e PGID=$(id -g) \
  -e PUID=$(id -u) \
  -e INPUT_PATH="/input" \
  -e OUTPUT_PATH="/output" \
  -e PARALLEL_TASKS="4" \
  ghcr.io/cbenning/fussel:latest
```

**Notes:**
- Replace `<input-dir>` and `<output-dir>` with absolute paths to your directories
- The `PGID` and `PUID` environment variables make the container generate the gallery as your user, so the output files belong to you, preventing root-owned files
- Instead of `PUID`/`PGID` you can run the container as your user with `--user $(id -u):$(id -g)`. The output folder must then already exist and be writable by you
- With either, that user needs read access to all your photos (and to a custom watermark), otherwise the run stops before generating and names examples. If access comes from a group, set `PGID` to it or add it with `--group-add <gid>` (`group_add` in compose)
- After the container completes, your generated gallery will be in `<output-dir>`

See [Docker Configuration](#-docker-configuration) below for all available options.

### Option 3: Local Installation (development)

For developing Fussel, or running it from a clone. Most users want Option 1 or 2.

#### Prerequisites

- **Python** 3.11.5+ (3.10 is no longer supported: Pillow 13 fixes many security vulnerabilities and requires 3.11+. Soup Sieve 4, which fixes several security issues, requires 3.11.5+)
- **uv** - Python package manager ([install](https://docs.astral.sh/uv/getting-started/installation/))
- **Node.js** v22.22.2+ or v24.15+, with the npm that comes with it
- **Make** (optional, but recommended for easier setup)

#### Installation Steps

1. **Clone the repository:**
   ```bash
   git clone https://github.com/cbenning/fussel.git
   cd fussel
   ```

2. **Install dependencies:**
   ```bash
   make install
   ```

3. **Configure Fussel:**
   ```bash
   cp sample_config.yml config.yml
   ```

   Edit `config.yml` and set at minimum:
   - `gallery.input_path` - Path to your photos directory
   - `gallery.output_path` - Where to generate the site (default: `site/`)

4. **Generate your gallery:**
   ```bash
   make generate
   ```

5. **Preview your site:**
   ```bash
   make serve
   ```

   Then visit `http://localhost:8000` in your browser.

## 📁 Organizing Your Photos

Your photo directory structure determines your album structure. Each subfolder becomes an album. This section explains how to organize your photos before generating your gallery.

### Directory Structure

Point `gallery.input_path` to a directory containing subfolders, where each subfolder name becomes an album name:

```
/home/user/Photos/gallery/
├── Album 1/
│   ├── photo1.jpg
│   └── photo2.jpg
├── Album 2/
│   ├── Sub Album 1/
│   │   └── photo3.jpg
│   └── photo4.jpg
└── Album 3/
    └── Sub Album 2/
        └── photo5.jpg
```

### Supported Image Formats

Fussel scans for these extensions (case-insensitive):
- JPEG (`.jpg`, `.jpeg`)
- PNG (`.png`)
- GIF (`.gif`)
- AVIF (`.avif`)
- WebP (`.webp`)

Other files in an album folder are ignored. A file whose real format does not match its extension (e.g. a PNG named `.jpg`) is skipped with a warning. Rename it to fix.

#### Feature support by format

JPEG is the primary tested format. Other formats are processed, but features that need metadata a format cannot hold are skipped without error.

| Feature | JPEG | PNG | GIF | AVIF | WebP |
|---------|------|-----|-----|------|------|
| Thumbnails and resized sizes | Yes | Yes | Partial (first frame only) | Yes | Partial (first frame only if animated) |
| Original download (if `allow_download`) | Yes | Yes | Yes (animation kept) | Yes | Yes (animation kept) |
| Face tags (XMP) and People galleries | Yes | Yes (if XMP embedded) | No (skipped) | Yes (if XMP embedded) | Yes (if XMP embedded) |
| EXIF info panel | Yes | Partial (only if EXIF embedded) | No | Partial (only if EXIF embedded) | Partial (only if EXIF embedded) |
| Capture date | Yes (EXIF, then XMP) | Yes (EXIF, then XMP, else file modified time) | No (file modified time) | Yes (EXIF, then XMP, else file modified time) | Yes (EXIF, then XMP, else file modified time) |
| Upright by EXIF orientation | Yes | Partial (only if EXIF orientation present) | No | Partial (only if EXIF orientation present) | Partial (only if EXIF orientation present) |
| Watermark | Yes | Yes | Yes | Yes | Yes |

**What happens when a feature is unsupported:**
- **Face tags:** Fussel reads face rectangles from embedded XMP (JPEG, PNG, AVIF, WebP). Photos with no XMP, and all GIFs, are processed normally with no faces and no entry in People. No error or warning is printed.
- **EXIF panel:** Photos without EXIF show no info panel data.
- **Capture date:** Fussel tries EXIF, then XMP, then file modified time. Photos sort by that date in the Photos view, so formats without EXIF sort by when the file was last changed.
- **GIF and animated WebP:** Resized copies contain the first frame only. The original download keeps the animation.
- **AVIF and WebP:** Need Pillow built with AVIF and WebP support. Pillow 13 (the minimum required) includes both in its standard wheels.

## ⚙️ Configuration

The `config.yml` file (or Docker environment variables) controls all aspects of gallery generation.

### Gallery Settings

```yaml
gallery:
  input_path: "/path/to/photos"      # Required: Your photos directory
  output_path: "site/"               # Where to generate the site
  overwrite: False                   # Force rebuild all photos
  parallel_tasks: 4                  # Parallel processing workers
  allow_download: True               # Allow downloading original photos
  exif:
    gps: False                       # Publish GPS location (info panel and downloaded originals)
```

Settings that are on or off accept `true` or `false` (also `yes`, `no`, `on`, `off`, in any case). Numbers such as `1` and `0` are an error. A section that is written as a value, for example `people: false`, is also an error: write `people:` with `enable: false` under it.

With `allow_download: False`, original files are not copied into the site, and copies left by an earlier run are deleted. The download button is hidden, and right-click save and drag-to-save are blocked. Visitors can still save the resized images they are shown, for example with the browser's developer tools or a screenshot. Resized images are limited by width only (`photo_sizes`, 1600px wide by default), so a photo narrower than that, such as a tall portrait, is shown at its full resolution.

GPS location is private by default. With `exif.gps: False`, Fussel leaves it out of the info panel and does not search files for GPS fields. Instead it rebuilds every published image from a list of what may stay: the picture itself (never re-encoded in originals), the colour profile, animation settings, and the basic camera, lens, exposure, date, orientation, artist and copyright EXIF tags. Everything else is removed from the originals offered for download, whether or not they have a location: XMP (including ratings, keywords, captions and face tags), IPTC, comments, maker notes, embedded thumbnails, extra pictures in multi-picture JPEGs (stereo pairs, HDR gain maps) and videos appended to motion photos. Face tags and dates in the gallery are still read from your input files.

If a file cannot be rebuilt with certainty (damaged files, animated AVIF, AVIF with unfamiliar parts, and formats other than JPEG, PNG, GIF, WebP and AVIF), the photo still appears in the gallery from its resized copies, but without a download button. Each such photo is named in the output. Location that is visible in the picture, or typed into the file name or the artist or copyright tags, is not removed.

### Album Settings

```yaml
gallery:
  albums:
    enable: True                     # Show Albums navigation button
    recursive: True                  # Process subfolders as albums
    recursive_name_pattern: "{parent_album} > {album}"  # Sub-album naming
```

### Photos Settings

```yaml
gallery:
  photos:
    enable: True                     # Show Photos navigation button (all photos view)
    sort_by: "date"                  # Default sort: 'date' or 'filename'
    sort_order: "desc"               # Default order: 'asc' or 'desc'
```

### People/Face Detection

```yaml
gallery:
  people:
    enable: True                     # Enable face detection from XMP tags
    manifest_photos: 6               # Photos listed per person in people.json (the count is always complete)
```

### Watermark Settings

```yaml
gallery:
  watermark:
    enable: True                     # Enable watermarks
    path: "web/src/images/fussel-watermark.png"  # Watermark image
    size_ratio: 0.3                  # Watermark size (0.0-1.0)
```

The watermark is drawn on every resized copy: the thumbnails and every display size. Original downloads (`allow_download: True`) are never watermarked. A watermark marks the photos as yours. It does not stop anyone copying them, and it can be cropped or edited out. Changing watermark settings only affects newly generated images, so run once with `overwrite: True` to apply them to an existing gallery.

### Site Settings

```yaml
site:
  http_root: "/"                     # URL root (include trailing slash)
  title: "Fussel Gallery"            # Browser tab and navbar title
  theme:
    light: "light"                   # Curated theme for light mode: light, nord, silk, lofi, dark, dim, coffee, dracula
    dark: "dark"                     # Curated theme for dark mode
    default: "auto"                  # Initial color mode: 'auto' (OS preference), 'light', or 'dark'
    allow_toggle: True               # Show light/dark toggle button in the navbar
```

`site.theme` lets you pick from 8 built-in themes (`light`, `nord`, `silk`, `lofi`, `dark`, `dim`, `coffee`, `dracula`) without rebuilding the web app. Set `light` and `dark` to pair any two themes, and choose whether visitors start in `auto` (following their OS preference), `light`, or `dark`. With `allow_toggle: True` (the default), visitors can switch between the light and dark pair from the navbar and their choice is saved in `localStorage`. Set `allow_toggle: False` to hide the toggle (with `default: "auto"`, the gallery still follows the visitor's OS light/dark preference). To lock the gallery to a single theme, also set `default: "light"` or `default: "dark"`, or assign the same theme to both `light` and `dark`.

`http_root` affects only the photo URLs. Fussel writes each photo and face thumbnail URL into the gallery data as `<http_root>static/_gallery/albums/<album-slug>/<file>`, so with `http_root: "/photos/"` a photo URL looks like `/photos/static/_gallery/albums/summer-2024/1024x768_beach-jpg.jpg`. Set it to the path the gallery is served from, or to the full address, such as `https://example.org/photos/`, which gives `https://example.org/photos/static/_gallery/albums/...`. The web app itself and the public `people.json` use relative URLs and work under any path, whatever `http_root` is.

## 🐳 Docker Configuration

This section provides detailed information about Docker configuration options. For a quick start, see the [Docker Quick Start](#option-2-using-docker-no-python-required) section above.

### Available Environment Variables

See `docker/template_config.yml` for all available configuration options. Key variables:

- `INPUT_PATH` - Path to input photos (inside container)
- `OUTPUT_PATH` - Path to output directory (inside container)
- `PARALLEL_TASKS` - Number of parallel workers (default: 1; the supplied `docker-compose.yml` sets 4)
- `OVERWRITE` - Force rebuild of all photos (default: False)
- `ALLOW_DOWNLOAD` - Allow downloading original photos (default: True)
- `EXIF_GPS` - Publish GPS location in the info panel and downloaded originals (default: False)
- `FACE_TAG_ENABLE` - Enable face detection (default: True)
- `WATERMARK_ENABLE` - Enable watermarks (default: True)
- `SITE_TITLE` - Gallery title (default: "Fussel Gallery")
- `SITE_ROOT` - HTTP root path (default: "/")
- `SITE_THEME_LIGHT` - Theme preset for light mode (default: "light")
- `SITE_THEME_DARK` - Theme preset for dark mode (default: "dark")
- `SITE_THEME_DEFAULT` - Initial color mode: `auto`, `light`, or `dark` (default: "auto")
- `SITE_THEME_ALLOW_TOGGLE` - Show light/dark toggle in the navbar (default: True)

### Complete Docker Run Example

For advanced users who want to customize all options:

```bash
docker run \
  -v <input-dir>:/input:ro \
  -v <output-dir>:/output \
  -e PGID=$(id -g) \
  -e PUID=$(id -u) \
  -e INPUT_PATH="/input" \
  -e OUTPUT_PATH="/output" \
  -e PARALLEL_TASKS="4" \
  -e OVERWRITE="False" \
  -e ALLOW_DOWNLOAD="True" \
  -e EXIF_GPS="False" \
  -e RECURSIVE="True" \
  -e RECURSIVE_NAME_PATTERN="{parent_album} > {album}" \
  -e FACE_TAG_ENABLE="True" \
  -e WATERMARK_ENABLE="True" \
  -e WATERMARK_PATH="web/src/images/fussel-watermark.png" \
  -e WATERMARK_SIZE_RATIO="0.3" \
  -e SITE_ROOT="/" \
  -e SITE_TITLE="Fussel Gallery" \
  -e SITE_THEME_LIGHT="light" \
  -e SITE_THEME_DARK="dark" \
  -e SITE_THEME_DEFAULT="auto" \
  -e SITE_THEME_ALLOW_TOGGLE="True" \
  ghcr.io/cbenning/fussel:latest
```

## 🌐 Hosting Your Gallery

Once generated, your gallery is a static site. You can host it anywhere:

1. **Upload to any web host** - Copy the contents of `gallery.output_path` to your web server's document root
2. **Use GitHub Pages** - Push the output directory to a GitHub repository and enable Pages
3. **Use a CDN** - Upload to services like Netlify, Vercel, or Cloudflare Pages
4. **Local preview** - Use `make serve` or Python's built-in server:
   ```bash
   make serve
   ```

   Or manually:
   ```bash
   python -m http.server --directory <output_path>
   ```

## 🔌 Using Gallery Data From Another Site

When people detection is enabled, Fussel also writes `people.json` at the root of the gallery, next to `index.html`. Another site (a family tree, a blog) can fetch it to show a few thumbnails for a person and link to their gallery, without knowing how Fussel names things.

```json
{
  "version": 1,
  "people": [
    {
      "name": "Jane Doe",
      "slug": "jane-doe",
      "url": "#/collections/people/jane-doe",
      "count": 12,
      "thumb": "static/_gallery/albums/trip/face_jane-doe_beach-jpg.jpg",
      "photos": [
        {
          "name": "beach.jpg",
          "thumb": "static/_gallery/albums/trip/500x500_beach-jpg.jpg",
          "src": "static/_gallery/albums/trip/1600x1600_beach-jpg.jpg",
          "url": "#/collections/people/jane-doe/beach-jpg"
        }
      ]
    }
  ]
}
```

- `thumb` is a cropped face; each photo's `thumb` is its smallest size and its `src` is its largest, for showing the photo bigger. `url` links open the gallery on that person or photo.
- Every path is relative to the gallery root, so resolve it against the address of `people.json` itself. It works under any `site.http_root`.
- `photos` holds the newest `gallery.people.manifest_photos` photos (default 6); `count` is the true total.
- People are sorted by `slug`. Nothing is listed that the People page does not already show.
- A site on another domain can only fetch `people.json` if the gallery's host sends an `Access-Control-Allow-Origin` header (GitHub Pages does). Images load either way.

## 🛠️ Development

### Development Mode

The web app loads gallery data as JSON at runtime, so it needs a generated gallery to show. The dev server serves `fussel/web/public`, so point the generator there:

1. Set `gallery.output_path` to `fussel/web/public` in `config.yml`.
2. Run `make generate` once.
3. Run `make dev` (or `cd fussel/web && npm start`) for hot reload.

`make build-web` builds the web app into `fussel/web_dist`, which is what gets bundled into the Python package. Run it before `uv build`.

**Before `make build-web` or `uv build`, empty `fussel/web/public` of generated data** (`static/`, `assets/`, `people.json`, `index.html` copies). Vite copies all of `public/` into the bundle, so a dev gallery left there ends up in the package.

### Running Tests

```bash
make test
```

This runs:
- Python tests via pytest with coverage (output in `htmlcov/`)
- JavaScript tests via Vitest (`cd fussel/web && npm test`)

### Code Formatting & Linting

```bash
make fmt     # Auto-format Python with ruff
make lint    # Check Python formatting without changes
```

### Project Structure

```
fussel/
├── fussel/              # Main Python package
│   ├── fussel.py        # The `fussel` command
│   ├── generator/       # Gallery generation logic
│   └── web/             # Vite/React frontend
│       ├── src/
│       │   └── component/  # React components + tests
│       └── vite.config.mjs
├── tests/               # Python test suite
├── docker/              # Docker image: Dockerfile, config template, start-up scripts
├── docker-compose.yml   # Docker Compose setup
├── scripts/             # Release and smoke-test scripts
├── resources/           # Editable sources of the logo and watermark
├── serve.py             # Local preview server (`make serve`)
├── config.yml           # Your configuration (not in git)
└── sample_config.yml    # Configuration template
```

## ⬆️ Upgrading: resized photos are always rotated upright

Earlier versions saved resized copies without the EXIF orientation tag and rotated them only with `gallery.exif_transpose: True`, which was off by default. Photos from phones, which are stored sideways with an orientation tag, then showed up sideways in the gallery. Fussel now always rotates the resized copies by the tag, and the `exif_transpose` setting (Docker: `EXIF_TRANSPOSE`) no longer exists. A leftover setting in your config is ignored. The original files you offer for download are not changed.

Copies of photos rotated by a quarter turn (orientations 5 to 8, which most phone portraits use) get new file names, so they are generated again on the next run, and the old sideways files stay in the output folder. Copies of photos that are flipped or turned half a circle (orientations 2 to 4) keep their names, so run once with `overwrite: True` (Docker: `OVERWRITE=True`) to replace them.

## ⬆️ Upgrading: GPS location is now off by default

Earlier versions published each photo's GPS location in the info panel and in the original files offered for download. Fussel now leaves it out unless you set `gallery.exif.gps: True` (Docker: `EXIF_GPS=True`). You do not need `overwrite: True`: the next run first cleans every image already in `<output>/static/_gallery/albums` (deleting any it cannot clean, which is then generated again), and afterwards deletes originals that it did not publish, such as those of removed or broken photos and removed albums. Copies of your gallery already uploaded elsewhere keep the location until you upload the new output and delete the files that are gone; an upload that only adds files is not enough. Because every output file is read on each run, runs on large galleries take longer.

The run stops with an error if the input folder lies inside `<output>/static/_gallery`, or if a link leads from there into the input folder.

## ⬆️ Upgrading a clone from Yarn to npm

The web app now uses npm instead of Yarn 1, and `fussel/web/package-lock.json` replaces `yarn.lock`. PyPI and Docker users need to do nothing. In a clone, after pulling:

```bash
rm -rf fussel/web/node_modules
make install-js
```

`make install-js` runs `npm ci`, which installs the exact versions in `package-lock.json`. You no longer need Yarn installed. Use `npm start`, `npm test` and `npm run build` in place of the `yarn` commands.

## ⬆️ Upgrading a clone to the prebuilt web app

Fussel now generates a gallery without building the web app each time. The web app is built once, ships in the PyPI package, and loads your gallery data as JSON when the page opens. PyPI and Docker users need to do nothing. If you run Fussel from a clone, note these changes:

- **Run `make build-web` after pulling and after changing anything in `fussel/web/src/`.** `make generate` does this for you. Running `python -m fussel.fussel` directly without a build stops with `prebuilt web app not found`.
- **Relative `gallery.output_path` now resolves from the directory you run Fussel in.** It used to resolve from the repo root. Use an absolute path to be safe.
- **`--config` is new.** Without it, Fussel reads `./config.yml` from the current directory.
- **`overwrite: True` clears only `<output_path>/static/_gallery`.** Other files in the output directory are left alone.
- **`make dev` needs generated data in `fussel/web/public`.** See [Development Mode](#development-mode).
- **`people.json` is now written to the output directory,** next to `index.html`, not into `fussel/web/public`. Delete any old `fussel/web/public/people.json`.
- **Delete leftovers from earlier versions before building:** `fussel/web/public/static`, `fussel/web/src/_gallery` and `fussel/web/build`. Vite copies everything in `public/` into the bundle, so old photos left there end up in the build and in the package.
- **Regenerate into the same `output_path`** to update an existing gallery. Old `assets/index-*.js` files from earlier builds stay in the output but are no longer used. Delete them if you want a tidy directory.
- **`http_root` no longer sets the web app's base URL.** The bundle uses relative URLs, so it works under any path. `http_root` still sets the photo URLs.

## ⬆️ Migrating from v2 to v3

v3 introduces new features and updated tooling. The steps below cover everything you need to do after pulling v3.

### 1. Update Python dependencies

v3 uses [uv](https://docs.astral.sh/uv/getting-started/installation/) instead of pip. Install it, then:

```bash
make install
```

If you previously had a `venv/` or `.venv/`, remove it first — uv manages its own `.venv`.

### 2. Update JavaScript dependencies

The build toolchain has changed from `react-scripts` (Create React App) to Vite. A fresh install is required:

```bash
cd fussel/web
rm -rf node_modules
npm ci
```

### 3. Update your `config.yml`

Several new configuration keys are available in v3. Add any you want to use — all are optional and have sensible defaults:

```yaml
gallery:
  allow_download: True       # NEW: allow/prevent original photo downloads

  albums:
    enable: True             # NEW: show/hide Albums navigation button

  photos:                    # NEW section: all-photos view
    enable: True
    sort_by: "date"
    sort_order: "desc"
```

Copy from `sample_config.yml` for the full reference.

### 4. Regenerate your gallery

```bash
make generate
```

Your existing `output_path` will be updated in-place.

### Breaking changes summary

| Area | v2 | v3 |
|------|----|----|
| Python package manager | pip / requirements.txt | uv / pyproject.toml |
| JS build tool | react-scripts (CRA) | Vite |
| JS test runner | Jest | Vitest |
| `massedit` dependency | required | removed |
| Python version | 3.8+ | 3.11.5+ |

## ❓ FAQ

### How do I update Fussel?

If installed from PyPI:
```bash
uv tool upgrade fussel   # or: pipx upgrade fussel
```

If installed via `make install` (a clone):
```bash
git pull
make install
make build-web
```

If you are coming from 3.2 or earlier, read "Upgrading a clone to the prebuilt web app" below.

If using Docker:
```bash
docker pull ghcr.io/cbenning/fussel:latest
```

### Can I customize the gallery appearance?

Yes. Start by choosing a light/dark theme pair in `config.yml` under `site.theme` (no rebuild required — available presets are `light`, `nord`, `silk`, `lofi`, `dark`, `dim`, `coffee`, and `dracula`). For deeper changes, the frontend is built with React, Vite, Tailwind CSS, and daisyUI; edit components or styles in `fussel/web/src/` and rebuild with `make build-web` or `make generate`.

### Does Fussel modify my original photos?

No. Fussel only reads from your input directory and writes to your output directory. Your original photos are never modified.

### How does the EXIF info panel work?

When viewing a photo in the modal, click the **ⓘ** button in the toolbar to open the info panel. It displays camera make/model, lens, shot settings (exposure, aperture, ISO, focal length), and GPS coordinates if present in the photo's EXIF data.

### Why don't some photos show EXIF data?

EXIF data must be embedded in the photo file. Some tools strip EXIF on export (e.g. certain social media downloads, some editors). Photos taken with a smartphone or dedicated camera typically have full EXIF data.

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## 🔗 Links

- [Demo Site](https://benninger.ca/fussel-demo/)
- [GitHub Repository](https://github.com/cbenning/fussel)
- [Issue Tracker](https://github.com/cbenning/fussel/issues)
