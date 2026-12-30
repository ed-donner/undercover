"""S3-backed memory primitives for the Week 3 labs.

The caller supplies authenticated clients and creates the resources separately.
"""

import hashlib
import json
import math
import re
from dataclasses import dataclass
from typing import Any, Literal

from botocore.exceptions import ClientError

ActorType = Literal["customer", "handler"]
MemoryKind = Literal["fact", "claim"]
_IDENTIFIER = re.compile(r"^[A-Za-z0-9._-]+$")
MAX_DIMENSION = 4096
MAX_RESULTS = 100


@dataclass(frozen=True)
class MemoryConfig:
    object_bucket: str
    vector_bucket: str
    customer_index: str
    handler_index: str
    embedding_endpoint: str
    embedding_dimension: int

    def __post_init__(self) -> None:
        if not all(
            (
                self.object_bucket,
                self.vector_bucket,
                self.customer_index,
                self.handler_index,
                self.embedding_endpoint,
            )
        ):
            raise ValueError("All S3 memory resource names are required.")
        if not 1 <= self.embedding_dimension <= MAX_DIMENSION:
            raise ValueError("The embedding dimension must be between 1 and 4096.")
        if self.customer_index == self.handler_index:
            raise ValueError("Customer and handler indexes must be separate.")


def _identifier(value: str) -> str:
    if not _IDENTIFIER.fullmatch(value) or value in {".", ".."}:
        raise ValueError(
            "Memory identifiers must contain only letters, digits, "
            "dot, underscore or hyphen."
        )
    return value


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class Week3Memory:
    """Keep exact memories in S3 and index searchable ones in S3 Vectors."""

    def __init__(
        self, config: MemoryConfig, s3: Any, vectors: Any, runtime: Any
    ) -> None:
        self.config = config
        self.s3 = s3
        self.vectors = vectors
        self.runtime = runtime

    def _index(self, actor_type: ActorType) -> str:
        if actor_type == "customer":
            return self.config.customer_index
        if actor_type == "handler":
            return self.config.handler_index
        raise ValueError("Unknown memory actor type.")

    def _object_key(
        self, actor_type: ActorType, actor_id: str, kind: MemoryKind, source_id: str
    ) -> str:
        self._index(actor_type)
        if kind not in {"fact", "claim"} or (
            actor_type == "handler" and kind == "claim"
        ):
            raise ValueError("Invalid memory kind for this actor.")
        return (
            f"{actor_type}s/{_identifier(actor_id)}/"
            f"{kind}/{_identifier(source_id)}.json"
        )

    def _read(self, key: str) -> tuple[dict[str, Any], str] | None:
        try:
            response = self.s3.get_object(Bucket=self.config.object_bucket, Key=key)
        except ClientError as error:
            if error.response["Error"]["Code"] in {"NoSuchKey", "404", "NotFound"}:
                return None
            raise
        record = json.loads(response["Body"].read())
        if not isinstance(record, dict):
            raise ValueError(f"Invalid memory object: {key}")
        return record, response["ETag"]

    def _embedding(self, text: str) -> list[float]:
        response = self.runtime.invoke_endpoint(
            EndpointName=self.config.embedding_endpoint,
            ContentType="application/json",
            Accept="application/json",
            Body=json.dumps({"inputs": text}).encode("utf-8"),
        )
        result = json.loads(response["Body"].read())
        if (
            not isinstance(result, list)
            or len(result) != 1
            or not isinstance(result[0], list)
        ):
            raise ValueError(
                "The embedding endpoint must return a single vector in a list."
            )
        values = result[0]
        if (
            len(values) != self.config.embedding_dimension
            or any(
                isinstance(v, bool)
                or not isinstance(v, int | float)
                or not math.isfinite(v)
                for v in values
            )
            or not any(values)
        ):
            raise ValueError("The embedding endpoint returned an invalid vector.")
        return [float(value) for value in values]

    def _put_index(self, record: dict[str, Any], key: str) -> None:
        actor_type: ActorType = record["actor_type"]
        vector_key = _digest(f"{key}:{record['version']}")
        self.vectors.put_vectors(
            vectorBucketName=self.config.vector_bucket,
            indexName=self._index(actor_type),
            vectors=[
                {
                    "key": vector_key,
                    "data": {"float32": self._embedding(record["text"])},
                    "metadata": {
                        "actor_type": actor_type,
                        "actor_id": record["actor_id"],
                        "kind": record["kind"],
                        "source_id": record["source_id"],
                        "object_key": key,
                        "version": record["version"],
                    },
                }
            ],
        )

    def save(
        self,
        actor_type: ActorType,
        actor_id: str,
        kind: MemoryKind,
        source_id: str,
        text: str,
    ) -> None:
        """Save a fact or claim summary; retry this call if indexing fails."""
        key = self._object_key(actor_type, actor_id, kind, source_id)
        if not text.strip():
            raise ValueError("Memory text must not be empty.")
        record = {
            "actor_type": actor_type,
            "actor_id": actor_id,
            "kind": kind,
            "source_id": source_id,
            "text": text,
            "version": _digest(text),
        }
        self.s3.put_object(
            Bucket=self.config.object_bucket,
            Key=key,
            Body=json.dumps(record).encode("utf-8"),
            ContentType="application/json",
        )
        self._put_index(record, key)

    def _result_text(
        self,
        metadata: dict[str, Any],
        actor_type: ActorType,
        actor_id: str,
        exclude_claim: str | None,
    ) -> str | None:
        if (
            metadata.get("actor_type") != actor_type
            or metadata.get("actor_id") != actor_id
        ):
            raise ValueError("Vector search returned a different actor's memory.")
        kind = metadata.get("kind")
        source_id = metadata.get("source_id")
        if kind not in {"fact", "claim"} or not isinstance(source_id, str):
            raise ValueError("Vector search returned invalid memory metadata.")
        if kind == "claim" and source_id == exclude_claim:
            return None
        key = self._object_key(actor_type, actor_id, kind, source_id)
        if metadata.get("object_key") != key:
            raise ValueError("Vector search returned an invalid object key.")
        result = self._read(key)
        if result is None:
            return None
        record, _ = result
        if any(
            record.get(name) != value
            for name, value in {
                "actor_type": actor_type,
                "actor_id": actor_id,
                "kind": kind,
                "source_id": source_id,
            }.items()
        ):
            raise ValueError("Memory object does not match the requested actor.")
        text = record.get("text")
        if not isinstance(text, str) or record.get("version") != _digest(text):
            raise ValueError("Memory object has an invalid version.")
        return text if record["version"] == metadata.get("version") else None

    def reindex(
        self, actor_type: ActorType, actor_id: str, kind: MemoryKind, source_id: str
    ) -> None:
        """Retry indexing one authoritative object without repeating claim work."""
        key = self._object_key(actor_type, actor_id, kind, source_id)
        result = self._read(key)
        if result is None:
            raise LookupError(f"Memory object does not exist: {key}")
        record, _ = result
        text = record.get("text")
        if (
            any(
                record.get(name) != value
                for name, value in {
                    "actor_type": actor_type,
                    "actor_id": actor_id,
                    "kind": kind,
                    "source_id": source_id,
                }.items()
            )
            or not isinstance(text, str)
            or record.get("version") != _digest(text)
        ):
            raise ValueError("Memory object does not match its identity or version.")
        self._put_index(record, key)

    def search(
        self,
        actor_type: ActorType,
        actor_id: str,
        query: str,
        *,
        exclude_claim: str | None = None,
        limit: int = 5,
    ) -> list[str]:
        """Search one actor's indexed memories, verifying each authoritative object."""
        _identifier(actor_id)
        if not query.strip() or not 1 <= limit <= MAX_RESULTS:
            raise ValueError("A query and a limit between 1 and 100 are required.")
        if exclude_claim is not None:
            _identifier(exclude_claim)
        results: list[str] = []
        token: str | None = None
        embedding = self._embedding(query)
        while len(results) < limit:
            request: dict[str, Any] = {
                "vectorBucketName": self.config.vector_bucket,
                "indexName": self._index(actor_type),
                "topK": MAX_RESULTS,
                "queryVector": {"float32": embedding},
                "filter": {
                    "$and": [{"actor_type": actor_type}, {"actor_id": actor_id}]
                },
                "returnMetadata": True,
            }
            if token:
                request["nextToken"] = token
            response = self.vectors.query_vectors(**request)
            for vector in response.get("vectors", []):
                text = self._result_text(
                    vector.get("metadata", {}), actor_type, actor_id, exclude_claim
                )
                if text is not None and text not in results:
                    results.append(text)
                    if len(results) == limit:
                        break
            token = response.get("nextToken")
            if not token:
                break
        return results

    def get_preferences(self, handler_id: str) -> tuple[dict[str, str], str] | None:
        """Read a handler's exact preferences and the ETag needed to update them."""
        key = f"handlers/{_identifier(handler_id)}/preferences.json"
        result = self._read(key)
        if result is None:
            return None
        record, etag = result
        if not all(
            isinstance(k, str) and isinstance(v, str) for k, v in record.items()
        ):
            raise ValueError("Handler preferences must be strings.")
        return record, etag

    def put_preferences(
        self, handler_id: str, preferences: dict[str, str], etag: str | None
    ) -> None:
        """Create or conditionally replace preferences without lost edits."""
        if not all(
            isinstance(k, str) and isinstance(v, str) for k, v in preferences.items()
        ):
            raise ValueError("Handler preferences must be strings.")
        request: dict[str, Any] = {
            "Bucket": self.config.object_bucket,
            "Key": f"handlers/{_identifier(handler_id)}/preferences.json",
            "Body": json.dumps(preferences).encode("utf-8"),
            "ContentType": "application/json",
        }
        request["IfMatch" if etag else "IfNoneMatch"] = etag or "*"
        self.s3.put_object(**request)
