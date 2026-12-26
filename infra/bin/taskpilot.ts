#!/usr/bin/env node
import * as cdk from 'aws-cdk-lib';
import { TaskPilotFrontendStack } from '../lib/frontend-stack';
import { TaskPilotStack } from '../lib/taskpilot-stack';

const app = new cdk.App();

// Context values, set with -c on the CDK command line:
//   cdk diff -c alertEmail=you@example.com
const alertEmail: string | undefined = app.node.tryGetContext('alertEmail');
const env = { account: process.env.CDK_DEFAULT_ACCOUNT, region: 'ap-south-1' };

// Frontend first. The backend allows only this site's origin for CORS, so the backend stack
// reads the origin from the frontend stack's distribution.
const frontend = new TaskPilotFrontendStack(app, 'TaskPilotFrontend', { env });

const stack = new TaskPilotStack(app, 'TaskPilotDemo', {
  env,
  frontendOrigin: `https://${frontend.distribution.distributionDomainName}`,
  alertEmail,
  monthlyBudgetUsd: 5,
});

for (const target of [frontend, stack]) {
  cdk.Tags.of(target).add('Project', 'TaskPilotAI');
  cdk.Tags.of(target).add('Environment', 'demo');
  cdk.Tags.of(target).add('Owner', 'dines');
  cdk.Tags.of(target).add('ManagedBy', 'cdk');
}
