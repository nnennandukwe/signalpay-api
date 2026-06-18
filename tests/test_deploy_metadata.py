from pathlib import Path


WORKFLOW = Path(".github/workflows/deploy.yml")


def test_deploy_workflow_publishes_api_specific_image_metadata() -> None:
    """Deployment workflow publishes API-specific release metadata."""
    workflow = WORKFLOW.read_text()

    assert "api_image_digest: ${{ steps.image.outputs.image_digest }}" in workflow
    assert "image: ghcr.io/nnennandukwe/signalpay-payments-api" in workflow
    assert "${{ needs.publish.outputs.api_image_digest }}" in workflow
