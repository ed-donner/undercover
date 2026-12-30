"""Provision, inspect and tear down Day 3's S3 customer memory.

The memory is ordinary S3 for the text, an S3 Vectors index for search and a
SageMaker endpoint for embeddings. Only resources this module created are
recorded in the state file, and only those are ever deleted.
"""

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from botocore.exceptions import ClientError

from agent.memory import SETTINGS, CustomerMemory, MemoryConfig

INDEX = "undercover-customer-memory"
MODEL = "undercover-memory-model"
CONFIG = "undercover-memory-serverless-config"
ENDPOINT = "undercover-memory-endpoint"
ROLE = "undercover-memory-sagemaker-role"
ROLE_POLICY = "undercover-memory-inference"
MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
TEI_REGISTRIES = {
    "ap-northeast-1": "354813040037",
    "ap-northeast-2": "366743142698",
    "ap-south-1": "720646828776",
    "ap-southeast-1": "121021644041",
    "ap-southeast-2": "783357654285",
    "ca-central-1": "341280168497",
    "eu-central-1": "492215442770",
    "eu-north-1": "662702820516",
    "eu-west-1": "141502667606",
    "eu-west-2": "764974769150",
    "eu-west-3": "659782779980",
    "sa-east-1": "737474898029",
    "us-east-1": "683313688378",
    "us-east-2": "257758044811",
    "us-west-1": "746614075791",
    "us-west-2": "246618743249",
}
DIMENSION = 384
LABS = Path(__file__).resolve().parents[2] / "labs"
CUSTOMER_STATE_FILE = LABS / ".week3day3_memory.json"
COPILOT_STATE_FILE = LABS / ".week3day5_copilot_memory.json"
STATE_FILE = CUSTOMER_STATE_FILE


@dataclass(frozen=True)
class EndpointResources:
    """Names for one lab-owned SageMaker embedding endpoint and its role."""

    model: str
    config: str
    endpoint: str
    role: str
    role_policy: str


CUSTOMER_ENDPOINTS = EndpointResources(MODEL, CONFIG, ENDPOINT, ROLE, ROLE_POLICY)
COPILOT_ENDPOINTS = EndpointResources(
    model="undercover-copilot-memory-model",
    config="undercover-copilot-memory-serverless-config",
    endpoint="undercover-copilot-memory-endpoint",
    role="undercover-copilot-memory-sagemaker-role",
    role_policy="undercover-copilot-memory-inference",
)


@dataclass(frozen=True)
class EndpointBuild:
    """Inputs for one serverless embedding endpoint."""

    role_arn: str
    image_uri: str
    revision: str
    resources: EndpointResources = CUSTOMER_ENDPOINTS
    wait: bool = True


@dataclass(frozen=True)
class LabEndpointSettings:
    """Region and model settings for a lab-owned endpoint."""

    region: str
    image_uri: str
    revision: str
    resources: EndpointResources


def _code(error: ClientError) -> str:
    return error.response.get("Error", {}).get("Code", "")


def _exists(call: Any, **request: Any) -> bool:  # noqa: ANN401
    """True when the describe/head call succeeds, False when it is not found."""
    try:
        call(**request)
    except ClientError as error:
        if _code(error) in {
            "404",
            "NoSuchBucket",
            "NotFoundException",
            "NotFound",
            "ValidationException",
            "ResourceNotFound",
            "NoSuchEntity",
        }:
            return False
        raise
    return True


def load_state(path: Path | None = None) -> dict[str, Any]:
    """What an earlier run created and which .env values it replaced."""
    path = path or STATE_FILE
    return json.loads(path.read_text()) if path.exists() else {"created": [], "env": {}}


def save_state(state: dict[str, Any], path: Path | None = None) -> None:
    path = path or STATE_FILE
    path.write_text(json.dumps(state, indent=2))


def names(account: str, region: str) -> tuple[str, str]:
    """Default object and vector bucket names, unique to the account and region."""
    return (
        f"undercover-memory-{account}-{region}",
        f"undercover-vectors-{account}-{region}",
    )


