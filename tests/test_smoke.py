"""Smoke tests against the live NASA GCN archive."""

from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

from tgcn import Circular
from tgcn.circulars import GCN_CIRCULARS_URL
from tgcn.circulars import GCN_DOWNLOAD_TIMEOUT

pytestmark = pytest.mark.smoke


def _assert_numbered_url_returns_404(circular_id: int, version: int) -> None:
    """Check that NASA has no archived record at the numbered URL."""
    url = f"{GCN_CIRCULARS_URL}/{circular_id}/{version}.json"
    with pytest.raises(HTTPError) as caught:
        with urlopen(url, timeout=GCN_DOWNLOAD_TIMEOUT):
            pass
    with caught.value as response:
        assert response.code == 404


def test_unedited_circular_has_an_implicit_first_version():
    """GCN 123 serves its unnumbered original as the first revision."""
    latest = Circular.from_web(123)
    original = Circular.from_web(123, version=1)

    assert original.circularId == latest.circularId == 123
    assert "version" not in latest.extras
    assert "version" not in original.extras
    assert original.body == latest.body
    _assert_numbered_url_returns_404(123, 1)


def test_current_correction_is_served_at_the_unnumbered_url():
    """The current revision of edited GCN 46336 has no numbered URL."""
    latest = Circular.from_web(46336)
    version = latest.extras["version"]
    assert type(version) is int and version >= 2

    current = Circular.from_web(46336, version=version)

    assert current.circularId == latest.circularId == 46336
    assert current.extras["version"] == version
    assert current.body == latest.body
    _assert_numbered_url_returns_404(46336, version)


def test_first_correction_archives_the_original_as_version_one():
    """The archived original of GCN 46336 retains its earlier GRB name."""
    original = Circular.from_web(46336, version=1)

    assert original.circularId == 46336
    assert original.extras["version"] == 1
    assert original.subject.startswith("GRB 261122A:")
