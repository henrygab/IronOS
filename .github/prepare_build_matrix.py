#!/usr/bin/env python3
"""Validate and select firmware build variants for GitHub Actions."""

import json
import os
import sys
from pathlib import Path

try:
    import json5
except ImportError as error:
    raise SystemExit("The json5 Python package is required to read build_variants.jsonc.") from error


CONFIG_PATH = Path(__file__).resolve().with_name("build_variants.jsonc")
ALLOWED_FIELDS = {"model", "variant", "options"}
MULTI_LANG_MODELS = {"Pinecil", "Pinecilv2"}


class VariantConfigError(ValueError):
    """Raised when build variant configuration or selection is invalid."""


def _validate_identifier(value, description):
    if (
        not isinstance(value, str)
        or not value
        or value in {".", ".."}
        or not all(character.isalnum() or character in "._-" for character in value)
        or not any(character.isalnum() for character in value)
    ):
        raise VariantConfigError(
            f"{description} {value!r} is not a safe artifact identifier; "
            "use letters, numbers, dots, underscores, or hyphens."
        )


def parse_config(text):
    """Parse JSONC and return normalized model/variant/options entries."""
    try:
        raw_config = json5.loads(text, allow_duplicate_keys=False)
    except ValueError as error:
        raise VariantConfigError(f"Cannot parse build variant configuration: {error}") from error

    if not isinstance(raw_config, list):
        raise VariantConfigError("Build variant configuration must be a top-level array.")
    if not raw_config:
        raise VariantConfigError("Build variant configuration must contain at least one entry.")

    entries = []
    seen_variants = {}
    artifact_names = {}
    for index, raw_entry in enumerate(raw_config):
        location = f"Entry {index + 1}"
        if not isinstance(raw_entry, dict):
            raise VariantConfigError(f"{location} must be an object.")
        extra_fields = set(raw_entry) - ALLOWED_FIELDS
        if extra_fields:
            raise VariantConfigError(
                f"{location} has unsupported field(s): {', '.join(sorted(extra_fields))}."
            )

        model = raw_entry.get("model")
        if not isinstance(model, str) or not model.strip():
            raise VariantConfigError(f"{location} must have a nonempty string 'model'.")
        variant = raw_entry.get("variant", model)
        if not isinstance(variant, str) or not variant.strip():
            raise VariantConfigError(
                f"{location} 'variant' must be a nonempty string when provided."
            )

        options = raw_entry.get("options", [])
        if isinstance(options, str):
            options = [options]
        elif not isinstance(options, list):
            raise VariantConfigError(f"{location} 'options' must be a string or an array of strings.")
        if any(not isinstance(option, str) for option in options):
            raise VariantConfigError(f"{location} 'options' array must contain only strings.")

        _validate_identifier(model, f"{location} model")
        _validate_identifier(variant, f"{location} variant")

        folded_variant = variant.casefold()
        if folded_variant in seen_variants:
            raise VariantConfigError(
                f"{location} variant {variant!r} collides case-insensitively with "
                f"entry {seen_variants[folded_variant]}."
            )
        seen_variants[folded_variant] = index + 1

        names = [variant]
        if model in MULTI_LANG_MODELS:
            names.append(f"{variant}_multi-lang")
        for artifact_name in names:
            _validate_identifier(artifact_name, f"{location} artifact name")
            folded_name = artifact_name.casefold()
            if folded_name in artifact_names:
                raise VariantConfigError(
                    f"{location} artifact name {artifact_name!r} collides case-insensitively "
                    f"with entry {artifact_names[folded_name]}."
                )
            artifact_names[folded_name] = index + 1

        entries.append({"model": model, "variant": variant, "options": options})
    return entries


def select_variants(entries, requested_variant="", manual_required=False):
    """Return all entries or exactly the case-insensitive requested variant."""
    if not isinstance(manual_required, bool):
        raise VariantConfigError("Manual-required setting must be a boolean.")
    if not isinstance(requested_variant, str):
        raise VariantConfigError("Requested variant must be a string.")
    if not requested_variant.strip():
        if manual_required:
            raise VariantConfigError(
                "A variant is required for this run; provide a nonempty REQUESTED_VARIANT."
            )
        return entries

    folded_requested = requested_variant.casefold()
    matches = [entry for entry in entries if entry["variant"].casefold() == folded_requested]
    if not matches:
        available = ", ".join(entry["variant"] for entry in entries)
        raise VariantConfigError(
            f"Unknown variant {requested_variant!r}. Available variants: {available}."
        )
    return matches


def prepare_matrix(
    requested_variant="",
    manual_required=False,
    config_path=CONFIG_PATH,
):
    """Load, validate, and select entries from a config file."""
    try:
        config_text = Path(config_path).read_text(encoding="utf-8")
    except OSError as error:
        raise VariantConfigError(
            f"Cannot read build variant configuration at {config_path}: {error}"
        ) from error
    return select_variants(parse_config(config_text), requested_variant, manual_required)


def write_github_output(output_file, matrix):
    """Write normalized matrix JSON as a GitHub Actions output."""
    output_file.write("matrix=" + json.dumps(matrix, ensure_ascii=False, separators=(",", ":")) + "\n")


def _env_bool(name):
    value = os.environ.get(name)
    if value is None:
        raise VariantConfigError(f"Required environment variable {name} is not set.")
    normalized = value.casefold()
    if normalized in {"true", "1", "yes"}:
        return True
    if normalized in {"false", "0", "no"}:
        return False
    raise VariantConfigError(
        f"Environment variable {name} must be true or false (received {value!r})."
    )


def main():
    try:
        if "REQUESTED_VARIANT" not in os.environ:
            raise VariantConfigError("Required environment variable REQUESTED_VARIANT is not set.")
        requested_variant = os.environ["REQUESTED_VARIANT"]
        manual_required = _env_bool("MANUAL_REQUIRED")
        if "GITHUB_OUTPUT" not in os.environ:
            raise VariantConfigError("Required environment variable GITHUB_OUTPUT is not set.")
        matrix = prepare_matrix(requested_variant, manual_required)
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output_file:
            write_github_output(output_file, matrix)
    except VariantConfigError as error:
        print(f"build matrix error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