def provision_storage(
    clients: dict[str, Any], config: MemoryConfig, region: str, state: dict[str, Any]
) -> None:
    """Create the two buckets and the index when they don't exist, recording what is ours."""
    s3, vectors = clients["s3"], clients["s3vectors"]
    created: list[str] = state["created"]
    if not _exists(s3.head_bucket, Bucket=config.object_bucket):
        request: dict[str, Any] = {"Bucket": config.object_bucket}
        if region != "us-east-1":
            request["CreateBucketConfiguration"] = {"LocationConstraint": region}
        s3.create_bucket(**request)
        s3.put_public_access_block(
            Bucket=config.object_bucket,
            PublicAccessBlockConfiguration={
                "BlockPublicAcls": True,
                "IgnorePublicAcls": True,
                "BlockPublicPolicy": True,
                "RestrictPublicBuckets": True,
            },
        )
        created.append("bucket")
        save_state(state)
    if not _exists(vectors.get_vector_bucket, vectorBucketName=config.vector_bucket):
        vectors.create_vector_bucket(vectorBucketName=config.vector_bucket)
        created.append("vector_bucket")
        save_state(state)
    if not _exists(
        vectors.get_index, vectorBucketName=config.vector_bucket, indexName=config.index
    ):
        vectors.create_index(
            vectorBucketName=config.vector_bucket,
            indexName=config.index,
            dataType="float32",
            dimension=config.dimension,
            distanceMetric="cosine",
        )
        created.append("index")
        save_state(state)
    index = vectors.get_index(
        vectorBucketName=config.vector_bucket, indexName=config.index
    )["index"]
    if index["dimension"] != config.dimension or index["distanceMetric"] != "cosine":
        raise RuntimeError("The existing index is not a 384-dimension cosine index.")


def provision_endpoint(
    sagemaker: Any,  # noqa: ANN401
    state: dict[str, Any],
    build: EndpointBuild | None = None,
) -> str:
    """Reuse the named endpoint or create a serverless one the lab owns."""
    resources = build.resources if build else CUSTOMER_ENDPOINTS
    if _exists(sagemaker.describe_endpoint, EndpointName=resources.endpoint):
        return "existing"
    if build is None or not (
        build.role_arn and build.image_uri and build.revision
    ):
        raise RuntimeError(
            "Set the approved SageMaker role, region-specific TEI CPU image and "
            "pinned model revision before creating the endpoint."
        )
    created: list[str] = state["created"]
    if "model" not in created:
        sagemaker.create_model(
            ModelName=resources.model,
            ExecutionRoleArn=build.role_arn,
            PrimaryContainer={
                "Image": build.image_uri,
                "Environment": {
                    "HF_MODEL_ID": MODEL_ID,
                    "REVISION": build.revision,
                },
            },
        )
        created.append("model")
        save_state(state)
    if "endpoint_config" not in created:
        sagemaker.create_endpoint_config(
            EndpointConfigName=resources.config,
            ProductionVariants=[
                {
                    "VariantName": "default",
                    "ModelName": resources.model,
                    "ServerlessConfig": {"MemorySizeInMB": 3072, "MaxConcurrency": 2},
                }
            ],
        )
        created.append("endpoint_config")
        save_state(state)
    sagemaker.create_endpoint(
        EndpointName=resources.endpoint, EndpointConfigName=resources.config
    )
    created.append("endpoint")
    save_state(state)
    if build.wait:
        sagemaker.get_waiter("endpoint_in_service").wait(
            EndpointName=resources.endpoint,
            WaiterConfig={"Delay": 30, "MaxAttempts": 60},
        )
    return "created"


def provision_lab_endpoint(
    clients: dict[str, Any],
    state: dict[str, Any],
    region: str,
    image_uri: str = "",
    revision: str = MODEL_REVISION,
) -> str:
    """Create a lab-owned execution role and pooled-embedding endpoint."""
    return _provision_lab_endpoint(
        clients,
        state,
        LabEndpointSettings(region, image_uri, revision, CUSTOMER_ENDPOINTS),
    )


