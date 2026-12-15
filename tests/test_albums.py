"""
Tests for Albums class in fussel.generator.generate module.
"""

from unittest.mock import MagicMock, Mock, patch

import pytest
from PIL import Image

from fussel.generator.albums import Album, Albums, pick_album_thumbnail
from fussel.generator.config import Config
from fussel.generator.photo import Photo


class TestAlbumsSingleton:
    """Tests for Albums singleton pattern."""

    def test_cannot_instantiate_directly(self):
        """Test that Albums cannot be instantiated directly."""
        with pytest.raises(RuntimeError, match="Call instance\\(\\) instead"):
            Albums()

    def test_instance_returns_singleton(self):
        """Test that instance() returns the same object."""
        instance1 = Albums.instance()
        instance2 = Albums.instance()

        assert instance1 is instance2
        assert instance1 is Albums._instance

    def test_albums_initialization(self):
        """Test that Albums initializes correctly."""
        albums = Albums.instance()

        assert albums.albums == {}
        assert isinstance(albums.slugs, set)
        assert len(albums.slugs) == 0


class TestAlbumsMethods:
    """Tests for Albums class methods."""

    def test_add_album(self):
        """Test adding an album to Albums."""
        albums = Albums.instance()
        album = Album(name="Test Album", slug="test-album")

        albums.add_album(album)

        assert "test-album" in albums.albums
        assert albums.albums["test-album"] == album

    def test_json_dump_obj(self):
        """Test JSON serialization of Albums."""
        albums = Albums.instance()
        album1 = Album(name="Album 1", slug="album-1")
        album2 = Album(name="Album 2", slug="album-2")

        albums.add_album(album1)
        albums.add_album(album2)

        result = albums.json_dump_obj()

        assert result == albums.albums
        assert "album-1" in result
        assert "album-2" in result

    def test_getitem(self):
        """Test __getitem__ for accessing albums by index."""
        albums = Albums.instance()
        album1 = Album(name="Album 1", slug="album-1")
        album2 = Album(name="Album 2", slug="album-2")

        albums.add_album(album1)
        albums.add_album(album2)

        # __getitem__ returns albums as list values
        assert albums[0] in [album1, album2]
        assert albums[1] in [album1, album2]
        assert albums[0] != albums[1]

    @patch("fussel.generator.albums.find_unique_slug")
    @patch("fussel.generator.albums.is_supported_album")
    @patch("fussel.generator.albums.is_supported_photo")
    @patch("fussel.generator.albums.os.listdir")
    @patch("fussel.generator.albums.os.path.join")
    @patch("fussel.generator.albums.os.path.basename")
    @patch("fussel.generator.albums.os.makedirs")
    @patch("fussel.generator.albums.Config")
    @patch("fussel.generator.albums.Pool")
    @patch("fussel.generator.albums.People")
    def test_process_path(
        self,
        mock_people,
        mock_pool,
        mock_config,
        mock_makedirs,
        mock_basename,
        mock_join,
        mock_listdir,
        mock_is_photo,
        mock_is_album,
        mock_find_slug,
    ):
        """Test process_path method."""
        albums = Albums.instance()

        # Setup mocks
        mock_config.instance.return_value.recursive_albums = False
        mock_config.instance.return_value.recursive_albums_name_pattern = "{parent_album} > {album}"
        mock_config.instance.return_value.parallel_tasks = 2

        mock_listdir.return_value = ["album1", "album2"]
        mock_join.side_effect = lambda *args: "/".join(args)
        mock_basename.side_effect = lambda p: p.split("/")[-1]
        mock_is_album.return_value = True
        mock_is_photo.return_value = False
        mock_find_slug.return_value = "album-1"

        mock_yaml_config = Mock()

        # Mock Pool to return empty results
        mock_pool_instance = MagicMock()
        mock_pool_instance.__enter__.return_value.map.return_value = []
        mock_pool.return_value = mock_pool_instance

        mock_people.instance.return_value.detect_faces = Mock()

        albums.process_path(
            root_path="/input",
            output_albums_photos_path="/output",
            external_root="/external",
            yaml_config=mock_yaml_config,
        )

        # Verify albums were processed
        assert mock_listdir.called

    @patch("fussel.generator.albums.find_unique_slug")
    @patch("fussel.generator.albums.is_supported_album")
    @patch("fussel.generator.albums.is_supported_photo")
    @patch("fussel.generator.albums.os.listdir")
    @patch("fussel.generator.albums.os.path.join")
    @patch("fussel.generator.albums.os.path.basename")
    @patch("fussel.generator.albums.os.makedirs")
    @patch("fussel.generator.albums.Config")
    @patch("fussel.generator.albums.Pool")
    @patch("fussel.generator.albums.People")
    @patch("fussel.generator.albums.pick_album_thumbnail")
    def test_process_album_path_with_photos(
        self,
        mock_pick_thumb,
        mock_people,
        mock_pool,
        mock_config,
        mock_makedirs,
        mock_basename,
        mock_join,
        mock_listdir,
        mock_is_photo,
        mock_is_album,
        mock_find_slug,
    ):
        """Test process_album_path with photos."""
        albums = Albums.instance()

        # Setup mocks
        mock_config.instance.return_value.recursive_albums = False
        mock_config.instance.return_value.parallel_tasks = 2

        mock_listdir.return_value = ["photo1.jpg"]
        mock_join.side_effect = lambda *args: "/".join(args)
        mock_basename.side_effect = lambda p: p.split("/")[-1] if "/" in p else p
        mock_is_album.return_value = False
        mock_is_photo.return_value = True
        mock_find_slug.return_value = "photo-1"
        mock_pick_thumb.return_value = "/path/to/thumb.jpg"

        # Mock Pool to return a processed photo
        mock_photo = Photo(
            name="photo1.jpg",
            width=1000,
            height=800,
            src="/path/to/photo.jpg",
            thumb="/path/to/thumb.jpg",
            slug="photo-1",
            srcSet={},
        )
        mock_pool_instance = MagicMock()
        mock_pool_instance.__enter__.return_value.map.return_value = [("/input/photo1.jpg", mock_photo, [])]
        mock_pool.return_value = mock_pool_instance

        mock_people.instance.return_value.detect_faces = Mock()
        mock_people.instance.return_value.detect_faces.return_value = []

        mock_yaml_config = Mock()

        albums.process_album_path(
            album_dir="/input/album1",
            album_name="Album 1",
            output_albums_photos_path="/output",
            external_root="/external",
            yaml_config=mock_yaml_config,
        )

        # Verify album was added
        assert len(albums.albums) > 0 or mock_find_slug.called


