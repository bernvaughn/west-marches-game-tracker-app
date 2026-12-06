"""Tests for the seed_coin_range helper."""

import pytest
from django.core.exceptions import ValidationError

from items.seed_coin_range import COIN_RANGE_KEYS, coin_range_fields


class TestCoinRangeFields:
    """Tests for the coin_range_fields function."""

    def test_no_keys_returns_empty(self):
        """Spec with no coin range keys returns empty dict."""
        result = coin_range_fields({})
        assert result == {}

    def test_all_three_keys(self):
        """Spec with all three keys returns all three."""
        spec = {
            "coins_min_cp": 500,
            "coins_max_cp": 5000,
            "coins_round_cp": 500,
        }
        result = coin_range_fields(spec)
        assert result == spec

    def test_min_and_max_without_step(self):
        """Spec with min and max but no step returns both."""
        spec = {
            "coins_min_cp": 500,
            "coins_max_cp": 5000,
        }
        result = coin_range_fields(spec)
        assert result == spec

    def test_min_and_step_no_max_raises(self):
        """Spec with min and step but no max raises ValidationError on max."""
        spec = {
            "coins_min_cp": 500,
            "coins_round_cp": 500,
        }
        with pytest.raises(ValidationError) as exc:
            coin_range_fields(spec)
        assert "coins_max_cp" in exc.value.message_dict

    def test_max_and_step_no_min_raises(self):
        """Spec with max and step but no min raises ValidationError on min."""
        spec = {
            "coins_max_cp": 5000,
            "coins_round_cp": 500,
        }
        with pytest.raises(ValidationError) as exc:
            coin_range_fields(spec)
        assert "coins_min_cp" in exc.value.message_dict

    def test_min_above_max_raises(self):
        """Spec with min > max raises ValidationError on max."""
        spec = {
            "coins_min_cp": 5000,
            "coins_max_cp": 500,
        }
        with pytest.raises(ValidationError) as exc:
            coin_range_fields(spec)
        assert "coins_max_cp" in exc.value.message_dict

    def test_step_with_no_range_raises(self):
        """Spec with step but no min/max raises ValidationError on round."""
        spec = {
            "coins_round_cp": 500,
        }
        with pytest.raises(ValidationError) as exc:
            coin_range_fields(spec)
        assert "coins_round_cp" in exc.value.message_dict

    def test_step_lt_1_raises(self):
        """Spec with step < 1 raises ValidationError on round."""
        spec = {
            "coins_min_cp": 500,
            "coins_max_cp": 5000,
            "coins_round_cp": 0,
        }
        with pytest.raises(ValidationError) as exc:
            coin_range_fields(spec)
        assert "coins_round_cp" in exc.value.message_dict

    def test_no_multiple_of_step_in_range_raises(self):
        """Spec with step that has no multiple in [min, max] raises on round."""
        spec = {
            "coins_min_cp": 1000,
            "coins_max_cp": 1500,
            "coins_round_cp": 2000,
        }
        with pytest.raises(ValidationError) as exc:
            coin_range_fields(spec)
        assert "coins_round_cp" in exc.value.message_dict

    def test_min_not_multiple_of_step_allowed(self):
        """Spec with min not a multiple of step is allowed (first candidate is ceil)."""
        spec = {
            "coins_min_cp": 600,
            "coins_max_cp": 5000,
            "coins_round_cp": 500,
        }
        result = coin_range_fields(spec)
        assert result == spec


class TestCOIN_RANGE_KEYS:
    """Test that the constant is correct."""

    def test_keys_tuple(self):
        assert COIN_RANGE_KEYS == ("coins_min_cp", "coins_max_cp", "coins_round_cp")
