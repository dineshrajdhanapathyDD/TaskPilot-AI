import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as budgets from 'aws-cdk-lib/aws-budgets';
import * as cloudwatch from 'aws-cdk-lib/aws-cloudwatch';
import * as cwActions from 'aws-cdk-lib/aws-cloudwatch-actions';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as subscriptions from 'aws-cdk-lib/aws-sns-subscriptions';
import { Construct } from 'constructs';

export interface TaskPilotStackProps extends StackProps {
  /** Browser origin allowed to call the API (the frontend). */
  frontendOrigin: string;
  /** Email for alarms and the monthly cost budget. Optional; without it no subscriptions are created. */
  alertEmail?: string;
  /** Monthly cost ceiling for the account, in USD. */
  monthlyBudgetUsd: number;
}

const PROJECT = 'taskpilot';
const ENV_NAME = 'demo';
// Parameter names must match what the Lambda reads in app/lambda_handler.py.
const SARVAM_PARAM = `/${PROJECT}/${ENV_NAME}/sarvam-api-key`;
const JWT_PARAM = `/${PROJECT}/${ENV_NAME}/jwt-secret`;

export class TaskPilotStack extends Stack {
  constructor(scope: Construct, id: string, props: TaskPilotStackProps) {
    super(scope, id, props);

    // Single table for all entities, keyed as in backend/app/storage/base.py.
    const table = new dynamodb.Table(this, 'DataTable', {
      tableName: `${PROJECT}-${ENV_NAME}-data`,
      partitionKey: { name: 'PK', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'SK', type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      // Point-in-time recovery stays off (the default). It adds a per-GB charge.
      removalPolicy: RemovalPolicy.RETAIN, // Keep user data if the stack is deleted.
    });
    table.addGlobalSecondaryIndex({
      indexName: 'GSI1',
      partitionKey: { name: 'GSI1PK', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'GSI1SK', type: dynamodb.AttributeType.STRING },
      projectionType: dynamodb.ProjectionType.ALL,
    });

    const logGroup = new logs.LogGroup(this, 'ApiFunctionLogs', {
      logGroupName: `/aws/lambda/${PROJECT}-${ENV_NAME}-api`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    const fn = new lambda.Function(this, 'ApiFunction', {
      functionName: `${PROJECT}-${ENV_NAME}-api`,
      runtime: lambda.Runtime.PYTHON_3_13,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.lambda_handler.handler',
      // Built by infra/scripts/build-lambda.ps1 for linux/arm64, Python 3.13.
      code: lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'backend', 'build', 'lambda')),
      memorySize: 512,
      // HTTP API integrations time out at 30 s, so the function stays just under that.
      timeout: Duration.seconds(29),
      // Caps concurrent executions so a traffic spike cannot run up compute cost.
      reservedConcurrentExecutions: 10,
      logGroup,
      environment: {
        APP_ENV: 'production',
        STORAGE_BACKEND: 'dynamodb',
        DYNAMODB_TABLE_NAME: table.tableName,
        FRONTEND_ORIGIN: props.frontendOrigin,
        OUTPUT_DIR: '/tmp/outputs', // Lambda's only writable path; tool files do not persist.
        PRISM_ENABLED: 'false',
        SARVAM_API_KEY_PARAM: SARVAM_PARAM,
        JWT_SECRET_PARAM: JWT_PARAM,
      },
    });
    table.grantReadWriteData(fn);

    // Read the two SecureString parameters, and decrypt them with the AWS managed SSM key only.
    fn.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['ssm:GetParameter'],
        resources: [
          this.formatArn({ service: 'ssm', resource: 'parameter', resourceName: SARVAM_PARAM.slice(1) }),
          this.formatArn({ service: 'ssm', resource: 'parameter', resourceName: JWT_PARAM.slice(1) }),
        ],
      }),
    );
    fn.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['kms:Decrypt'],
        resources: ['*'],
        conditions: { StringEquals: { 'kms:ViaService': `ssm.${this.region}.amazonaws.com` } },
      }),
    );

    // HTTP API (not REST): cheaper per request and does not create the account-wide API Gateway
    // logging role that the RoadGuard stack in this account depends on.
    const api = new apigwv2.HttpApi(this, 'HttpApi', {
      apiName: `${PROJECT}-${ENV_NAME}-api`,
      createDefaultStage: false,
      defaultIntegration: new HttpLambdaIntegration('ApiIntegration', fn),
      corsPreflight: {
        allowOrigins: [props.frontendOrigin],
        allowMethods: [
          apigwv2.CorsHttpMethod.GET,
          apigwv2.CorsHttpMethod.POST,
          apigwv2.CorsHttpMethod.PUT,
          apigwv2.CorsHttpMethod.PATCH,
        ],
        allowHeaders: ['Authorization', 'Content-Type'],
        exposeHeaders: ['X-Request-ID'],
        maxAge: Duration.hours(1),
      },
    });

    // "$default" stage: the API root is the URL with no stage prefix in the path.
    // Throttling caps request rate so a flood cannot drive up cost.
    new apigwv2.HttpStage(this, 'DefaultStage', {
      httpApi: api,
      stageName: '$default',
      autoDeploy: true,
      throttle: { rateLimit: 10, burstLimit: 20 },
    });

    // Alarms: Lambda errors and API 5xx responses. Notifications go to a topic, and to email if set.
    const alarmTopic = new sns.Topic(this, 'AlarmTopic', {
      topicName: `${PROJECT}-${ENV_NAME}-alarms`,
    });
    if (props.alertEmail) {
      alarmTopic.addSubscription(new subscriptions.EmailSubscription(props.alertEmail));
    }

    const lambdaErrors = fn.metricErrors({ period: Duration.minutes(5), statistic: 'Sum' });
    new cloudwatch.Alarm(this, 'LambdaErrorsAlarm', {
      alarmName: `${PROJECT}-${ENV_NAME}-lambda-errors`,
      metric: lambdaErrors,
      threshold: 5,
      evaluationPeriods: 1,
      comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
      treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
    }).addAlarmAction(new cwActions.SnsAction(alarmTopic));

    const api5xx = new cloudwatch.Metric({
      namespace: 'AWS/ApiGateway',
      metricName: '5xx',
      dimensionsMap: { ApiId: api.apiId },
      statistic: 'Sum',
      period: Duration.minutes(5),
    });
    new cloudwatch.Alarm(this, 'Api5xxAlarm', {
      alarmName: `${PROJECT}-${ENV_NAME}-api-5xx`,
      metric: api5xx,
      threshold: 5,
      evaluationPeriods: 1,
      comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
      treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
    }).addAlarmAction(new cwActions.SnsAction(alarmTopic));

    // Monthly cost budget for the account. It covers every resource in the account, including
    // other projects, so it is a ceiling for the whole account. Only created with an alert email.
    if (props.alertEmail) {
      new budgets.CfnBudget(this, 'MonthlyCostBudget', {
        budget: {
          budgetName: `${PROJECT}-${ENV_NAME}-monthly-cost`,
          budgetType: 'COST',
          timeUnit: 'MONTHLY',
          budgetLimit: { amount: props.monthlyBudgetUsd, unit: 'USD' },
          costTypes: { includeTax: true, includeSubscription: true, useBlended: false },
        },
        notificationsWithSubscribers: [
          {
            notification: {
              notificationType: 'ACTUAL',
              comparisonOperator: 'GREATER_THAN',
              threshold: 80,
              thresholdType: 'PERCENTAGE',
            },
            subscribers: [{ subscriptionType: 'EMAIL', address: props.alertEmail }],
          },
          {
            notification: {
              notificationType: 'FORECASTED',
              comparisonOperator: 'GREATER_THAN',
              threshold: 100,
              thresholdType: 'PERCENTAGE',
            },
            subscribers: [{ subscriptionType: 'EMAIL', address: props.alertEmail }],
          },
        ],
      });
    }

    new CfnOutput(this, 'ApiUrl', { value: api.apiEndpoint, description: 'Base URL of the TaskPilot API' });
    new CfnOutput(this, 'TableName', { value: table.tableName });
    new CfnOutput(this, 'FunctionName', { value: fn.functionName });
  }
}
