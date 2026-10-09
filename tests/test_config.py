"""Configuration structure and preservation of model request parameters."""

import json

import pytest
from pydantic import ValidationError

from gcn_circular_parser.config import Configuration


def test_loads_configuration_fixture(configuration_json):
    """Saved configurations load without losing request parameters."""
    configuration = Configuration.model_validate_json(configuration_json)

    assert configuration.model_dump(mode="json") == {"claims": None, **json.loads(configuration_json)}


def test_loads_configuration_file(configuration_json, tmp_path):
    """File loading returns a validated configuration."""
    path = tmp_path / "config.json"
    path.write_bytes(configuration_json)

    configuration = Configuration.load(path)

    assert configuration.model_dump(mode="json") == {"claims": None, **json.loads(configuration_json)}


@pytest.fixture
def configuration():
    return {
        "connection": {"base_url": "https://llm.example/v1"},
        "lines": [{"model": "line-model"}],
        "quantities": [{"model": "quantity-model"}],
        "claims": [{"model": "claim-model"}],
    }


@pytest.mark.parametrize(
    "attempts",
    [
        pytest.param([{"model": "primary"}], id="single-attempt"),
        pytest.param(
            [
                {
                    "model": "primary",
                    "max_output_tokens": 8192,
                    "reasoning": {"effort": "low"},
                    "text": {"verbosity": "low"},
                },
                {"model": "fallback", "max_output_tokens": 16384, "reasoning": {"effort": "medium"}},
            ],
            id="independent-fallback",
        ),
        pytest.param(
            [
                {
                    "model": "primary",
                    "provider": {"order": ["example"]},
                    "experimental": {"enabled": True, "weight": 0.5, "optional": None},
                },
                {"model": "fallback"},
                {"model": "last-resort"},
            ],
            id="extensions-and-multiple-fallbacks",
        ),
    ],
)
@pytest.mark.parametrize("stage", ["lines", "quantities", "claims"])
def test_preserves_complete_ordered_attempts(configuration, stage, attempts):
    """JSON loading preserves order and values without merging or defaults."""
    configuration[stage] = attempts

    loaded = Configuration.model_validate_json(json.dumps(configuration))

    assert loaded.model_dump(mode="json") == configuration


def test_requires_connection(configuration):
    del configuration["connection"]

    with pytest.raises(ValidationError) as caught:
        Configuration.model_validate_json(json.dumps(configuration))

    assert caught.value.errors()[0]["loc"] == ("connection",)
    assert caught.value.errors()[0]["type"] == "missing"


@pytest.mark.parametrize("stage", ["lines", "quantities", "claims"])
@pytest.mark.parametrize("omitted", [True, False], ids=["omitted", "null"])
def test_unconfigured_stages_are_optional(configuration, stage, omitted):
    if omitted:
        del configuration[stage]
    else:
        configuration[stage] = None

    loaded = Configuration.model_validate_json(json.dumps(configuration))

    assert getattr(loaded, stage) is None
    assert loaded.model_dump(mode="json")[stage] is None


@pytest.mark.parametrize(
    "connection, location, error_type",
    [
        pytest.param({}, ("connection", "base_url"), "missing", id="missing-url"),
        pytest.param({"base_url": ""}, ("connection", "base_url"), "url_parsing", id="empty-url"),
        pytest.param({"base_url": "not a URL"}, ("connection", "base_url"), "url_parsing", id="invalid-url"),
        pytest.param(
            {"base_url": "ftp://llm.example/v1"}, ("connection", "base_url"), "url_scheme", id="unsupported-scheme"
        ),
        pytest.param(
            {"base_url": "https://llm.example/v1", "unexpected": True},
            ("connection", "unexpected"),
            "extra_forbidden",
            id="unknown-connection-field",
        ),
    ],
)
def test_rejects_invalid_connections(configuration, connection, location, error_type):
    configuration["connection"] = connection

    with pytest.raises(ValidationError) as caught:
        Configuration.model_validate_json(json.dumps(configuration))

    assert caught.value.errors()[0]["loc"] == location
    assert caught.value.errors()[0]["type"] == error_type


@pytest.mark.parametrize(
    "attempts, error_type",
    [
        pytest.param([], "too_short", id="empty-list"),
        pytest.param({"model": "primary"}, "list_type", id="object-instead-of-list"),
        pytest.param(["primary"], "dict_type", id="string-instead-of-request"),
        pytest.param([{}], "value_error", id="t-model"),
        pytest.param([{"model": ""}], "value_error", id="empty-model"),
        pytest.param([{"model": "  "}], "value_error", id="blank-model"),
        pytest.param([{"model": None}], "value_error", id="null-model"),
        pytest.param([{"model": 123}], "value_error", id="numeric-model"),
        pytest.param([{"model": False}], "value_error", id="boolean-model"),
        pytest.param([{"model": "primary"}, {}], "value_error", id="invalid-fallback"),
    ],
)
@pytest.mark.parametrize("stage", ["lines", "quantities", "claims"])
def test_rejects_invalid_stage_attempts(configuration, stage, attempts, error_type):
    configuration[stage] = attempts

    with pytest.raises(ValidationError) as caught:
        Configuration.model_validate_json(json.dumps(configuration))

    assert caught.value.errors()[0]["loc"][0] == stage
    assert caught.value.errors()[0]["type"] == error_type


@pytest.mark.parametrize("field", ["line", "profiles", "stages"])
def test_rejects_unknown_configuration_fields(configuration, field):
    configuration[field] = {}

    with pytest.raises(ValidationError) as caught:
        Configuration.model_validate_json(json.dumps(configuration))

    assert caught.value.errors()[0]["loc"] == (field,)
    assert caught.value.errors()[0]["type"] == "extra_forbidden"
