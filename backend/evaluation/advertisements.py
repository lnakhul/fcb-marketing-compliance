"""Discover and normalize evaluation advertisements without using answer-key data."""

import re
from dataclasses import dataclass, replace
from pathlib import Path

from app.domain.models import MarketingChannel
from app.review.advertisement import (
    MAX_ADVERTISEMENT_LENGTH,
    Advertisement,
    AdvertisementInputError,
    normalize_advertisement,
    parse_front_matter,
)

_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,99}$")


class AdvertisementDiscoveryError(ValueError):
    """The input set cannot be uniquely identified."""


@dataclass(frozen=True)
class AdvertisementFile:
    ad_id: str
    original_text: str | None
    metadata: dict[str, object]
    body: str | None
    error: str | None = None


def discover_advertisements(directory: Path) -> dict[str, AdvertisementFile]:
    """Identify Markdown inputs; bad individual files are reported as failures."""
    if not directory.is_dir():
        raise AdvertisementDiscoveryError("Advertisement directory is missing.")
    paths = sorted(directory.glob("*.md"))
    if not paths:
        raise AdvertisementDiscoveryError("No Markdown advertisements were found.")
    advertisements: dict[str, AdvertisementFile] = {}
    for path in paths:
        if not _SAFE_ID.fullmatch(path.stem):
            raise AdvertisementDiscoveryError("An advertisement filename is not a safe identifier.")
        try:
            original = path.read_bytes().decode("utf-8")
            if len(original) > MAX_ADVERTISEMENT_LENGTH:
                raise AdvertisementInputError("Advertisement exceeds the size limit.")
            metadata, body = parse_front_matter(original)
            ad_id = metadata.get("ad_id")
            if not isinstance(ad_id, str) or not _SAFE_ID.fullmatch(ad_id):
                raise AdvertisementInputError("Missing or invalid advertisement ID.")
            advertisement = AdvertisementFile(ad_id, original, metadata, body)
        except (OSError, UnicodeError, AdvertisementInputError) as error:
            advertisement = AdvertisementFile(path.stem, None, {}, None, str(error))
        if advertisement.ad_id in advertisements:
            raise AdvertisementDiscoveryError("Duplicate advertisement IDs were found.")
        advertisements[advertisement.ad_id] = advertisement
    return advertisements


def _channel_from_description(description: str) -> MarketingChannel:
    """Map descriptive fixture channels without using ad IDs or ad content."""
    text = description.casefold().replace("-", " ")
    patterns = {
        MarketingChannel.EMAIL: r"\b(e[\s-]?mail)\b",
        MarketingChannel.SOCIAL: r"\bsocial\b",
        MarketingChannel.WEB: r"\b(web|website)\b",
        MarketingChannel.PRINT: r"\b(print|printed|flyer|brochure|newspaper)\b",
        MarketingChannel.RADIO: r"\b(radio|audio)\b",
        MarketingChannel.MAILER: r"\b(mail|mailer|postcard)\b",
    }
    matches = [channel for channel, pattern in patterns.items() if re.search(pattern, text)]
    if len(matches) != 1:
        raise AdvertisementInputError("Unsupported or ambiguous advertisement channel.")
    return matches[0]


def normalize_evaluation_advertisement(source: AdvertisementFile) -> Advertisement:
    """Normalize fixture metadata and keep identifiers out of the model input."""
    if source.error is not None or source.original_text is None or source.body is None:
        raise AdvertisementInputError(source.error or "Advertisement could not be loaded.")
    channel = source.metadata.get("channel")
    product = source.metadata.get("product")
    if (
        not isinstance(channel, str)
        or not isinstance(product, str)
        or not channel.strip()
        or not product.strip()
        or len(channel) > 500
        or len(product) > 500
    ):
        raise AdvertisementInputError("Valid channel and product metadata are required.")
    normalized = normalize_advertisement(
        source.body,
        title="Marketing advertisement",
        channel=_channel_from_description(channel).value,
        product_type=product,
        parse_metadata=False,
    )
    return replace(
        normalized,
        original_text=source.original_text,
        channel_description=channel,
        product_description=product,
    )
