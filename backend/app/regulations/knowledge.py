"""Load and validate the supplied regulatory corpus and citation allow-lists."""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from types import MappingProxyType
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class RegulatoryKnowledgeError(ValueError):
    """The configured regulatory sources are missing or invalid."""


class TaxonomyIssue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    code: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]+$")]
    regulation: Annotated[str, Field(min_length=1)]
    description: Annotated[str, Field(min_length=1)]

    @field_validator("regulation", "description")
    @classmethod
    def require_meaningful_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Text must not be blank.")
        return value


class IssueTaxonomy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    version: Annotated[str, Field(min_length=1)]
    issue_codes: Annotated[tuple[TaxonomyIssue, ...], Field(min_length=1)]

    @field_validator("version")
    @classmethod
    def require_version(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Taxonomy version must not be blank.")
        return value

    @field_validator("issue_codes")
    @classmethod
    def require_unique_codes(cls, issues: tuple[TaxonomyIssue, ...]) -> tuple[TaxonomyIssue, ...]:
        if len({issue.code for issue in issues}) != len(issues):
            raise ValueError("Taxonomy codes must be unique.")
        return issues


@dataclass(frozen=True)
class RegulatoryKnowledge:
    reference_text: str
    reference_hash: str
    taxonomy_text: str
    taxonomy_hash: str
    taxonomy: IssueTaxonomy
    citations_by_code: Mapping[str, frozenset[str]]


_AUTHORITY = re.compile(r"12 CFR|(?:12|15|42) U\.S\.C\.")
_CITATION_PART = re.compile(r"\d+[a-z]?(?:\.\d+)?(?:\([a-z0-9]+\))*|(?:\([a-z0-9]+\))+")


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise RegulatoryKnowledgeError("The taxonomy contains duplicate JSON keys.")
        result[key] = value
    return result


def _reference_supports(reference: str, authority: str, part: str) -> bool:
    """Allow a taxonomy subsection where the summary explicitly covers its parent."""
    if authority == "12 CFR":
        section = part.split("(", 1)[0]
        authority_pattern = rf"{re.escape(authority)}\s+{re.escape(section)}(?!\w)(?!\.\d)"
        if not re.search(authority_pattern, reference):
            return False
        relevant_reference = reference
    else:
        relevant_reference = "\n".join(line for line in reference.splitlines() if authority in line)
    candidate = part
    while True:
        if re.search(rf"(?<![\w.]){re.escape(candidate)}(?!\w)(?!\.\d)", relevant_reference):
            return True
        shortened = re.sub(r"\([a-z0-9]+\)$", "", candidate)
        if shortened == candidate or "(" not in shortened:
            return False
        candidate = shortened


def _citations_for_issue(issue: TaxonomyIssue, reference: str) -> frozenset[str]:
    original = issue.regulation
    supported: set[str] = set()
    components: list[tuple[str, str]] = []
    matches = list(_AUTHORITY.finditer(original))
    for index, match in enumerate(matches):
        authority = match.group()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(original)
        segment = original[match.end() : end]
        if re.search(r"\bPart\s+328\b", segment):
            subpart = re.search(r"\bSubpart\s+([A-Z])\b", segment)
            if (
                subpart
                and re.search(rf"{re.escape(authority)}\s+Part\s+328\b", reference)
                and re.search(rf"\bSubpart\s+{subpart.group(1)}\b", reference)
            ):
                components.append((authority, f"Part 328, Subpart {subpart.group(1)}"))
            continue
        previous_section = ""
        for token in _CITATION_PART.findall(segment):
            if token.startswith("("):
                if not previous_section:
                    continue
                token = previous_section + token
            else:
                previous_section = token.split("(", 1)[0]
            components.append((authority, token))

    supported_components = [
        f"{authority} {part}"
        for authority, part in components
        if part.startswith("Part ") or _reference_supports(reference, authority, part)
    ]
    supported.update(supported_components)
    if components and len(supported_components) == len(components):
        supported.add(original)
    # Named authorities have no CFR/USC tokens and must appear verbatim in the reference.
    if not matches and original in reference:
        supported.add(original)
    return frozenset(supported)


def load_regulatory_knowledge(directory: Path) -> RegulatoryKnowledge:
    """Load authoritative files and fail on missing, malformed, or ungrounded sources."""
    try:
        reference_bytes = (directory / "reference.md").read_bytes()
        taxonomy_bytes = (directory / "issue_taxonomy.json").read_bytes()
        reference = reference_bytes.decode("utf-8")
        taxonomy_text = taxonomy_bytes.decode("utf-8")
        taxonomy = IssueTaxonomy.model_validate(
            json.loads(taxonomy_text, object_pairs_hook=_unique_json_object)
        )
    except (OSError, UnicodeError, json.JSONDecodeError, ValidationError) as error:
        raise RegulatoryKnowledgeError("Unable to load valid regulatory knowledge.") from error
    if not reference.strip() or not re.search(r"^##\s+", reference, re.MULTILINE):
        raise RegulatoryKnowledgeError("Regulatory reference is empty or malformed.")

    citations = {
        issue.code: _citations_for_issue(issue, reference) for issue in taxonomy.issue_codes
    }
    if any(not allowed for allowed in citations.values()):
        raise RegulatoryKnowledgeError(
            "A taxonomy issue has no citation supported by the reference."
        )
    return RegulatoryKnowledge(
        reference_text=reference,
        reference_hash=sha256(reference_bytes).hexdigest(),
        taxonomy_text=taxonomy_text,
        taxonomy_hash=sha256(taxonomy_bytes).hexdigest(),
        taxonomy=taxonomy,
        citations_by_code=MappingProxyType(citations),
    )
