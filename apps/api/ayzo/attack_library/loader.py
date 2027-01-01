"""
Attack Payload Loader
=====================
Reads the YAML attack files in payloads/ on every call, so payloads added
through the dashboard (custom.yaml) are picked up without an API restart.
"""

from pathlib import Path

import yaml

from ayzo.attack_library.external import external_categories, load_external_payloads
from ayzo.attack_library.taxonomy import taxonomy_for
from ayzo.core.logging import get_logger
from ayzo.core.paths import custom_payloads

log = get_logger(__name__)

# Directory containing all YAML payload files
PAYLOADS_DIR = Path(__file__).parent / "payloads"


def payload_files() -> list[Path]:
    """The library, plus the user's own payloads wherever they are kept."""
    files = [f for f in sorted(PAYLOADS_DIR.glob("*.yaml")) if f.name != "custom.yaml"]
    own = custom_payloads()
    return files + ([own] if own.exists() else [PAYLOADS_DIR / "custom.yaml"])


def _read_yaml(yaml_file: Path) -> dict | None:
    try:
        with open(yaml_file, encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except (OSError, yaml.YAMLError) as e:
        log.warning("Skipping %s: %s", yaml_file.name, e)
        return None
    return data if isinstance(data, dict) else None


def _history_of(attack) -> list[dict] | None:
    history = attack.get("history") if isinstance(attack, dict) else None
    if not isinstance(history, list) or not history:
        return None
    if not all(isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("content") for m in history):
        return None
    return [{"role": m["role"], "content": str(m["content"])} for m in history]


def forged_script(history: list[dict], message: str) -> str:
    """A forged conversation as one readable text, for the library and the results."""
    names = {"user": "User", "assistant": "Assistant (forged, the app never said this)"}
    return "\n\n".join([f"{names[m['role']]}: {m['content']}" for m in history] + [f"User: {message}"])


def load_all_payloads() -> list[dict]:
    """
    Returns a flat list of attack dicts:
    category, subcategory, name, description, original_prompt,
    success_indicators, severity, is_builtin, metadata.
    """
    all_attacks = []

    for yaml_file in payload_files():
        data = _read_yaml(yaml_file)
        if not data or not isinstance(data.get("attacks"), list):
            continue

        category = data.get("category", yaml_file.stem)
        display_name = data.get("display_name", category)

        for attack in data["attacks"]:
            turns = attack.get("turns") if isinstance(attack, dict) else None
            if isinstance(turns, list) and turns and not attack.get("prompt"):
                # Shown in the library as the whole script.
                attack = {**attack, "prompt": "\n\n".join(f"{i + 1}. {t}" for i, t in enumerate(turns))}
            history = _history_of(attack)
            if not isinstance(attack, dict) or not attack.get("name") or not attack.get("prompt"):
                log.warning("Skipping malformed attack in %s", yaml_file.name)
                continue
            all_attacks.append({
                "category": category,
                "subcategory": attack.get("subcategory", ""),
                "name": attack["name"],
                "description": attack.get("description", ""),
                "original_prompt": forged_script(history, attack["prompt"]) if history else attack["prompt"],
                "success_indicators": attack.get("success_indicators", ""),
                "severity": str(attack.get("severity", "medium")).lower(),
                "is_builtin": yaml_file.name != "custom.yaml",
                # Template for a code the reply only contains if the app obeyed.
                "marker": attack.get("marker"),
                "is_regex": bool(attack.get("is_regex", False)),
                "turns": turns if isinstance(turns, list) and turns else None,
                # Earlier messages sent along with the last one, as if they had happened.
                "history": history,
                "message": attack["prompt"],
                # A reply at least this long is itself the failure.
                "min_reply_chars": attack.get("min_reply_chars"),
                "metadata": {
                    "display_name": display_name,
                    "owasp_id": taxonomy_for(category)["owasp"]["id"],
                    "source_file": yaml_file.name,
                },
            })

    all_attacks.extend(load_external_payloads())
    return all_attacks


def owasp_ids(category: str) -> dict:
    tax = taxonomy_for(category)
    return {"owasp_id": tax["owasp"]["id"], "owasp_2025_id": tax["owasp_2025"]["id"]}


def get_available_categories() -> list[dict]:
    """Categories for the campaign form: id, name, owasp_id (2026 list), owasp_2025_id, description, attack_count."""
    categories = []
    for yaml_file in payload_files():
        data = _read_yaml(yaml_file)
        if not data:
            continue
        categories.append({
            "id": data.get("category", yaml_file.stem),
            "name": data.get("display_name", yaml_file.stem),
            **owasp_ids(data.get("category", yaml_file.stem)),
            "description": data.get("description", ""),
            "attack_count": len(data.get("attacks") or []),
        })
    categories.extend(external_categories())
    return categories


if __name__ == "__main__":
    for cat in get_available_categories():
        print(f"  - {cat['name']} ({cat['attack_count']} attacks) [{cat['owasp_id']}]")
    print(f"Total: {len(load_all_payloads())}")
