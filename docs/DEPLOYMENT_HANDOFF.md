# Deployment Handoff — PARALI_BAZAAR (For Final Integration & Deploy)

This branch (`feature/aws-docker-infrastructure`) prepares S3 provisioning scripts, IAM least-privilege templates, Docker packaging, and deployment docs **without** modifying ML services, retraining models, merging branches, or provisioning EC2/ECR/RDS.

## 1. Proposed Final Integration Order
1. Merge `feature/ai-ml-aws` + `feature-backend` + `ANSHIKA` + `feature/aws-docker-infrastructure` into the integration branch (resolving `requirements.txt`, `Dockerfile`, `docker-compose.yml`, and `.dockerignore` in favor of the complete packaging in this branch).
2. Confirm `backend/main.py` exposes `/health` and wires S3 presigned upload/download routes with real auth and object-key tracking.
3. Run the unified test suite and Docker Compose smoke tests against the integrated tree.

## 2. Proposed ECR & EC2 Deployment Commands (Do Not Run Until Approved)
```bash
# Authenticate Docker to ECR (replace <account-id> and <region>)
aws ecr get-login-password --region <region> | \
  docker login --username AWS --password-stdin <account-id>.dkr.ecr.<region>.amazonaws.com

# Create ECR repos (once)
aws ecr create-repository --repository-name parali-bazaar-backend --region <region>
aws ecr create-repository --repository-name parali-bazaar-frontend --region <region>

# Build, tag, and push images
docker build -t parali-bazaar-backend:latest -f Dockerfile .
docker tag parali-bazaar-backend:latest <account-id>.dkr.ecr.<region>.amazonaws.com/parali-bazaar-backend:latest
docker push <account-id>.dkr.ecr.<region>.amazonaws.com/parali-bazaar-backend:latest

docker build -t parali-bazaar-frontend:latest -f docker/frontend.Dockerfile --build-arg VITE_API_URL=https://<api-domain> .
docker tag parali-bazaar-frontend:latest <account-id>.dkr.ecr.<region>.amazonaws.com/parali-bazaar-frontend:latest
docker push <account-id>.dkr.ecr.<region>.amazonaws.com/parali-bazaar-frontend:latest
```

On EC2:
- Attach an IAM instance role using `iam/parali_s3_runtime_policy.json` and `iam/parali_bedrock_runtime_policy.json` (no static AWS access keys).
- Provide runtime environment variables (`DATABASE_URL`, `APP_ENVIRONMENT=production`, `CORS_ORIGINS`, `PARALI_S3_BUCKET`, `AWS_REGION`, `PARALI_BEDROCK_MODEL_ID`) via Secrets Manager / SSM Parameter Store or protected host env file.
- Place HTTPS termination (e.g., Caddy/Nginx + TLS or ALB) in front of the containers.

## 3. Health-Check Commands
```bash
curl -sf http://localhost:8000/health
curl -sf http://localhost:3000/ > /dev/null && echo "frontend ok"
```

## 4. Remaining Blockers & Security Limitations
- No AWS credentials or `aws` CLI configured in this local environment; live S3 provisioning, live S3-to-OpenCV test, and live Bedrock invocation were **not** run.
- `backend/main.py` (`feature-backend`) and `frontend/` (`ANSHIKA`) live on separate branches and are not merged here.
- Real authentication, listing ownership authorization, issued-key tracking, protection against confirmed-image replacement, and production HTTPS/secrets management remain pending backend work.
- OpenCV analysis reports visual metrics only (not validated residue grading or moisture/mould detection).