def provision_copilot_lab_endpoint(
    clients: dict[str, Any],
    state: dict[str, Any],
    region: str,
    image_uri: str = "",
    revision: str = MODEL_REVISION,
) -> str:
    """Create the isolated SageMaker endpoint for Copilot handler memory."""
    return _provision_lab_endpoint(
        clients,
        state,
        LabEndpointSettings(region, image_uri, revision, COPILOT_ENDPOINTS),
    )


def _provision_lab_endpoint(
    clients: dict[str, Any], state: dict[str, Any], settings: LabEndpointSettings
) -> str:
    sagemaker, iam = clients["sagemaker"], clients["iam"]
    resources = settings.resources
    if _exists(sagemaker.describe_endpoint, EndpointName=resources.endpoint):
        sagemaker.get_waiter("endpoint_in_service").wait(
            EndpointName=resources.endpoint,
            WaiterConfig={"Delay": 30, "MaxAttempts": 60},
        )
        return "existing"
    image_uri = settings.image_uri
    if not image_uri:
        registry = TEI_REGISTRIES.get(settings.region)
        if not registry:
            raise ValueError(
                f"Set TEI_IMAGE_URI to a CPU image for region {settings.region}."
            )
        image_uri = (
            f"{registry}.dkr.ecr.{settings.region}.amazonaws.com/"
            "tei-cpu:2.0.1-tei1.8.2-cpu-py310-ubuntu22.04"
        )
    if not settings.revision:
        raise ValueError("A pinned model revision is required.")

    created: list[str] = state["created"]
    new_role = "role" not in created
    if new_role:
        role = iam.create_role(
            RoleName=resources.role,
            AssumeRolePolicyDocument=json.dumps(
                {
                    "Version": "2012-10-17",
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Principal": {"Service": "sagemaker.amazonaws.com"},
                            "Action": "sts:AssumeRole",
                        }
                    ],
                }
            ),
        )["Role"]
        created.append("role")
        save_state(state)
    else:
        role = iam.get_role(RoleName=resources.role)["Role"]
    partition, account = role["Arn"].split(":")[1], role["Arn"].split(":")[4]
    iam.put_role_policy(
        RoleName=resources.role,
        PolicyName=resources.role_policy,
        PolicyDocument=json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Action": [
                            "ecr:GetAuthorizationToken",
                            "ecr:BatchCheckLayerAvailability",
                            "ecr:BatchGetImage",
                            "ecr:GetDownloadUrlForLayer",
                        ],
                        "Resource": "*",
                    },
                    {
                        "Effect": "Allow",
                        "Action": [
                            "logs:CreateLogGroup",
                            "logs:CreateLogStream",
                            "logs:DescribeLogStreams",
                            "logs:PutLogEvents",
                        ],
                        "Resource": (
                            f"arn:{partition}:logs:{settings.region}:{account}:"
                            f"log-group:/aws/sagemaker/Endpoints/{resources.endpoint}*"
                        ),
                    },
                ],
            }
        ),
    )
    if new_role:
        time.sleep(15)
    return provision_endpoint(
        sagemaker,
        state,
        EndpointBuild(
            role["Arn"], image_uri, settings.revision, resources=resources
        ),
    )


def check_embedding(memory: CustomerMemory) -> int:
    """Embed a sentence and return its length, failing on a token-level or wrong-sized result."""
    return len(memory.embed("A water-damage claim on a laptop."))


def point_agent_at_memory(
    config: MemoryConfig,
    env_file: Path,
    state: dict[str, Any],
    set_key: Any,  # noqa: ANN401
) -> None:
    """Write the five memory settings to .env, remembering what they replaced."""
    from dotenv import dotenv_values  # noqa: PLC0415

    old = dotenv_values(env_file)
    values = (
        config.object_bucket,
        config.vector_bucket,
        config.index,
        config.endpoint,
        str(config.dimension),
    )
    for name, value in zip(SETTINGS, values, strict=True):
        state["env"].setdefault(name, old.get(name))
        set_key(env_file, name, value, quote_mode="never")
    save_state(state)


