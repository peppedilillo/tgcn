from enum import StrEnum

from pydantic import AwareDatetime


def _format_datetime(value: AwareDatetime) -> str:
    """Return VALUE in the display format used by quantities."""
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
