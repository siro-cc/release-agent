from fastapi import FastAPI, HTTPException

from app.agent.planner import ReleaseAgentError, run_release_agent
from app.schemas import (
    AgentReleaseRequest,
    DeploymentQuery,
    DiffManifestRequest,
    ImageTagRequest,
    ReleasePlanRequest,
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
