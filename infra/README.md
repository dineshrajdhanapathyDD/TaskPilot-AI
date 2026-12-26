# TaskPilot AI infrastructure (AWS CDK, ap-south-1)

Stack `TaskPilotDemo` creates: one DynamoDB table (on-demand), one Lambda (arm64, 512 MB,
reserved concurrency 10), one HTTP API with a throttled `$default` stage, an SNS alarm topic,
two CloudWatch alarms, and a log group with 7-day retention. A $5 monthly cost budget is added
only when an alert email is given.

Nothing here has been deployed yet. Deployment needs explicit approval.

## Commands

```powershell
# 1. Build the Lambda bundle (linux/arm64, Python 3.13). Run again after any backend change.
.\scripts\build-lambda.ps1

# 2. Show what would change (read-only).
npx cdk diff -c alertEmail=you@example.com -c frontendOrigin=http://localhost:5173

# 3. Deploy, only after the diff is approved.
npx cdk deploy -c alertEmail=you@example.com -c frontendOrigin=http://localhost:5173
```

## Secrets (create before the first request, not in code)

The Lambda reads these SecureString parameters at cold start:

```powershell
aws ssm put-parameter --region ap-south-1 --name /taskpilot/demo/sarvam-api-key --type SecureString --value "<your Sarvam key>"
aws ssm put-parameter --region ap-south-1 --name /taskpilot/demo/jwt-secret --type SecureString --value "<random string, 32+ characters>"
```

## Teardown

The table uses `RETAIN`, so deleting the stack keeps user data. To remove everything:

```powershell
npx cdk destroy TaskPilotDemo
aws dynamodb delete-table --region ap-south-1 --table-name taskpilot-demo-data   # only after backing up data
aws ssm delete-parameter --region ap-south-1 --name /taskpilot/demo/sarvam-api-key
aws ssm delete-parameter --region ap-south-1 --name /taskpilot/demo/jwt-secret
```
