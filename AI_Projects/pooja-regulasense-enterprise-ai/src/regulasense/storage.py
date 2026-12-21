import boto3
from botocore.config import Config
from .config import settings


def client():
    return boto3.client(
        "s3",
        endpoint_url=settings.object_storage_endpoint,
        aws_access_key_id=settings.object_storage_access_key,
        aws_secret_access_key=settings.object_storage_secret_key,
        region_name="us-east-1",
        use_ssl=settings.object_storage_use_ssl,
        config=Config(signature_version="s3v4"),
    )


def ensure_bucket():
    s3 = client()
    try:
        s3.head_bucket(Bucket=settings.object_storage_bucket)
    except Exception:
        s3.create_bucket(Bucket=settings.object_storage_bucket)
    return s3


def put_object(key: str, data: bytes, content_type: str):
    s3 = ensure_bucket()
    s3.put_object(
        Bucket=settings.object_storage_bucket, Key=key, Body=data, ContentType=content_type
    )


def get_object(key: str) -> bytes:
    """Read an object from the private document bucket."""
    response = client().get_object(Bucket=settings.object_storage_bucket, Key=key)
    try:
        return response["Body"].read()
    finally:
        response["Body"].close()
