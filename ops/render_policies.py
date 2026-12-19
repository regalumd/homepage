#!/usr/bin/env python3
"""Generate narrowly scoped policies. This script makes no AWS changes."""
import argparse
import json
import re
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('--account', required=True)
parser.add_argument('--instance', required=True)
parser.add_argument('--subject-prefix', required=True, help='sub_claim_prefix from GitHub OIDC customization API')
parser.add_argument('--region', default='us-east-2')
parser.add_argument('--output', required=True)
args = parser.parse_args()
if not re.fullmatch(r'\d{12}', args.account) or not re.fullmatch(r'i-[0-9a-f]+', args.instance):
    parser.error('Invalid account or instance')
if not re.fullmatch(r'repo:regalumd(?:@\d+)?/homepage(?:@\d+)?', args.subject_prefix):
    parser.error('Use the exact repository subject prefix, not a wildcard')
root = Path(args.output)
root.mkdir(parents=True, exist_ok=True)
trust = {
    'Version': '2012-10-17',
    'Statement': [{'Effect': 'Allow', 'Principal': {'Federated': f'arn:aws:iam::{args.account}:oidc-provider/token.actions.githubusercontent.com'},
                   'Action': 'sts:AssumeRoleWithWebIdentity',
                   'Condition': {'StringEquals': {'token.actions.githubusercontent.com:aud': 'sts.amazonaws.com',
                                                  'token.actions.githubusercontent.com:sub': args.subject_prefix + ':environment:production'}}}]
}
policy = {
    'Version': '2012-10-17',
    'Statement': [
        {'Sid': 'OnlyWebsiteCommandOnWebsiteHost', 'Effect': 'Allow', 'Action': 'ssm:SendCommand',
         'Resource': [f'arn:aws:ssm:{args.region}:{args.account}:document/RegalWebsiteDeploy',
                      f'arn:aws:ec2:{args.region}:{args.account}:instance/{args.instance}']},
        {'Sid': 'PollKnownCommandId', 'Effect': 'Allow', 'Action': 'ssm:GetCommandInvocation', 'Resource': '*'}
    ]
}
for name, data in [('trust.json', trust), ('permissions.json', policy)]:
    (root / name).write_text(json.dumps(data, indent=2) + '\n')
print('Generated trust.json and permissions.json; no AWS resources changed.')
