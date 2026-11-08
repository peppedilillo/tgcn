"""Opt-in end-to-end annotation review using temporary files."""

import json
import re
import socket
from threading import Thread
import time

from _review_samples import annotation
from _review_samples import raw_magnitude
from _review_samples import store
from _reported_samples import radio_flux
import pytest

pytestmark = pytest.mark.browser


@pytest.fixture
def review_page(store, tmp_path):
    try:
        from playwright.sync_api import sync_playwright
        from gcn_circular_tools.benchmarks._review.api import create_app
        import uvicorn
    except ImportError:
        pytest.fail("Install the tools group to run browser tests.")

    snapshot = store.load_snapshot()
    records = list(snapshot.records.values())
    records[1]["quantities"] = None
    store.labels_path.write_text("\n".join(json.dumps(record) for record in records) + "\n")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(create_app(store, origin), log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started:
                if not thread.is_alive() or time.monotonic() >= deadline:
                    pytest.fail("Reviewer server did not start.")
                time.sleep(0.01)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                try:
                    page = browser.new_page(viewport={"width": 1500, "height": 1000})
                    page.goto(origin + "/?circular=1")
                    yield page
                    page.screenshot(path=str(tmp_path / "review.png"), full_page=True)
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=10)


def test_edit_validate_save_reload_and_repair_null_label(review_page, store):
    from playwright.sync_api import expect

    page = review_page
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    expect(page.locator("#dataset")).to_have_count(0)
    expect(page.locator("#circular-id")).to_have_value("1")
    expect(page.locator("#message")).to_be_hidden()
    expect(page.locator("#source-subject")).to_have_text("GRB <test>: photometry")
    expect(page.locator("#source-subject > *")).to_have_count(0)
    expect(page.locator("#source-metadata dd")).to_have_text(
        [
            "1",
            "GRB test",
            "2026-01-01 00:00:00 UTC",
            "A submitter <observer@example.org>",
            "Randomized",
        ]
    )
    expect(page.locator("#circulars option:checked")).to_have_text("1")
    expect(page.locator('#circulars option[value="2"]')).to_have_text("2 · empty")
    expect(page.locator("#source mark").first).to_be_visible()
    expect(page.locator(".quantity-type").first).to_have_text("magnitude")
    expect(page.locator(".quantity-type").first).to_have_attribute("data-color", "blue")
    expect(page.locator(".quantity-type").first).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".row").first).to_have_class(re.compile(r"\bselected\b"))
    card_box = page.locator(".row").first.bounding_box()
    header_box = page.locator(".quantity-type").first.bounding_box()
    assert header_box["x"] == pytest.approx(card_box["x"], abs=0.5)
    assert header_box["x"] + header_box["width"] == pytest.approx(card_box["x"] + card_box["width"], abs=0.5)
    expect(page.locator(".match-state").first).to_have_text("Exact match")
    expect(page.locator(".quantity-actions")).to_have_count(0)
    expect(page.locator(".quantity-values summary").first).to_have_text("Reported values")
    expect(page.locator(".card-differences").first).to_contain_text("No differences.")
    expect(page.locator("#field-diff")).to_have_count(0)
    expect(page.get_by_role("button", name="L", exact=True)).to_have_attribute("aria-pressed", "true")
    expect(page.get_by_role("button", name="P", exact=True)).to_have_attribute("aria-pressed", "false")
    collapse = page.get_by_role("button", name="Collapse magnitude card")
    expect(collapse).to_have_attribute("aria-expanded", "true")
    expect(collapse.locator("svg")).to_have_count(1)
    expect(collapse).to_have_class(re.compile(r"\bquantity-header-button\b"))
    expect(page.get_by_role("button", name="L", exact=True)).to_have_class(re.compile(r"\bquantity-header-button\b"))
    collapse.click()
    expect(page.locator(".row").first).to_have_class(re.compile(r"\bcollapsed\b"))
    expect(page.locator(".row").first.locator(".quantity-heading")).to_be_visible()
    expect(page.locator(".row").first.locator(".match-summary")).to_be_hidden()
    expand = page.get_by_role("button", name="Expand magnitude card")
    expect(expand).to_have_attribute("aria-expanded", "false")
    expand.click()
    expect(page.locator(".row").first).not_to_have_class(re.compile(r"\bcollapsed\b"))
    page.get_by_role("button", name="P", exact=True).click()
    expect(page.get_by_role("button", name="P", exact=True)).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="L", exact=True).click()
    expect(page.get_by_role("button", name="L", exact=True)).to_have_attribute("aria-pressed", "true")

    bad = raw_magnitude()
    bad["value"]["text"] = "invalid number"
    page.locator("#editor").fill(json.dumps(bad))
    page.locator("#validate").click()
    expect(page.locator("#message")).to_contain_text("Validation failed")
    expect(page.locator("#save")).to_be_disabled()
    expect(page.locator(".match-state").first).to_have_text("Failed label normalization")
    expect(page.locator(".card-diagnostics").first).to_be_visible()

    page.locator("#editor").fill(json.dumps(raw_magnitude("r")))
    page.locator("#validate").click()
    expect(page.locator("#save")).to_be_enabled()
    expect(page.locator("#changes")).to_contain_text("band")
    expect(page.locator(".match-state").first).to_have_text("Central-value match")
    expect(page.locator(".difference-indicator").first).to_have_text("Reported fields differ")
    view = page.get_by_role("group", name="Comparison view")
    reported = view.get_by_role("button", name="Reported", exact=True)
    normalized = view.get_by_role("button", name="Normalized", exact=True)
    expect(reported).to_have_attribute("aria-pressed", "true")
    normalized.click()
    expect(normalized).to_have_attribute("aria-pressed", "true")
    expect(reported).to_have_attribute("aria-pressed", "false")
    expect(page.locator(".quantity-values summary").first).to_have_text("Normalized values")
    expect(page.locator(".difference-indicator").first).to_have_text("Normalized fields differ")
    reported.focus()
    reported.press("Space")
    expect(reported).to_have_attribute("aria-pressed", "true")
    expect(normalized).to_have_attribute("aria-pressed", "false")
    expect(page.locator(".quantity-values summary").first).to_have_text("Reported values")
    expect(page.locator(".difference-indicator").first).to_have_text("Reported fields differ")

    def check_reload_during_save(route):
        expect(page.locator("#reload")).to_be_disabled()
        route.continue_()

    page.route("**/api/circulars/*/save", check_reload_during_save, times=1)
    page.locator("#save").click()
    expect(page.locator("#message")).to_contain_text("saved and reloaded")
    expect(page.locator("#reload")).to_be_enabled()
    assert store.load_snapshot().records[1]["quantities"][0]["band"] == "r"
    page.locator("#reload").click()
    expect(page.locator("#message")).to_be_hidden()
    assert json.loads(page.locator("#editor").input_value())["band"] == "r"

    page.locator("#circular-id").fill("2")
    page.locator("#lookup button").click()
    expect(page.locator("#circular-id")).to_have_value("2")
    expect(page.locator("#source-subject")).to_have_text("Subject unavailable")
    expect(page.locator("#source-metadata dd")).to_have_text(["2", "—", "—", "—", "—"])
    page.locator("#validate").click()
    expect(page.locator("#save")).to_be_enabled()
    page.locator("#save").click()
    expect(page.locator("#message")).to_contain_text("saved and reloaded")
    assert store.load_snapshot().records[2]["quantities"] == []
    assert errors == []


