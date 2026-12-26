#!/usr/bin/env node
import * as cdk from 'aws-cdk-lib';
import { TaskPilotStack } from '../lib/taskpilot-stack';

const app = new cdk.App();

// Context values, set with -c on the CDK command line:
//   cdk diff -c frontendOrigin=http://localhost:5173 -c alertEmail=you@example.com
const frontendOrigin: string = app.node.tryGetContext('frontendOrigin') ?? 'http://localhost:5173';
const alertEmail: string | undefined = app.node.tryGetContext('alertEmail');

const stack = new TaskPilotStack(app, 'TaskPilotDemo', {
  // Account comes from the active AWS credentials. Region is fixed to Mumbai.
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: 'ap-south-1' },
  frontendOrigin,
  alertEmail,
  monthlyBudgetUsd: 5,
});

cdk.Tags.of(stack).add('Project', 'TaskPilotAI');
cdk.Tags.of(stack).add('Environment', 'demo');
cdk.Tags.of(stack).add('Owner', 'dines');
cdk.Tags.of(stack).add('ManagedBy', 'cdk');
