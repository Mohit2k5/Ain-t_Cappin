from dataclasses import dataclass
import hashlib


@dataclass(frozen=True)
class PromptVersion:
    """Immutable definition of a versioned RAG assessment prompt."""

    version: str
    system_prompt: str
    user_prompt_template: str
    purpose: str
    changes_description: str
    origin: str

    @property
    def prompt_hash(self) -> str:
        """Deterministic SHA-256 short hash of system + user template for reproducibility."""
        payload = f"{self.version}\n---\n{self.system_prompt}\n---\n{self.user_prompt_template}"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def format_user_prompt(self, claim: str, formatted_context: str) -> str:
        """Formats the user prompt template with claim and retrieved context."""
        return self.user_prompt_template.format(
            claim=claim,
            formatted_context=formatted_context,
        )
