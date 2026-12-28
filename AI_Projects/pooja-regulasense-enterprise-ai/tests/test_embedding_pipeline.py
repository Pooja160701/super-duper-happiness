
import pytest

from regulasense.embeddings import (
    embedding_input_hash,
    validate_embedding,
)


def test_embedding_hash_is_deterministic():
    text = "Regulatory compliance evidence"
    assert embedding_input_hash(text) == embedding_input_hash(text)


def test_embedding_hash_changes_when_content_changes():
    assert embedding_input_hash("original") != embedding_input_hash("updated")


def test_embedding_hash_matches_provider_truncation():
    text = "a" * 12001
    assert embedding_input_hash(text) == embedding_input_hash(text[:12000])


def test_valid_embedding_is_accepted():
    vector = [0.1, 0.2, 0.3]
    assert validate_embedding(vector, 3) == vector


def test_wrong_dimensions_are_rejected():
    with pytest.raises(ValueError, match="dimension"):
        validate_embedding([0.1, 0.2], 3)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_values_are_rejected(value):
    with pytest.raises(ValueError, match="non-finite"):
        validate_embedding([0.1, value], 2)


def test_zero_vector_is_rejected():
    with pytest.raises(ValueError, match="zero"):
        validate_embedding([0.0, 0.0, 0.0], 3)


def test_integer_values_are_normalized_to_float():
    assert validate_embedding([1, 2, 3], 3) == [1.0, 2.0, 3.0]