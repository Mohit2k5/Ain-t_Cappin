from typing import Dict, List
from app.prompts.base import PromptVersion
from app.prompts.v1 import PROMPT_V1
from app.prompts.v2 import PROMPT_V2
from app.prompts.v3 import PROMPT_V3
from app.prompts.v4 import PROMPT_V4


PROMPT_REGISTRY: Dict[str, PromptVersion] = {
    "v1": PROMPT_V1,
    "v2": PROMPT_V2,
    "v3": PROMPT_V3,
    "v4": PROMPT_V4,
}


def get_prompt_version(version: str) -> PromptVersion:
    """Retrieves a registered prompt version by identifier, raising ValueError if unknown."""
    if not version or not isinstance(version, str):
        raise ValueError("Prompt version identifier must be a non-empty string.")
    normalized = version.strip().lower()
    if normalized not in PROMPT_REGISTRY:
        supported = ", ".join(sorted(PROMPT_REGISTRY.keys()))
        raise ValueError(f"Unsupported RAG prompt version '{version}'. Supported versions: {supported}")
    return PROMPT_REGISTRY[normalized]


def list_prompt_versions() -> List[str]:
    """Returns all registered prompt version identifiers."""
    return list(PROMPT_REGISTRY.keys())