def test_copy_source_segments_from_selected_side(review_page, store):
    from playwright.sync_api import expect

    label = annotation()
    label["segments"][0]["kind"] = "authors"
    label["segments"].append({"id": 1, "value": "Second segment.", "kind": "other"})
    label["segments"].append({"id": 2, "value": "key | value\none | two", "kind": "table"})
    prediction = annotation()
    prediction["segments"][0]["value"] = "Prediction source."
    records = list(store.load_snapshot().records.values())
    records[0] = label
    records[1]["segments"] = None
    store.labels_path.write_text("\n".join(json.dumps(record) for record in records) + "\n")
    store.predictions[1] = prediction

    page = review_page
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.reload()
    copy = page.get_by_role("button", name="Copy source to clipboard")
    expect(copy).to_be_enabled()
    copy.click()
    assert page.evaluate("navigator.clipboard.readText()") == (
        "[A00] Magnitude 20.1 in g and r; repeated 20.1.\n\n" "[S01] Second segment.\n\n" "[T02] key | value\none | two"
    )
    expect(page.locator("#source .segment-id")).to_have_text(["[A00]", "[S01]", "[T02]"])
    page.evaluate("""() => {
      const range = document.createRange();
      range.selectNodeContents(document.getElementById('source'));
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
    }""")
    page.keyboard.press("ControlOrMeta+C")
    assert page.evaluate("navigator.clipboard.readText()") == (
        "[A00] Magnitude 20.1 in g and r; repeated 20.1.\n" "[S01] Second segment.\n" "[T02] key | value\none | two"
    )
    page.evaluate("""() => {
      const range = document.createRange();
      range.selectNodeContents(document.querySelectorAll('#source .segment')[1]);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
    }""")
    page.keyboard.press("ControlOrMeta+C")
    assert page.evaluate("navigator.clipboard.readText()") == "[S01] Second segment."

    page.get_by_role("button", name="P", exact=True).click()
    copy.click()
    assert page.evaluate("navigator.clipboard.readText()") == "[S00] Prediction source."

    page.locator("#circular-id").fill("2")
    page.locator("#lookup button").click()
    expect(copy).to_be_disabled()


def test_radio_card_uses_its_bright_blue_color(review_page, store):
    from playwright.sync_api import expect

    record = annotation([radio_flux().model_dump(mode="json")])
    record["segments"][0]["value"] = "59"
    records = list(store.load_snapshot().records.values())
    records[0] = record
    store.labels_path.write_text("\n".join(json.dumps(item) for item in records) + "\n")
    store.predictions[1] = record

    review_page.reload()

    heading = review_page.locator(".quantity-type").first
    expect(heading).to_have_text("radio flux")
    expect(heading).to_have_attribute("data-color", "bright_blue")
    assert heading.evaluate("element => getComputedStyle(element).backgroundColor") == "rgb(35, 61, 99)"
    assert heading.evaluate("element => getComputedStyle(element).color") == "rgb(184, 216, 255)"
