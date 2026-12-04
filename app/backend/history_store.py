"""Provider-neutral history store: local fallback + optional cloud store.

Cloud stores use real SDKs when configured; missing config falls back to local-only mode.
No simulation.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from config import settings

logger = logging.getLogger("agentflow.store")


def _ddb_encode(value: Any) -> Any:
    """Make JSON data DynamoDB-safe: floats -> Decimal, None omitted."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {str(k): _ddb_encode(v) for k, v in value.items() if v is not None}
    if isinstance(value, (list, tuple)):
        return [_ddb_encode(v) for v in value if v is not None]
    return value


def _ddb_decode(value: Any) -> Any:
    """Convert DynamoDB Decimal values back to JSON-friendly numbers."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: _ddb_decode(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_ddb_decode(v) for v in value]
    return value


def _ddb_item(item: dict[str, Any]) -> dict[str, Any]:
    """Add DynamoDB TTL so old runs/chats/checkpoints age out of the free-tier storage."""
    days = int(os.getenv("AWS_DYNAMODB_TTL_DAYS", "30") or 30)
    return {**item, "expiresAt": int(time.time()) + max(1, days) * 86400}


class HistoryStore:
    def __init__(self) -> None:
        self.data_dir = settings.data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.file = self.data_dir / "session_history.json"
        self.runs: dict[str, dict[str, Any]] = {}
        self.chats: dict[str, list[dict[str, Any]]] = {}
        self.learnings: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._persist_timer: threading.Timer | None = None
        self.cloud_ready = False
        self.cloud_error: str | None = None
        self._init_cloud()

    def _init_cloud(self) -> None:
        try:
            if settings.provider == "azure" and (os.getenv("AZURE_COSMOS_ENDPOINT") or os.getenv("COSMOS_ENDPOINT")):
                self._init_cosmos(); return
            if settings.provider == "aws" and os.getenv("AWS_DYNAMODB_TABLE_RUNS"):
                self._init_dynamodb(); return
            if settings.provider == "gcp" and os.getenv("GCP_PROJECT_ID") and os.getenv("GCP_FIRESTORE_RUNS_COLLECTION"):
                self._init_firestore(); return
        except Exception as exc:
            self.cloud_error = str(exc)
            logger.warning("Cloud history store unavailable: %s", exc)

    # ---- local ----
    def load_local(self) -> tuple[int,int]:
        if not self.file.exists():
            return 0,0
        try:
            payload = json.loads(self.file.read_text())
        except Exception as exc:
            logger.warning("load_local: %s", exc)
            return 0,0
        lr=lc=0
        for item in payload.get("runs") or []:
            rid=item.get("id")
            if rid and rid not in self.runs:
                self.runs[rid]=item; lr+=1
        for oid, chats in (payload.get("chats") or {}).items():
            bucket=self.chats.setdefault(oid,[])
            for item in chats or []:
                if not any(c.get("id")==item.get("id") for c in bucket):
                    bucket.append(item); lc+=1
        return lr,lc

    def persist_local_now(self) -> None:
        try:
            payload = {"runs": list(self.runs.values())[:300], "chats": {oid: cs[:100] for oid, cs in self.chats.items()}}
            tmp = self.file.with_suffix('.tmp')
            tmp.write_text(json.dumps(payload, default=str))
            tmp.replace(self.file)
        except Exception as exc:
            logger.warning("persist_local_now: %s", exc)

    def persist_local(self) -> None:
        with self._lock:
            if self._persist_timer is not None:
                self._persist_timer.cancel()
            self._persist_timer = threading.Timer(0.4, self.persist_local_now)
            self._persist_timer.daemon = True
            self._persist_timer.start()

    # ---- Azure Cosmos ----
    def _init_cosmos(self):
        from azure.cosmos import CosmosClient
        endpoint = os.getenv("AZURE_COSMOS_ENDPOINT") or os.getenv("COSMOS_ENDPOINT")
        dbname = os.getenv("AZURE_COSMOS_DATABASE") or "workflow"
        runs_c = os.getenv("AZURE_COSMOS_RUNS_CONTAINER") or "runs"
        ck_c = os.getenv("AZURE_COSMOS_CHECKPOINTS_CONTAINER") or "checkpoints"
        lr_c = os.getenv("AZURE_COSMOS_LEARNINGS_CONTAINER") or "learnings"
        cred = self._azure_credential()
        client = CosmosClient(endpoint, credential=cred)
        db = client.get_database_client(dbname)
        self._cosmos = (db.get_container_client(runs_c), db.get_container_client(ck_c), db.get_container_client(lr_c))
        self.cloud_ready = True
        self.cloud_kind = 'cosmos'

    def _azure_credential(self):
        from azure.identity import AzureCliCredential, ChainedTokenCredential, DefaultAzureCredential
        if os.getenv("IDENTITY_ENDPOINT") or os.getenv("MSI_ENDPOINT"):
            return DefaultAzureCredential(exclude_interactive_browser_credential=True, managed_identity_client_id=os.getenv("AZURE_CLIENT_ID") or None)
        return ChainedTokenCredential(AzureCliCredential(), DefaultAzureCredential(exclude_interactive_browser_credential=True, exclude_managed_identity_credential=True))

    # ---- AWS DynamoDB ----
    def _init_dynamodb(self):
        from aws_runtime import aws_resource

        ddb = aws_resource('dynamodb')
        names = {
            'runs': os.getenv('AWS_DYNAMODB_TABLE_RUNS'),
            'checkpoints': os.getenv('AWS_DYNAMODB_TABLE_CHECKPOINTS'),
            'learnings': os.getenv('AWS_DYNAMODB_TABLE_LEARNINGS'),
        }
        self._ddb = {}
        for kind, name in names.items():
            if not name:
                continue
            try:
                table = ddb.Table(name)
                table.table_status  # verify existence/access before enabling cloud persistence
                self._ddb[kind] = table
            except Exception as exc:
                self.cloud_error = f"DynamoDB table {name} unavailable: {exc}"
                return
        if 'runs' not in self._ddb:
            return
        self.cloud_ready = True
        self.cloud_kind = 'dynamodb'

    # ---- GCP Firestore ----
    def _init_firestore(self):
        from google.cloud import firestore
        import google.auth
        creds_file = (os.getenv('GCP_CREDENTIALS_FILE') or '').strip()
        project = os.getenv('GCP_PROJECT_ID')
        database = os.getenv('GCP_FIRESTORE_DATABASE', '(default)')
        if creds_file:
            from google.oauth2 import service_account
            creds = service_account.Credentials.from_service_account_file(creds_file)
            if not project:
                # try reading project_id from service account file for convenience
                try:
                    project = json.loads(Path(creds_file).read_text()).get('project_id') or project
                except Exception:
                    pass
            client = firestore.Client(project=project, credentials=creds, database=database)
        else:
            creds, adc_project = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
            project = project or adc_project
            client = firestore.Client(project=project, credentials=creds, database=database)
        self._fs = client
        self._fs_cols = {
            'runs': os.getenv('GCP_FIRESTORE_RUNS_COLLECTION', 'agentflow_runs'),
            'checkpoints': os.getenv('GCP_FIRESTORE_CHECKPOINTS_COLLECTION', 'agentflow_checkpoints'),
            'learnings': os.getenv('GCP_FIRESTORE_LEARNINGS_COLLECTION', 'agentflow_learnings'),
        }
        self.cloud_ready = True
        self.cloud_kind = 'firestore'

    # ---- generic ops ----
    def upsert_run(self, run: dict[str, Any]) -> None:
        run = {**run, 'id': run['id'], 'userOid': run.get('userOid') or 'unknown'}
        self.runs[run['id']] = run
        self.persist_local()
        if not self.cloud_ready: return
        try:
            if self.cloud_kind == 'cosmos':
                self._cosmos[0].upsert_item(run)
            elif self.cloud_kind == 'dynamodb':
                self._ddb['runs'].put_item(Item=_ddb_encode(_ddb_item(run)))
            elif self.cloud_kind == 'firestore':
                self._fs.collection(self._fs_cols['runs']).document(run['id']).set(json.loads(json.dumps(run, default=str)), merge=True)
        except Exception as exc:
            logger.warning('upsert_run cloud: %s', exc)

    def upsert_chat(self, chat: dict[str, Any]) -> None:
        oid = chat.get('userOid') or 'unknown'
        bucket = self.chats.setdefault(oid, [])
        bucket.insert(0, chat)
        self.chats[oid] = bucket[:200]
        self.persist_local()
        if not self.cloud_ready: return
        item = {**chat, 'id': chat.get('id') or chat.get('sessionId'), 'userOid': oid, 'docType':'chat', 'type':'chat'}
        try:
            if self.cloud_kind == 'cosmos':
                self._cosmos[0].upsert_item(item)
            elif self.cloud_kind == 'dynamodb':
                self._ddb['runs'].put_item(Item=_ddb_encode(_ddb_item(item)))
            elif self.cloud_kind == 'firestore':
                self._fs.collection(self._fs_cols['runs']).document(item['id']).set(json.loads(json.dumps(item, default=str)), merge=True)
        except Exception as exc:
            logger.warning('upsert_chat cloud: %s', exc)

    def upsert_checkpoint(self, run_id: str, node_id: str, status: str, data: Any) -> None:
        if not self.cloud_ready: return
        item = {'id': f'{run_id}:{node_id}', 'runId': run_id, 'nodeId': node_id, 'status': status, 'data': data, 'updatedAt': datetime.now(timezone.utc).isoformat()}
        try:
            if self.cloud_kind == 'cosmos':
                self._cosmos[1].upsert_item(item)
            elif self.cloud_kind == 'dynamodb':
                table = self._ddb.get('checkpoints')
                if table is None:
                    return
                table.put_item(Item=_ddb_encode(_ddb_item(item)))
            elif self.cloud_kind == 'firestore':
                self._fs.collection(self._fs_cols['checkpoints']).document(item['id']).set(json.loads(json.dumps(item, default=str)), merge=True)
        except Exception as exc:
            logger.warning('upsert_checkpoint: %s', exc)

    def upsert_learning(self, item: dict[str, Any]) -> None:
        self.learnings.insert(0, item)
        if not self.cloud_ready: return
        try:
            if self.cloud_kind == 'cosmos':
                self._cosmos[2].upsert_item(item)
            elif self.cloud_kind == 'dynamodb':
                table = self._ddb.get('learnings')
                if table is None:
                    return
                table.put_item(Item=_ddb_encode(_ddb_item(item)))
            elif self.cloud_kind == 'firestore':
                self._fs.collection(self._fs_cols['learnings']).document(item['id']).set(json.loads(json.dumps(item, default=str)), merge=True)
        except Exception as exc:
            logger.warning('upsert_learning: %s', exc)

    def get_run(self, run_id: str, *, refresh: bool = False) -> dict[str, Any] | None:
        if run_id in self.runs and not refresh: return self.runs[run_id]
        if not self.cloud_ready:
            return self.runs.get(run_id)
        if refresh and run_id in self.runs:
            # Re-read cloud state on demand: delegated AWS workflows update runs from Lambda.
            try:
                if self.cloud_kind == 'dynamodb':
                    table = self._ddb.get('runs')
                    item = _ddb_decode(table.get_item(Key={'id': run_id}).get('Item')) if table is not None else None
                    if item:
                        self.runs[run_id] = item
                        return item
            except Exception as exc:
                logger.warning('get_run refresh cloud: %s', exc)
            return self.runs.get(run_id)
        try:
            if self.cloud_kind == 'cosmos':
                items = list(self._cosmos[0].query_items(query='SELECT * FROM c WHERE c.id=@id', parameters=[{'name':'@id','value':run_id}], enable_cross_partition_query=True))
                if items: self.runs[run_id]=items[0]; return items[0]
            elif self.cloud_kind == 'dynamodb':
                table = self._ddb.get('runs')
                if table is None:
                    return None
                resp = table.get_item(Key={'id': run_id})
                item = _ddb_decode(resp.get('Item'))
                if item: self.runs[run_id]=item; return item
            elif self.cloud_kind == 'firestore':
                doc = self._fs.collection(self._fs_cols['runs']).document(run_id).get()
                if doc.exists: item = doc.to_dict(); self.runs[run_id]=item; return item
        except Exception as exc:
            logger.warning('get_run cloud: %s', exc)
        return None

    def list_learnings(self, limit: int = 100) -> list[dict[str, Any]]:
        items = list(self.learnings)
        if self.cloud_ready:
            try:
                if self.cloud_kind == 'cosmos':
                    items = list(self._cosmos[2].query_items(query='SELECT * FROM c ORDER BY c.date DESC OFFSET 0 LIMIT @n', parameters=[{'name':'@n','value':limit}], enable_cross_partition_query=True))
                elif self.cloud_kind == 'dynamodb':
                    table = self._ddb.get('learnings')
                    if table is not None:
                        scan = table.scan(Limit=limit)
                        items = _ddb_decode(scan.get('Items', []))
                elif self.cloud_kind == 'firestore':
                    docs = self._fs.collection(self._fs_cols['learnings']).limit(limit).stream()
                    items = [d.to_dict() for d in docs]
            except Exception as exc:
                logger.warning('list_learnings cloud: %s', exc)
        return items[:limit]


store = HistoryStore()