def restore_env(
    env_file: Path, state: dict[str, Any], set_key: Any, unset_key: Any
) -> None:  # noqa: ANN401
    """Put back the values .env had before the lab, or remove the ones it added."""
    for name, old in state["env"].items():
        if old is None:
            unset_key(env_file, name)
        else:
            set_key(env_file, name, old, quote_mode="never")
    state["env"] = {}
    save_state(state)


def show_saved(
    s3: Any,
    config: MemoryConfig,
    customer_id: str,
    claim_id: str,
    *,
    memory: CustomerMemory | None = None,
) -> dict[str, Any]:  # noqa: ANN401
    """Read the current verified memory, or a legacy object without an authority."""
    if memory is not None:
        return memory.read_current(customer_id, claim_id)
    key = f"customers/{customer_id}/claim/{claim_id}.json"
    body = s3.get_object(Bucket=config.object_bucket, Key=key)["Body"].read()
    return json.loads(body)


def _empty_bucket(s3: Any, bucket: str) -> None:  # noqa: ANN401
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for item in page.get("Contents", []):
            s3.delete_object(Bucket=bucket, Key=item["Key"])


def _empty_index(vectors: Any, config: MemoryConfig) -> None:  # noqa: ANN401
    for page in vectors.get_paginator("list_vectors").paginate(
        vectorBucketName=config.vector_bucket, indexName=config.index
    ):
        keys = [vector["key"] for vector in page.get("vectors", [])]
        if keys:
            vectors.delete_vectors(
                vectorBucketName=config.vector_bucket, indexName=config.index, keys=keys
            )


def _delete_role(
    iam: Any, resources: EndpointResources = CUSTOMER_ENDPOINTS
) -> None:  # noqa: ANN401
    if _exists(
        iam.get_role_policy,
        RoleName=resources.role,
        PolicyName=resources.role_policy,
    ):
        iam.delete_role_policy(
            RoleName=resources.role, PolicyName=resources.role_policy
        )
    iam.delete_role(RoleName=resources.role)


def teardown(
    clients: dict[str, Any],
    config: MemoryConfig,
    state: dict[str, Any],
    wait: bool = True,
    endpoint_resources: EndpointResources = CUSTOMER_ENDPOINTS,
) -> list[str]:
    """Delete only what the lab created, endpoint first because it bills by the hour."""
    created: list[str] = state["created"]
    sagemaker, s3, vectors = clients["sagemaker"], clients["s3"], clients["s3vectors"]
    deleted: list[str] = []

    def record_deleted(name: str) -> None:
        created.remove(name)
        deleted.append(name)
        save_state(state)

    if "endpoint" in created:
        sagemaker.delete_endpoint(EndpointName=endpoint_resources.endpoint)
        while wait and _exists(
            sagemaker.describe_endpoint, EndpointName=endpoint_resources.endpoint
        ):
            time.sleep(10)
        record_deleted("endpoint")
    if "endpoint_config" in created:
        sagemaker.delete_endpoint_config(EndpointConfigName=endpoint_resources.config)
        record_deleted("endpoint_config")
    if "model" in created:
        sagemaker.delete_model(ModelName=endpoint_resources.model)
        record_deleted("model")
    if "role" in created:
        _delete_role(clients["iam"], endpoint_resources)
        record_deleted("role")
    if "index" in created:
        _empty_index(vectors, config)
        vectors.delete_index(
            vectorBucketName=config.vector_bucket, indexName=config.index
        )
        record_deleted("index")
    if "vector_bucket" in created:
        vectors.delete_vector_bucket(vectorBucketName=config.vector_bucket)
        record_deleted("vector_bucket")
    if "bucket" in created:
        _empty_bucket(s3, config.object_bucket)
        s3.delete_bucket(Bucket=config.object_bucket)
        record_deleted("bucket")
    return deleted
