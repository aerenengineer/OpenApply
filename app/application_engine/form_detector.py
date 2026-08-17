"""Detects form fields on a live application page and figures out each
field's human-readable label, so field_mapper can classify it."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

_LABEL_JS = """
el => {
    if (el.closest('label')) return el.closest('label').innerText;
    const container = el.closest('div, li, fieldset, section');
    if (container) {
        const labelEl = container.querySelector('label, legend');
        if (labelEl) return labelEl.innerText;
    }
    return '';
}
"""

# For radio/checkbox GROUPS, the group's question text is the fieldset's
# <legend> (if present) - NOT the individual option's own wrapping <label>
# (e.g. "Yes"/"No"), which _LABEL_JS would otherwise return first.
_GROUP_LABEL_JS = """
el => {
    const fs = el.closest('fieldset');
    if (fs) {
        const legend = fs.querySelector('legend');
        if (legend && legend.innerText.trim()) return legend.innerText;
    }
    return '';
}
"""


@dataclass
class DetectedField:
    element_type: str  # text, email, tel, textarea, select, file, radio, checkbox
    label: str
    locator: Any  # playwright Locator, live for the current page/session only
    options: list[str] = field(default_factory=list)
    option_locators: dict[str, Any] = field(default_factory=dict)  # radio only: option text -> locator
    required: bool = False


def _find_group_label(locator) -> str:
    try:
        text = locator.evaluate(_GROUP_LABEL_JS)
        return text.strip() if text else ""
    except Exception:
        return ""


def _find_label(page, locator) -> str:
    aria = locator.get_attribute("aria-label")
    if aria and aria.strip():
        return aria.strip()

    el_id = locator.get_attribute("id")
    if el_id:
        label_locator = page.locator(f"label[for='{el_id}']")
        try:
            if label_locator.count() > 0:
                text = label_locator.first.inner_text().strip()
                if text:
                    return text
        except Exception:
            pass

    placeholder = locator.get_attribute("placeholder")
    if placeholder and placeholder.strip():
        return placeholder.strip()

    try:
        text = locator.evaluate(_LABEL_JS)
        if text and text.strip():
            return text.strip()
    except Exception:
        pass

    return ""


def detect_fields(page) -> list[DetectedField]:
    """Enumerate input/textarea/select elements on the page with best-effort
    labels. Best-effort: real-world ATS forms vary enormously, so some
    fields may come back with an empty label - field_mapper/screening will
    correctly report those as UNKNOWN_QUESTION rather than guessing."""
    fields: list[DetectedField] = []

    text_inputs = page.locator(
        "input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=checkbox])"
        ":not([type=radio]):not([type=file])"
    )
    for i in range(text_inputs.count()):
        el = text_inputs.nth(i)
        input_type = el.get_attribute("type") or "text"
        label = _find_label(page, el)
        required = el.get_attribute("required") is not None or el.get_attribute("aria-required") == "true"
        fields.append(DetectedField(element_type=input_type, label=label, locator=el, required=required))

    file_inputs = page.locator("input[type=file]")
    for i in range(file_inputs.count()):
        el = file_inputs.nth(i)
        label = _find_label(page, el)
        fields.append(DetectedField(element_type="file", label=label, locator=el))

    textareas = page.locator("textarea")
    for i in range(textareas.count()):
        el = textareas.nth(i)
        label = _find_label(page, el)
        required = el.get_attribute("required") is not None
        fields.append(DetectedField(element_type="textarea", label=label, locator=el, required=required))

    selects = page.locator("select")
    for i in range(selects.count()):
        el = selects.nth(i)
        label = _find_label(page, el)
        try:
            options = el.locator("option").all_inner_texts()
        except Exception:
            options = []
        fields.append(DetectedField(element_type="select", label=label, locator=el, options=options))

    checkboxes = page.locator("input[type=checkbox]")
    for i in range(checkboxes.count()):
        el = checkboxes.nth(i)
        label = _find_label(page, el)
        fields.append(DetectedField(element_type="checkbox", label=label, locator=el))

    # Radio groups: the group's overall question label comes from the FIRST
    # radio's surrounding fieldset/container; each individual option's own
    # label/value is kept in option_locators so a specific option can be
    # clicked later (rather than only ever clicking the first one found).
    radio_groups: dict[str, DetectedField] = {}
    radios = page.locator("input[type=radio]")
    for i in range(radios.count()):
        el = radios.nth(i)
        name = el.get_attribute("name") or f"radio_{i}"
        if name not in radio_groups:
            group_label = _find_group_label(el) or _find_label(page, el)
            radio_groups[name] = DetectedField(element_type="radio", label=group_label, locator=el)
        opt_label = (el.get_attribute("value") or _find_label(page, el) or "").strip()
        if opt_label:
            radio_groups[name].options.append(opt_label)
            radio_groups[name].option_locators[opt_label] = el
    fields.extend(radio_groups.values())

    return fields