class TestSymlinkLoops:
    """A symlink back to a parent folder must not make recursive album processing loop (#244)."""

    def _config(self):
        yaml_config = Mock()
        yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {"gallery.albums.recursive": True}.get(key, default)
        )
        Config.init(yaml_config)
        return yaml_config

    def _run(self, root, tmp_path):
        yaml_config = self._config()
        albums = Albums.instance()
        # Photos are not processed here, only the folder walk and which albums it produces
        with patch("fussel.generator.albums.Pool") as pool:
            pool.return_value.__enter__.return_value.map.side_effect = lambda _f, jobs: [
                (job[1], Mock(src="s", date=None), []) for job in jobs
            ]
            with patch("fussel.generator.albums.pick_album_thumbnail", return_value="s"):
                albums.process_path(str(root), str(tmp_path / "out"), "/external", yaml_config)
        return albums

    def test_symlink_to_parent_is_skipped(self, tmp_path, capsys):
        root = tmp_path / "in"
        (root / "Trip" / "Day 1").mkdir(parents=True)
        (root / "Trip" / "Day 1" / "back").symlink_to(root / "Trip")
        (root / "Trip" / "loop").symlink_to(root)
        yaml_config = self._config()

        Albums.instance().process_path(str(root), str(tmp_path / "out"), "/external", yaml_config)

        assert sorted(Albums.instance().slugs) == ["trip", "trip-day-1"]
        out = capsys.readouterr().out
        assert "Skipping" in out and "loop" in out and "back" in out

    def test_symlink_to_itself_is_skipped(self, tmp_path):
        root = tmp_path / "in"
        (root / "Trip").mkdir(parents=True)
        (root / "Trip" / "self").symlink_to(".")
        yaml_config = self._config()

        Albums.instance().process_path(str(root), str(tmp_path / "out"), "/external", yaml_config)

        assert sorted(Albums.instance().slugs) == ["trip"]

    @pytest.mark.parametrize(
        "real, link",
        [
            ("Zoo", "Birthday/see also"),  # the link sorts before the real folder
            ("2023/Rome", "0 Favourites/Rome"),
            ("Birthday", "Zoo/see also"),  # and after it
        ],
    )
    def test_link_that_does_not_loop_does_not_hide_the_real_folder(self, tmp_path, capsys, real, link):
        root = tmp_path / "in"
        (root / real).mkdir(parents=True)
        Image.new("RGB", (8, 8)).save(root / real / "one.jpg")
        (root / link).parent.mkdir(parents=True, exist_ok=True)
        (root / link).symlink_to(root / real)

        albums = self._run(root, tmp_path)

        expected = {real.replace("/", " > "), link.replace("/", " > ")}
        assert {album.name for album in albums.albums.values()} == expected
        assert "Skipping" not in capsys.readouterr().out

    def test_link_above_the_input_folder_publishes_nothing_else(self, tmp_path, capsys):
        home = tmp_path / "home"
        root = home / "gallery"
        (root / "Trip").mkdir(parents=True)
        (home / "Private").mkdir()
        Image.new("RGB", (8, 8)).save(home / "Private" / "secret.jpg")
        (root / "Trip" / "up").symlink_to(home)

        self._run(root, tmp_path)

        assert sorted(Albums.instance().slugs) == ["trip"]
        assert "Skipping" in capsys.readouterr().out

    def test_loop_through_a_folder_outside_the_input_is_skipped(self, tmp_path):
        root = tmp_path / "in"
        (root / "Trip").mkdir(parents=True)
        outside = tmp_path / "archive" / "2023" / "Rome"
        outside.mkdir(parents=True)
        (root / "Trip" / "Rome").symlink_to(outside)
        (outside / "up").symlink_to(tmp_path / "archive")

        self._run(root, tmp_path)

        assert sorted(Albums.instance().slugs) == ["trip", "trip-rome"]


