#!/bin/bash
# Build, push, and deploy elections-setup to AKS.
# Postgres data is initialized separately via scripts/init_azure_db.sh.
#
# Usage:
#   ACR=your-acr.azurecr.io ./deploy.sh [--push] [--jobs]
#
#   --push   build & push the setup image to ACR (requires az acr login)
#   --jobs   delete + reapply setup Jobs to force re-run (e.g., after config change)
#   --all    equivalent to --push --jobs (fresh full deploy)

set -euo pipefail

ACR="${ACR:?ACR is required — e.g. your-acr.azurecr.io}"
SETUP_IMAGE="$ACR/elections-setup:latest"
K8S_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/k8s" && pwd)"
NAMESPACE="metabase-poc"

DO_PUSH=false
DO_JOBS=false

for arg in "$@"; do
  case $arg in
    --push) DO_PUSH=true ;;
    --jobs) DO_JOBS=true ;;
    --all)  DO_PUSH=true; DO_JOBS=true ;;
  esac
done

if $DO_PUSH; then
  echo "[deploy] Building elections-setup image..."
  docker build -f Dockerfile.setup -t "$SETUP_IMAGE" .

  echo "[deploy] Pushing to ACR..."
  az acr login --name "${ACR%%.*}"
  docker push "$SETUP_IMAGE"
fi

echo "[deploy] Applying K8s manifests..."
kubectl apply -k "$K8S_DIR"

if $DO_JOBS; then
  echo "[deploy] Restarting setup Jobs..."
  kubectl delete job metabase-setup dashboard-setup -n "$NAMESPACE" --ignore-not-found
  sleep 2
  kubectl apply -f "$K8S_DIR/jobs.yaml"
fi

echo "[deploy] Done. Watch progress with:"
echo "  kubectl get pods -n $NAMESPACE -w"
echo "  kubectl logs -n $NAMESPACE job/metabase-setup -f"
echo "  kubectl logs -n $NAMESPACE job/dashboard-setup -f"
echo ""
echo "To initialize Azure PostgreSQL (run once):"
echo "  PG_HOST=<host> PG_USER=<user> PG_PASSWORD=<pass> ./scripts/init_azure_db.sh"
