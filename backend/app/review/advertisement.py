"""Normalize advertisement metadata without altering the evidence text."""

import re
from dataclasses import dataclass

import yaml

from app.domain.models import MarketingChannel, ProductType

MAX_ADVERTISEMENT_LENGTH = 100_000


class AdvertisementInputError(ValueError):
    """Advertisement content or metadata cannot be normalized."""


class _UniqueKeyLoader(yaml.SafeLoader):
    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[object, object]:
        self.flatten_mapping(node)
        keys: set[object] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            try:
                if key in keys:
                    raise AdvertisementInputError("Duplicate YAML front matter key.")
                keys.add(key)
            except TypeError as error:
                raise AdvertisementInputError("Invalid YAML front matter key.") from error
        return super().construct_mapping(node, deep=deep)


@dataclass(frozen=True)
class Advertisement:
    title: str
    channel: MarketingChannel
    product_type: ProductType
    original_text: str
    content: str
    channel_description: str | None = None
    product_description: str | None = None


def _normalize_channel(value: str) -> MarketingChannel:
    text = re.sub(r"[\s_-]+", " ", value.strip().casefold())
    aliases = (
        (r"^(email|e mail)\b", MarketingChannel.EMAIL),
        (r"^social\b", MarketingChannel.SOCIAL),
        (r"^(web|website)\b", MarketingChannel.WEB),
        (r"^(print|flyer)\b", MarketingChannel.PRINT),
        (r"^(radio|audio)\b", MarketingChannel.RADIO),
        (r"^(mailer|mail|direct mail|postcard)\b", MarketingChannel.MAILER),
    )
    for pattern, channel in aliases:
        if re.search(pattern, text):
            return channel
    raise AdvertisementInputError("Unsupported marketing channel.")


def _normalize_product(value: str) -> ProductType:
    text = re.sub(r"[\s_-]+", " ", value.strip().casefold())
    aliases = (
        (r"^deposit\b", ProductType.DEPOSIT),
        (r"^loan\b", ProductType.LOAN),
        (r"^mortgage\b", ProductType.MORTGAGE),
        (r"^credit card\b", ProductType.CREDIT_CARD),
        (r"^investment\b", ProductType.INVESTMENT),
        (r"^general\b", ProductType.GENERAL),
    )
    for pattern, product in aliases:
        if re.search(pattern, text):
            return product
    raise AdvertisementInputError("Unsupported product type.")


def parse_front_matter(original: str) -> tuple[dict[str, object], str]:
    """Split optional YAML metadata from the unmodified advertisement body."""
    lines = original.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, original
    first_content = next(
        (line.strip() for line in lines[1:] if line.strip() and not line.lstrip().startswith("#")),
        "",
    )
    # A leading Markdown thematic break is also written as three dashes.
    if not re.match(r"""^(?:[\w.-]+|"[^"]+"|'[^']+'):(?:\s|$)|^\{""", first_content):
        return {}, original
    for index in range(1, len(lines)):
        if lines[index].strip() in {"---", "..."}:
            try:
                parsed: object = yaml.load("".join(lines[1:index]), Loader=_UniqueKeyLoader)
            except (yaml.YAMLError, RecursionError) as error:
                raise AdvertisementInputError("Malformed YAML front matter.") from error
            if not isinstance(parsed, dict) or not all(isinstance(key, str) for key in parsed):
                raise AdvertisementInputError("Front matter must be a mapping with string keys.")
            return parsed, "".join(lines[index + 1 :])
    raise AdvertisementInputError("Unterminated YAML front matter.")


def normalize_advertisement(
    original_text: str,
    *,
    title: str | None = None,
    channel: str | None = None,
    product_type: str | None = None,
    parse_metadata: bool = True,
) -> Advertisement:
    """Parse optional front matter; reject conflicting or unsupported metadata."""
    if not original_text.strip() or len(original_text) > MAX_ADVERTISEMENT_LENGTH:
        raise AdvertisementInputError("Advertisement text is empty or exceeds the size limit.")
    metadata, content = parse_front_matter(original_text) if parse_metadata else ({}, original_text)
    if not content.strip():
        raise AdvertisementInputError("Advertisement body is empty.")

    def metadata_value(key: str) -> str | None:
        value = metadata.get(key)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise AdvertisementInputError(f"Front matter {key} must be a nonempty string.")
        return value

    source_title = metadata_value("title")
    source_channel = metadata_value("channel")
    source_product = metadata_value("product")
    resolved_title = title if title is not None else source_title
    if not resolved_title or not resolved_title.strip() or len(resolved_title) > 200:
        raise AdvertisementInputError("A nonempty title of at most 200 characters is required.")
    if source_title is not None and title is not None and source_title.strip() != title.strip():
        raise AdvertisementInputError("Title conflicts with front matter.")
    if channel is None and source_channel is None:
        raise AdvertisementInputError("A marketing channel is required.")
    if product_type is None and source_product is None:
        raise AdvertisementInputError("A product type is required.")
    resolved_channel = _normalize_channel(channel if channel is not None else source_channel or "")
    resolved_product = _normalize_product(
        product_type if product_type is not None else source_product or ""
    )
    if source_channel and _normalize_channel(source_channel) != resolved_channel:
        raise AdvertisementInputError("Channel conflicts with front matter.")
    if source_product and _normalize_product(source_product) != resolved_product:
        raise AdvertisementInputError("Product type conflicts with front matter.")
    return Advertisement(
        title=resolved_title.strip(),
        channel=resolved_channel,
        product_type=resolved_product,
        original_text=original_text,
        content=content,
        channel_description=source_channel or channel,
        product_description=source_product or product_type,
    )
