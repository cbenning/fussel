"""
Tests for fussel.generator.imaging module.
"""

import os

import pytest
from PIL import Image

from fussel.generator.imaging import apply_watermark, calculate_new_size


class TestCalculateNewSize:
    """Tests for calculate_new_size function."""

    def test_no_scaling_needed(self):
        """Test that size is returned unchanged when input is smaller."""
        input_size = (400, 300)
        desired_size = (500, 500)
        result = calculate_new_size(input_size, desired_size)
        assert result == input_size

    def test_scaling_down(self):
        """Test scaling down a larger image."""
        input_size = (2000, 1500)
        desired_size = (1000, 1000)
        result = calculate_new_size(input_size, desired_size)
        assert result[0] == 1000
        assert result[1] == 750  # Maintains aspect ratio

    def test_exact_match(self):
        """Test when input size matches desired size."""
        input_size = (500, 500)
        desired_size = (500, 500)
        result = calculate_new_size(input_size, desired_size)
        assert result == input_size

    def test_wide_image(self):
        """Test scaling a wide image."""
        input_size = (3000, 1000)
        desired_size = (1500, 1500)
        result = calculate_new_size(input_size, desired_size)
        assert result[0] == 1500
        assert result[1] == 500

    def test_calculate_new_size_zero_width(self):
        """Test calculate_new_size with zero width (edge case)."""
        input_size = (0, 1000)
        desired_size = (500, 500)
        # Should handle gracefully - will return input_size since 0 <= 500
        result = calculate_new_size(input_size, desired_size)
        assert result == input_size

    def test_calculate_new_size_tall_image(self):
        """Test scaling a tall image."""
        input_size = (1000, 3000)
        desired_size = (500, 500)
        result = calculate_new_size(input_size, desired_size)
        assert result[0] == 500
        assert result[1] == 1500  # Maintains aspect ratio

    @pytest.mark.parametrize(
        "input_size, desired_width, expected",
        [
            # Dividing floats used to give one pixel too few in these cases
            ((6880, 15987), 769, (769, 1786)),
            ((929, 12774), 915, (915, 12581)),
            ((7098, 952), 3458, (3458, 463)),
            # 9335 * 768 / 14936 is exactly 480, which dividing floats gave as 479
            ((14936, 9335), 768, (768, 480)),
        ],
    )
    def test_width_is_exactly_the_one_asked_for(self, input_size, desired_width, expected):
        assert calculate_new_size(input_size, (desired_width, desired_width)) == expected

    def test_width_is_exact_for_many_sizes(self):
        for width in range(501, 6000, 7):
            for desired_width in (500, 768, 1500):
                new_width, _ = calculate_new_size((width, 3 * width // 2), (desired_width, desired_width))
                assert new_width == min(width, desired_width)


class TestApplyWatermark:
    """Tests for apply_watermark function."""

    def test_apply_watermark(self, temp_dir, mock_image_file):
        """Test watermark application."""
        watermark = Image.new("RGBA", (100, 50), color=(255, 255, 255, 128))
        watermark_ratio = 0.2

        # Copy the mock image to a new path for watermarking
        watermarked_path = os.path.join(temp_dir, "watermarked.jpg")
        import shutil

        shutil.copy(mock_image_file, watermarked_path)

        apply_watermark(watermarked_path, watermark, watermark_ratio)

        # Verify file was modified
        assert os.path.exists(watermarked_path)
        with Image.open(watermarked_path) as img:
            assert img.size == (100, 100)  # Original size maintained

    @pytest.mark.parametrize("mode", ["L", "CMYK", "RGB"])
    def test_jpeg_in_any_mode_is_watermarked(self, tmp_path, mode):
        # Greyscale and CMYK JPEGs used to be converted to RGBA, which JPEG cannot store
        path = tmp_path / f"{mode}.jpg"
        Image.new(mode, (200, 100)).save(path)
        watermark = Image.new("RGBA", (20, 10), (0, 255, 0, 255))

        apply_watermark(str(path), watermark, 0.5)

        with Image.open(path) as marked:
            assert marked.format == "JPEG"
            assert marked.size == (200, 100)
            r, g, b = marked.convert("RGB").getpixel((199, 99))
        assert g > 200 and r < 60 and b < 60

    @pytest.mark.parametrize("mode", ["P", "LA", "RGBA"])
    def test_png_in_any_mode_is_watermarked(self, tmp_path, mode):
        path = tmp_path / f"{mode}.png"
        Image.new(mode, (200, 100)).save(path)
        watermark = Image.new("RGBA", (20, 10), (0, 255, 0, 255))

        apply_watermark(str(path), watermark, 0.5)

        with Image.open(path) as marked:
            r, g, b = marked.convert("RGB").getpixel((199, 99))
        assert g > 200 and r < 60 and b < 60

    def test_watermark_without_alpha_is_applied(self, tmp_path):
        # A JPEG watermark has no alpha channel to use as a paste mask
        path = tmp_path / "photo.jpg"
        Image.new("RGB", (200, 100)).save(path)
        watermark = Image.new("RGB", (20, 10), (0, 255, 0))

        apply_watermark(str(path), watermark, 0.5)

        with Image.open(path) as marked:
            assert marked.getpixel((199, 99))[1] > 200

    @pytest.mark.parametrize("size", [(3, 3), (1, 50), (20, 1)])
    def test_too_small_for_a_watermark_is_left_unchanged(self, tmp_path, size):
        path = tmp_path / "tiny.png"
        Image.new("RGB", size, (10, 20, 30)).save(path)
        before = path.read_bytes()
        watermark = Image.new("RGBA", (100, 10), (0, 255, 0, 255))

        apply_watermark(str(path), watermark, 0.3)

        assert path.read_bytes() == before
