"""
Tests for process_photo_job and _init_worker functions.
"""

from unittest.mock import Mock, patch

import pytest

from fussel.generator.generate import _init_worker
from fussel.generator.photo import Photo, PhotoProcessingFailure, process_photo_job


class TestProcessPhoto:
    """Tests for process_photo_job wrapper function."""

    @patch("fussel.generator.photo.Photo.process_photo")
    def test_process_photo_success(self, mock_process_photo):
        """Test process_photo_job with successful processing."""
        mock_photo = Mock(spec=Photo)
        mock_process_photo.return_value = mock_photo

        result = process_photo_job(("/external", "/path/to/photo.jpg", "photo.jpg", "photo", "/output"))

        assert result == ("/path/to/photo.jpg", mock_photo, [])
        mock_process_photo.assert_called_once()

    @patch("fussel.generator.photo.Photo.process_photo")
    def test_process_photo_returns_face_jobs(self, mock_process_photo):
        """Face jobs queued by process_photo are returned with the result."""

        def fake_process(external_path, photo, filename, slug, output_path, face_jobs):
            face_jobs.append((photo, "/output/largest.jpg", output_path, external_path))
            return Mock(spec=Photo)

        mock_process_photo.side_effect = fake_process

        _, _, face_jobs = process_photo_job(("/external", "/path/to/photo.jpg", "photo.jpg", "photo", "/output"))

        assert face_jobs == [("/path/to/photo.jpg", "/output/largest.jpg", "/output", "/external")]

    @patch("fussel.generator.photo.Photo.process_photo")
    def test_process_photo_failure(self, mock_process_photo):
        """Test process_photo_job with PhotoProcessingFailure."""
        mock_process_photo.side_effect = PhotoProcessingFailure(message="Test error")

        result = process_photo_job(("/external", "/path/to/bad_photo.jpg", "bad_photo.jpg", "bad-photo", "/output"))

        assert result == ("/path/to/bad_photo.jpg", None, [])

    @patch("fussel.generator.photo.Photo.process_photo")
    def test_process_photo_unexpected_exception(self, mock_process_photo, capsys):
        """An unexpected error skips the photo instead of ending the whole build."""
        mock_process_photo.side_effect = OSError("cannot write mode RGBA as JPEG")

        result = process_photo_job(("/external", "/path/to/photo.jpg", "photo.jpg", "photo", "/output"))

        assert result == ("/path/to/photo.jpg", None, [])
        out = capsys.readouterr().out
        assert "OSError" in out and "cannot write mode RGBA as JPEG" in out

    @patch("fussel.generator.photo.Photo.process_photo")
    def test_process_photo_keyboard_interrupt_propagates(self, mock_process_photo):
        mock_process_photo.side_effect = KeyboardInterrupt

        with pytest.raises(KeyboardInterrupt):
            process_photo_job(("/external", "/path/to/photo.jpg", "photo.jpg", "photo", "/output"))


class TestInitWorker:
    """Tests for _init_worker function."""

    def test_init_worker_initializes_config(self):
        mock_yaml_config = Mock()

        with patch("fussel.generator.generate.Config") as mock_config_class:
            _init_worker(mock_yaml_config)

            mock_config_class.init.assert_called_once_with(mock_yaml_config)
