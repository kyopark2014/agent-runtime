"""Talk to the Mac's local-proxy through DynamoDB (status, results) and SQS (requests)."""
from __future__ import annotations

import gzip
import json
import os
import time
import uuid

import boto3

REGION = os.environ.get("AWS_REGION", "us-west-2")
TABLE = os.environ.get("PROXY_TABLE", "local-proxy")
QUEUE = os.environ.get("PROXY_QUEUE", "local-proxy-requests")
PROXY_ID = os.environ.get("PROXY_ID", "default")
STALE_SECONDS = 90
WAIT_SECONDS = 60


def _db():
    return boto3.client("dynamodb", region_name=REGION)


def status() -> dict:
    item = _db().get_item(TableName=TABLE, Key={"pk": {"S": f"PROXY#{PROXY_ID}"}, "sk": {"S": "STATUS"}},
                          ConsistentRead=True).get("Item")
    if not item:
        return {"installed": False, "enabled": False, "connected": False}
    age = int(time.time()) - int(item.get("last_seen", {}).get("N", 0))
    return {
        "installed": True,
        "enabled": item.get("enabled", {}).get("BOOL", False),
        "connected": item.get("state", {}).get("S") == "online" and age < STALE_SECONDS,
        "seconds_since_heartbeat": age,
        "public_ip": item.get("public_ip", {}).get("S", ""),
        "hostname": item.get("hostname", {}).get("S", ""),
    }


def request(url: str) -> tuple:
    """Return ``(meta, body)`` for a GET executed on the Mac."""
    state = status()
    if not state["connected"] or not state["enabled"]:
        return {"ok": False, "error": "local proxy is not available", **state}, b""
    sqs = boto3.client("sqs", region_name=REGION)
    request_id = uuid.uuid4().hex
    sqs.send_message(QueueUrl=sqs.get_queue_url(QueueName=QUEUE)["QueueUrl"], MessageBody=json.dumps(
        {"id": request_id, "url": url, "deadline": time.time() + WAIT_SECONDS}))
    db, pk, delay = _db(), {"S": f"REQ#{request_id}"}, 0.3
    end = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < end:
        time.sleep(delay)
        delay = min(delay * 1.5, 2.0)
        item = db.get_item(TableName=TABLE, Key={"pk": pk, "sk": {"S": "RESULT"}},
                           ConsistentRead=True).get("Item")
        if not item:
            continue
        data = b"".join(
            db.get_item(TableName=TABLE, Key={"pk": pk, "sk": {"S": f"CHUNK#{n}"}},
                        ConsistentRead=True)["Item"]["data"]["B"]
            for n in range(int(item["chunks"]["N"])))
        return json.loads(item["meta"]["S"]), gzip.decompress(data) if data else b""
    return {"ok": False, "error": "timed out waiting for the local proxy"}, b""
