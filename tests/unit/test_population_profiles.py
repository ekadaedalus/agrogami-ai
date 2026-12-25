"""Trait profiles: the default reproduces the original generator; 'stressed' changes trait distributions only."""
import numpy as np
from agrogami.synthetic import population as P
from agrogami.synthetic.pipeline import _profile_section, identity


def original_draw(rng):  # verbatim copy of the pre-profile draw_traits
    return P.Traits(monthly_income=float(np.clip(rng.lognormal(np.log(65000), 0.45), 20000, 220000)),
                    stability=float(rng.beta(6, 3)), margin=float(np.clip(rng.normal(0.12, 0.09), -0.2, 0.4)),
                    discipline=float(rng.beta(8, 1.5)), activity=float(rng.uniform(0.8, 2.4)),
                    second_wallet=bool(rng.random() < 0.35), hidden_shock=bool(rng.random() < 0.10),
                    hidden_burden=float(rng.normal(0, 1)))


def test_default_profile_draws_identical_traits():
    for index in range(200):
        assert P.draw_traits(P.rng_for(P.DEFAULT_SEED, index, 0)) == original_draw(P.rng_for(P.DEFAULT_SEED, index, 0))
        assert P.draw_traits(P.rng_for(7, index, 0), "default") == original_draw(P.rng_for(7, index, 0))


def test_default_identity_and_card_unchanged_and_profile_named_otherwise():
    assert identity(P.DEFAULT_SEED, 2000).dataset_id == "SYNTHETIC-agrogami-population-synthetic-population-v1-seed20261016-n2000"
    assert identity(5, 2000, "stressed").dataset_id == "SYNTHETIC-agrogami-population-synthetic-population-v1-stressed-seed5-n2000"
    assert _profile_section({"default_rate": 0.1}) == ""


def test_stressed_profile_shifts_only_the_specified_trait_distributions():
    default, stressed = P.PROFILES["default"], P.PROFILES["stressed"]
    assert set(default) == set(stressed)
    assert stressed["income_median"] < default["income_median"] and stressed["income_sigma"] > default["income_sigma"]
    mean = lambda a, b: a / (a + b)
    assert mean(stressed["stability_a"], stressed["stability_b"]) < mean(default["stability_a"], default["stability_b"])
    assert mean(stressed["discipline_a"], stressed["discipline_b"]) < mean(default["discipline_a"], default["discipline_b"])
    assert stressed["hidden_shock_probability"] > default["hidden_shock_probability"]
    # Same random-stream layout: the margin/activity/wallet/burden draws are untouched by the profile.
    a = P.draw_traits(P.rng_for(3, 0, 0), "default")
    b = P.draw_traits(P.rng_for(3, 0, 0), "stressed")
    assert (a.margin, a.activity, a.second_wallet, a.hidden_burden) == (b.margin, b.activity, b.second_wallet, b.hidden_burden)
    # The label rule does not depend on the profile: identical traits give an identical probability.
    assert P.default_probability(b) == P.default_probability(P.Traits(**vars(b)))
