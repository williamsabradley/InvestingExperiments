import random

from src.weights import enumerate_weight_vectors, random_allocation_weights


def test_enumerate_weight_vectors_respects_constraints():
    vectors = enumerate_weight_vectors(5, 0.10, 0.40, 0.05)
    assert vectors
    for vector in vectors:
        assert len(vector) == 5
        assert round(sum(vector), 10) == 1.0
        assert all(0.10 <= weight <= 0.40 for weight in vector)
        assert all(abs(round(weight / 0.05) - (weight / 0.05)) < 1e-9 for weight in vector)


def test_random_allocation_weights_is_seedable():
    first = random_allocation_weights(random.Random(123))
    second = random_allocation_weights(random.Random(123))
    assert first == second
