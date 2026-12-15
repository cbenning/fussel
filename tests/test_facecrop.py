"""
Tests for fussel.generator.facecrop module.
"""

import pytest

from fussel.generator.facecrop import (
    calculate_face_crop_dimensions,
    increase_h,
    increase_size,
    increase_w,
)


class TestIncreaseW:
    """Tests for increase_w function."""

    def test_increase_width_basic(self):
        """Test basic width increase."""
        left, top, right, bottom = 10, 10, 20, 30
        w, h = 100, 100
        target_ratio = 1.0

        result = increase_w(left, top, right, bottom, w, h, target_ratio)
        assert result[0] < left  # Left should decrease
        assert result[2] > right  # Right should increase
        assert result[1] == top  # Top unchanged
        assert result[3] == bottom  # Bottom unchanged

    def test_no_increase_when_ratio_met(self):
        """Test no increase when target ratio is already met."""
        left, top, right, bottom = 10, 10, 30, 20
        w, h = 100, 100
        target_ratio = 0.5  # Current ratio is already higher

        result = increase_w(left, top, right, bottom, w, h, target_ratio)
        assert result == (left, top, right, bottom)


class TestIncreaseH:
    """Tests for increase_h function."""

    def test_increase_height_basic(self):
        """Test basic height increase."""
        left, top, right, bottom = 10, 10, 20, 20
        w, h = 100, 100
        target_ratio = 0.5  # Need to decrease ratio (increase height)

        result = increase_h(left, top, right, bottom, w, h, target_ratio)
        assert result[1] < top  # Top should decrease
        assert result[3] > bottom  # Bottom should increase
        assert result[0] == left  # Left unchanged
        assert result[2] == right  # Right unchanged

    def test_increase_h_calculates_height_correctly(self):
        """Regression test: increase_h should recalculate f_h (not overwrite f_w) in loop.

        Bug: Original code had 'f_w = f_b - f_t' which overwrote width with height,
        causing ratio to increase instead of decrease, making loop exit condition never
        trigger properly. This caused excessive height expansion.
        """
        left, top, right, bottom = 10, 10, 20, 30  # width=10, height=20, ratio=0.5
        w, h = 100, 100
        target_ratio = 0.3  # Need to decrease ratio (increase height)

        result = increase_h(left, top, right, bottom, w, h, target_ratio)
        # Height should increase (top decreases, bottom increases)
        assert result[1] < top  # Top decreased
        assert result[3] > bottom  # Bottom increased
        # Width should remain unchanged
        assert result[0] == left
        assert result[2] == right

        # Verify the ratio actually decreased (not increased like the bug would cause)
        final_width = result[2] - result[0]
        final_height = result[3] - result[1]
        final_ratio = (final_width + 1) / (final_height + 1)
        assert final_ratio < 0.55, "Ratio should decrease, not increase"


class TestIncreaseSize:
    """Tests for increase_size function."""

    def test_increase_size_basic(self):
        """Test basic size increase in all directions."""
        left, top, right, bottom = 40, 40, 60, 60
        w, h = 100, 100
        target_ratio = 1.5

        result = increase_size(left, top, right, bottom, w, h, target_ratio)
        assert result[0] < left  # Left decreased
        assert result[1] < top  # Top decreased
        assert result[2] > right  # Right increased
        assert result[3] > bottom  # Bottom increased


class TestCalculateFaceCropDimensions:
    """Tests for calculate_face_crop_dimensions function."""

    def test_basic_face_crop(self):
        """Test basic face crop calculation."""
        input_size = (1000, 1000)
        face_size = (0.2, 0.2)  # 20% of image
        face_position = (0.5, 0.5)  # Center

        result = calculate_face_crop_dimensions(input_size, face_size, face_position)
        left, top, right, bottom = result

        assert left >= 0
        assert top >= 0
        assert right <= input_size[0]
        assert bottom <= input_size[1]
        assert right > left
        assert bottom > top

    def test_face_near_edge(self):
        """Test face crop when face is near image edge."""
        input_size = (1000, 1000)
        face_size = (0.1, 0.1)
        face_position = (0.1, 0.1)  # Near top-left corner

        result = calculate_face_crop_dimensions(input_size, face_size, face_position)
        left, top, right, bottom = result

        assert left >= 0
        assert top >= 0
        assert right <= input_size[0]
        assert bottom <= input_size[1]

    def test_face_crop_very_small_face(self):
        """Test face crop with very small face region."""
        input_size = (1000, 1000)
        face_size = (0.05, 0.05)  # Very small face
        face_position = (0.5, 0.5)

        result = calculate_face_crop_dimensions(input_size, face_size, face_position)
        left, top, right, bottom = result

        # Should still produce valid coordinates
        assert right > left
        assert bottom > top

    def test_face_crop_at_corner(self):
        """Test face crop when face is at image corner."""
        input_size = (1000, 1000)
        face_size = (0.1, 0.1)
        face_position = (0.0, 0.0)  # Top-left corner

        result = calculate_face_crop_dimensions(input_size, face_size, face_position)
        left, top, right, bottom = result

        # Should handle edge case gracefully
        assert left >= 0
        assert top >= 0

    def test_face_crop_ratio_calculation_correct(self):
        """Regression test: face crop should calculate ratio with correct operator precedence."""
        input_size = (1000, 1000)
        face_size = (0.2, 0.3)  # Taller than wide (height > width)
        face_position = (0.5, 0.5)  # Center

        result = calculate_face_crop_dimensions(input_size, face_size, face_position)
        left, top, right, bottom = result

        # Since face is taller than wide, ratio should be < 4/3, so should expand horizontally
        # Verify valid coordinates
        assert right > left
        assert bottom > top
        assert left >= 0
        assert top >= 0
        assert right <= input_size[0]
        assert bottom <= input_size[1]

        # Verify the ratio calculation works correctly
        calculated_ratio = (right - left + 1) / (bottom - top + 1)
        # Should be close to target ratio (4/3) after expansion
        assert 0.8 < calculated_ratio < 2.0  # Reasonable range after processing


class TestTinyFaceCrop:
    @pytest.mark.parametrize("face_size", [("0.001", "0.001"), ("0.002", "0.0005"), ("0.0001", "0.05")])
    def test_tiny_face_gives_a_face_shaped_crop(self, face_size):
        # A face box under a few pixels used to produce a full-width strip 1 px high
        left, top, right, bottom = calculate_face_crop_dimensions((1000, 1000), face_size, ("0.5", "0.5"))

        width, height = right - left, bottom - top
        assert width >= 16 and height >= 16
        assert 0.5 <= width / height <= 2
        assert left <= 500 <= right and top <= 500 <= bottom
