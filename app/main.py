from typing import Any

from fastapi import FastAPI, HTTPException

from app.agent.planner import ReleaseAgentError, run_release_agent
from app.schemas import (
    AgentReleaseRequest,
    ApproveReleaseRunRequest,
    CreateReleaseRunRequest,
    CreateReleaseRunResponse,
    DeploymentQuery,
    DiffManifestRequest,
    ExecuteReleaseRunRequest,
    ImageTagRequest,
    ReleasePlanRequest,
    ReleaseRunResponse,
    RollbackReleaseRunRequest,
)
from app.services.release_workflow import (
    ReleaseWorkflowError,
    approve_release_run,
    create_release_run,
    execute_release_run,
    get_release_run_detail,
    rollback_release_run,
)
from app.tools.k8s_tools import get_deployment, get_rollout_status
from app.tools.manifest_tools import diff_manifest
from app.tools.release_tools import generate_release_plan, validate_image_tag


app = FastAPI(
    title="K8s Release Agent",
    description="Dry-run k8s release planning agent tools",
    version="0.2.0",
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/tools/get-deployment")
def api_get_deployment(req: DeploymentQuery):
    try:
        return get_deployment(
            namespace=req.namespace,
            deployment=req.deployment,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/tools/get-rollout-status")
def api_get_rollout_status(req: DeploymentQuery):
    try:
        return get_rollout_status(
            namespace=req.namespace,
            deployment=req.deployment,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/tools/validate-image-tag")
def api_validate_image_tag(req: ImageTagRequest):
    return validate_image_tag(req.image)


@app.post("/tools/diff-manifest")
def api_diff_manifest(req: DiffManifestRequest):
    try:
        return diff_manifest(
            namespace=req.namespace,
            deployment=req.deployment,
            target_image=req.target_image,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/tools/generate-release-plan")
def api_generate_release_plan(req: ReleasePlanRequest):
    try:
        return generate_release_plan(
            namespace=req.namespace,
            deployment=req.deployment,
            target_image=req.target_image,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/agent/release-plan")
def api_agent_release_plan(req: AgentReleaseRequest):
    try:
        return run_release_agent(
            user_input=req.user_input,
            debug=req.debug,
        )
    except ReleaseAgentError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))



@app.post("/release/runs", response_model=CreateReleaseRunResponse)
def api_create_release_run(req: CreateReleaseRunRequest):
    try:
        return create_release_run(
            namespace=req.namespace,
            deployment=req.deployment,
            target_image=req.target_image,
            requested_by=req.requested_by,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/release/runs/{run_id}/approve", response_model=ReleaseRunResponse)
def api_approve_release_run(run_id: str, req: ApproveReleaseRunRequest):
    try:
        return approve_release_run(
            run_id=run_id,
            approval_text=req.approval_text,
            approved_by=req.approved_by,
        )
    except ReleaseWorkflowError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/release/runs/{run_id}/execute", response_model=ReleaseRunResponse)
def api_execute_release_run(run_id: str, req: ExecuteReleaseRunRequest):
    try:
        return execute_release_run(
            run_id=run_id,
            executed_by=req.executed_by,
            timeout_seconds=req.timeout_seconds,
        )
    except ReleaseWorkflowError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/release/runs/{run_id}/rollback", response_model=ReleaseRunResponse)
def api_rollback_release_run(run_id: str, req: RollbackReleaseRunRequest):
    try:
        return rollback_release_run(
            run_id=run_id,
            approval_text=req.approval_text,
            rollback_by=req.rollback_by,
            timeout_seconds=req.timeout_seconds,
        )
    except ReleaseWorkflowError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/release/runs/{run_id}")
def api_get_release_run(run_id: str):
    try:
        return get_release_run_detail(run_id)
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))
