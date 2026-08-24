from enum import StrEnum

from pydantic import AwareDatetime


def _format_datetime(value: AwareDatetime) -> str:
    """Return VALUE in the display format used by reports."""
    return value.strftime("%Y-%m-%d %H:%M:%S UTC")


def _format_number(value: float) -> str:
    """Return VALUE rounded to three decimal places without trailing zeroes."""
    formatted = f"{value:.3f}".rstrip("0").rstrip(".")
    return "0" if formatted == "-0" else formatted


def _format_measurement(value: float, error_plus: float | None, error_minus: float | None) -> str:
    """Return a measurement with its optional uncertainty."""
    if error_plus is None:
        return _format_number(value)
    if error_plus == error_minus:
        return f"{_format_number(value)} ± {_format_number(error_plus)}"
    return f"{_format_number(value)} +{_format_number(error_plus)}/-{_format_number(error_minus)}"


def _format_scientific_measurement(value: float, error_plus: float | None, error_minus: float | None) -> str:
    """Return a measurement in scientific notation with optional uncertainty."""
    if error_plus is None:
        return _format_scientific_number(value)
    if error_plus == error_minus:
        return f"{_format_scientific_number(value)} ± {_format_scientific_number(error_plus)}"
    return (
        f"{_format_scientific_number(value)} +{_format_scientific_number(error_plus)}"
        f"/-{_format_scientific_number(error_minus)}"
    )


def _format_scientific_number(value: float) -> str:
    """Return VALUE with up to three decimal places in its scientific mantissa."""
    mantissa, exponent = f"{value:.3e}".split("e")
    mantissa = mantissa.rstrip("0").rstrip(".")
    return f"{mantissa}e{int(exponent)}"


def _format_duration(value: float) -> str:
    """Return a duration in the most readable seconds or milliseconds unit."""
    if value < 1:
        return f"{_format_number(value * 1000)} ms"
    return f"{_format_number(value)} s"


def _format_confidence_level(value: float | None) -> str:
    """Return VALUE as a human-readable confidence level."""
    if value is None:
        return ""
    return f"{_format_number(value * 100)}% confidence"


def _format_coordinates(ra: float, dec: float) -> str:
    """Return sky coordinates in degrees."""
    return f"RA {_format_number(ra)}°, Dec {_format_number(dec)}°"


def _format_classification(value: StrEnum) -> str:
    """Return a classification value in title case."""
    return str(value).replace("_", " ").title().replace("X Ray", "X-ray").replace("Grb", "GRB")
