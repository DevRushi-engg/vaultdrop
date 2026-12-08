from __future__ import annotations

import logging
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

import boto3
from boto3.dynamodb.types import Binary
from botocore.config import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Load local .env if present (no-op when absent)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")


def normalize_dynamodb_value(value: Any) -> Any:
    """Recursively normalize DynamoDB Decimal, Binary, and nested structures for JSON/template serialization."""
    if isinstance(value, Decimal):
        return int(value) if value % 1 == 0 else float(value)
    if isinstance(value, Binary):
        return bytes(value).decode("utf-8", errors="replace")
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf-8", errors="replace")
    if isinstance(value, list):
        return [normalize_dynamodb_value(v) for v in value]
    if isinstance(value, dict):
        return {k: normalize_dynamodb_value(v) for k, v in value.items()}
    return value


class VaultDropAWSClient:
    """AWS S3 + DynamoDB client for VaultDrop SaaS.

    Designed to import and instantiate safely even when AWS credentials or
    environment variables are not yet configured.
    """

    def __init__(
        self,
        region: Optional[str] = None,
        s3_bucket: Optional[str] = None,
        dynamodb_table: Optional[str] = None,
    ) -> None:
        self.region = (region or os.getenv("AWS_REGION") or "us-east-1").strip() or "us-east-1"
        self.s3_bucket = (
            s3_bucket
            if s3_bucket is not None
            else (os.getenv("VAULTDROP_S3_BUCKET") or os.getenv("S3_BUCKET_NAME") or "")
        ).strip()
        self.dynamodb_table = (
            dynamodb_table
            if dynamodb_table is not None
            else (
                os.getenv("VAULTDROP_DYNAMODB_TABLE")
                or os.getenv("DYNAMODB_TABLE_NAME")
                or "vaultdrop-file-metadata"
            )
        ).strip()
        self._boto_config = BotoConfig(
            region_name=self.region,
            connect_timeout=3,
            read_timeout=5,
            retries={"max_attempts": 1, "mode": "standard"},
        )
        self._s3_client: Any = None
        self._dynamodb_client: Any = None
        self._dynamodb_resource: Any = None
        self.last_error: Optional[str] = None

    def _get_s3_client(self) -> Any:
        if self._s3_client is None:
            self._s3_client = boto3.client(
                "s3", region_name=self.region, config=self._boto_config
            )
        return self._s3_client

    def _get_dynamodb_client(self) -> Any:
        if self._dynamodb_client is None:
            self._dynamodb_client = boto3.client(
                "dynamodb", region_name=self.region, config=self._boto_config
            )
        return self._dynamodb_client

    def _get_dynamodb_resource(self) -> Any:
        if self._dynamodb_resource is None:
            self._dynamodb_resource = boto3.resource(
                "dynamodb", region_name=self.region, config=self._boto_config
            )
        return self._dynamodb_resource

    def get_resource_health(self) -> Dict[str, Any]:
        """Check S3 bucket and DynamoDB table reachability without raising."""
        s3_status = "unconfigured"
        dynamodb_status = "unconfigured"

        if self.s3_bucket:
            try:
                self._get_s3_client().head_bucket(Bucket=self.s3_bucket)
                s3_status = "healthy"
            except NoCredentialsError:
                s3_status = "no_credentials"
            except ClientError as exc:
                code = exc.response.get("Error", {}).get("Code", "ClientError")
                s3_status = f"error:{code}"
            except BotoCoreError as exc:
                s3_status = f"unreachable:{exc.__class__.__name__}"
            except Exception as exc:  # pragma: no cover - defensive
                s3_status = f"error:{exc.__class__.__name__}"

        if self.dynamodb_table:
            try:
                resp = self._get_dynamodb_client().describe_table(
                    TableName=self.dynamodb_table
                )
                table_status = resp.get("Table", {}).get("TableStatus", "UNKNOWN")
                dynamodb_status = (
                    "healthy" if table_status == "ACTIVE" else table_status.lower()
                )
            except NoCredentialsError:
                dynamodb_status = "no_credentials"
            except ClientError as exc:
                code = exc.response.get("Error", {}).get("Code", "ClientError")
                dynamodb_status = f"error:{code}"
            except BotoCoreError as exc:
                dynamodb_status = f"unreachable:{exc.__class__.__name__}"
            except Exception as exc:  # pragma: no cover - defensive
                dynamodb_status = f"error:{exc.__class__.__name__}"

        healthy = s3_status == "healthy" and dynamodb_status == "healthy"
        return {
            "region": self.region,
            "s3_bucket": self.s3_bucket or None,
            "s3_status": s3_status,
            "dynamodb_table": self.dynamodb_table or None,
            "dynamodb_status": dynamodb_status,
            "healthy": healthy,
        }

    def upload_file(
        self,
        file_bytes: bytes,
        filename: str,
        content_type: str = "application/octet-stream",
        uploader: str = "anonymous",
    ) -> Dict[str, Any]:
        """Upload file bytes to S3 and record audit metadata in DynamoDB."""
        if not self.s3_bucket:
            raise RuntimeError(
                "S3 bucket is not configured. Set VAULTDROP_S3_BUCKET or S3_BUCKET_NAME."
            )
        if not self.dynamodb_table:
            raise RuntimeError(
                "DynamoDB table is not configured. Set VAULTDROP_DYNAMODB_TABLE."
            )

        safe_name = os.path.basename((filename or "").strip()) or "unnamed.bin"
        file_id = str(uuid.uuid4())
        s3_key = f"uploads/{file_id}/{safe_name}"
        resolved_content_type = (content_type or "").strip() or "application/octet-stream"
        resolved_uploader = (uploader or "").strip() or "anonymous"
        uploaded_at = datetime.now(timezone.utc).isoformat()

        self._get_s3_client().put_object(
            Bucket=self.s3_bucket,
            Key=s3_key,
            Body=file_bytes,
            ContentType=resolved_content_type,
        )

        item: Dict[str, Any] = {
            "file_id": file_id,
            "filename": safe_name,
            "size_bytes": len(file_bytes),
            "uploader": resolved_uploader,
            "s3_key": s3_key,
            "content_type": resolved_content_type,
            "uploaded_at": uploaded_at,
        }

        table = self._get_dynamodb_resource().Table(self.dynamodb_table)
        table.put_item(Item=item)
        return item

    def list_files(self) -> List[Dict[str, Any]]:
        """Scan DynamoDB audit table, normalize Decimals, and sort descending by uploaded_at."""
        self.last_error = None
        if not self.dynamodb_table:
            self.last_error = "DynamoDB table is not configured"
            return []

        try:
            table = self._get_dynamodb_resource().Table(self.dynamodb_table)
            items: List[Dict[str, Any]] = []
            scan_kwargs: Dict[str, Any] = {}
            while True:
                response = table.scan(**scan_kwargs)
                raw_items = response.get("Items", [])
                for raw in raw_items:
                    items.append(normalize_dynamodb_value(raw))
                last_key = response.get("LastEvaluatedKey")
                if not last_key:
                    break
                scan_kwargs["ExclusiveStartKey"] = last_key

            items.sort(key=lambda r: str(r.get("uploaded_at", "")), reverse=True)
            return items
        except (NoCredentialsError, ClientError, BotoCoreError) as exc:
            self.last_error = str(exc)
            logger.warning("DynamoDB list_files failed: %s", exc)
            return []
        except Exception as exc:  # pragma: no cover - defensive
            self.last_error = str(exc)
            logger.warning("Unexpected error in list_files: %s", exc)
            return []
