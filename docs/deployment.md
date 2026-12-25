# Deployment guide

Status: not deployed. Phase 9 waits for your approval of the region, the monthly cost ceiling,
and the deployment target. No AWS resource exists for this project yet.

## What will be deployed

Design section 15 sets the target. The final choice of compute is made with you before
deployment.

| Piece | Plan |
|---|---|
| Infrastructure as code | AWS CDK in TypeScript |
| API | API Gateway HTTP API in front of the backend |
| Backend compute | Lambda with Mangum, or a small container service. Decided at deployment time. |
| Data | DynamoDB, on-demand capacity, single table with GSI1 (`DYNAMODB_TABLE_NAME`) |
| Secrets | Sarvam key and JWT secret in Secrets Manager or SSM Parameter Store, never in code or env files |
| Observability | CloudWatch logs for every request, alarm on error rate |
| Frontend | Static build hosted separately. Not decided yet. |

Naming and tags follow the project rules: `taskpilot-<env>-<purpose>` in lowercase, and the tags
`Project`, `Environment`, `Owner`, and `ManagedBy`.

## Decisions needed before phase 9

1. AWS region. None is chosen yet.
2. Monthly cost ceiling.
3. Compute: Lambda (no hourly charge) or a container service (has an hourly charge).
4. Whether the frontend is hosted on AWS, and if so where.

## Cost estimate

This is an estimate from pay-per-request pricing. It has not been checked in the AWS Pricing
Calculator yet. Phase 9 prices the final stack before approval.

- Expected range: under US$5 per month at demo traffic (a few thousand API calls a month).
- Included: API Gateway requests, Lambda invocations, DynamoDB on-demand reads and writes,
  CloudWatch log ingestion and storage.
- Not included: Sarvam usage, which Sarvam bills separately. Prism is charged per input token
  in the Sarvam pricing.
- No NAT gateway, load balancer, or provisioned database is planned, so no hourly charge applies
  on the Lambda path. A container service would add an hourly charge, and that must be
  approved before it is created.

## Deploy steps (phase 9, after approval)

1. Confirm the approved region and cost ceiling. Set the AWS profile for the approved account. The
   project's rules say to confirm the account before any change.
2. In `infra/`, run `cdk diff` and show the output for approval.
3. Run `cdk deploy` for the approved stack.
4. Check the deployed API: `GET <api-url>/health` returns `{"status": "ok"}`.
5. Run one read call with a test account and check the response.

## Teardown

To remove the stack and the resources it created:

```
cdk destroy taskpilot-dev-api
```

Replace `taskpilot-dev-api` with the stack name shown in `cdk list`.

Before destroying, check these items:

- The DynamoDB table has a removal policy. If it is `RETAIN`, the table and its data stay after
  `cdk destroy`. Delete the table by hand if you want it gone.
- CloudWatch log groups may outlive the stack. Delete them by hand.
- Files in `data/outputs/` are on your machine, not in AWS. Delete them locally if needed.

## Rollback

Redeploy the previous approved version. Do not delete the DynamoDB table to roll back.