class TestProcessPathOrder:
    """Top-level albums are processed in sorted order, so slugs do not depend on the filesystem (#240)."""

    def setup_method(self):
        # Listing albums may read settings, such as the output folder to skip (#266)
        Config.init(Mock(getKey=Mock(side_effect=lambda key, default=None: default)))

    @pytest.mark.parametrize(
        "listing", [["trip!", "Trip", "beach"], ["beach", "Trip", "trip!"], ["Trip", "trip!", "beach"]]
    )
    def test_albums_processed_in_sorted_order(self, tmp_path, listing):
        for name in listing:
            (tmp_path / name).mkdir()
        albums = Albums.instance()
        seen = []

        with (
            patch("fussel.generator.albums.os.listdir", return_value=listing),
            patch.object(albums, "process_album_path", side_effect=lambda _dir, name, *a: seen.append(name)),
        ):
            albums.process_path(str(tmp_path), "/output", "/external", Mock())

        assert seen == ["Trip", "beach", "trip!"]


class TestPickAlbumThumbnail:
    """Tests for pick_album_thumbnail function."""

    def test_pick_thumbnail_with_photos(self):
        """Test picking thumbnail when photos exist."""
        mock_photo = Mock()
        mock_photo.thumb = "/path/to/thumb.jpg"
        album_photos = [mock_photo]

        result = pick_album_thumbnail(album_photos)
        assert result == "/path/to/thumb.jpg"

    def test_pick_thumbnail_empty_list(self):
        """Test picking thumbnail when no photos exist."""
        album_photos = []
        result = pick_album_thumbnail(album_photos)
        assert result == ""

    def test_pick_thumbnail_first_photo(self):
        """Test that first photo's thumbnail is selected."""
        mock_photo1 = Mock()
        mock_photo1.thumb = "/path/to/thumb1.jpg"
        mock_photo2 = Mock()
        mock_photo2.thumb = "/path/to/thumb2.jpg"
        album_photos = [mock_photo1, mock_photo2]

        result = pick_album_thumbnail(album_photos)
        assert result == "/path/to/thumb1.jpg"

    def test_pick_album_thumbnail_none_thumb(self):
        """Test picking thumbnail when first photo has no thumb."""
        mock_photo = Mock()
        mock_photo.thumb = None
        album_photos = [mock_photo]

        result = pick_album_thumbnail(album_photos)
        assert result is None
