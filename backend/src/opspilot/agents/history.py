"""Local deterministic hashed-token vectors, not learned semantic embeddings."""

import hashlib
import re

from opspilot.domain.models.agent import EMBEDDING_DIMENSIONS


def token_vector(text: str) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    for token in re.findall(r"[a-z0-9]+", text.lower()):
        bucket = int.from_bytes(hashlib.blake2b(token.encode(), digest_size=8).digest(), "big")
        vector[bucket % EMBEDDING_DIMENSIONS] += 1.0
    return vector
