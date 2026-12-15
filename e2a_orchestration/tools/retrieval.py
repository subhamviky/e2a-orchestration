"""A read-only adapter for a tenant-filtered E2A retrieval pipeline."""
import asyncio

from e2a import BaseRAGPipeline, BaseToolService


class RetrievalTool(BaseToolService):
    material = False

    def __init__(self, pipeline: BaseRAGPipeline):
        if not isinstance(pipeline, BaseRAGPipeline):
            raise TypeError("E2A retrieval port required")
        self.pipeline = pipeline

    def _validate_input(self, payload, config=None, **kwargs):
        return set(payload) == {"query"} and isinstance(payload["query"], str)

    def _get_endpoint(self, config=None, tenant_id=None, **kwargs):
        if not tenant_id:
            raise PermissionError("missing tenant")
        return "local://retrieval"

    def _build_payload(self, payload, config=None, **kwargs):
        return payload

    async def _send_request(self, endpoint, body, config=None, **kwargs):
        hits = await asyncio.to_thread(self.pipeline.retrieve, body["query"], config,
                                       ctx=kwargs["ctx"], tenant_id=kwargs["tenant_id"])
        return {"status": "OK", "physical_success": True, "body": hits}
