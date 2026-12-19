#!/usr/bin/env python3
"""Invoke only the website document; report bounded output in GitHub Actions."""
import argparse
import json
import os
import re
import subprocess
import time


def aws(*args):
    result = subprocess.run(['aws', '--region', os.environ['AWS_REGION'], *args, '--output', 'json'], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip())
    return json.loads(result.stdout)


def command(action, release='', checksum=''):
    params = {'Action': [action], 'Release': [release], 'Checksum': [checksum]}
    result = aws('ssm', 'send-command', '--instance-ids', os.environ['WEBSITE_INSTANCE_ID'],
                 '--document-name', 'RegalWebsiteDeploy', '--document-version', '1',
                 '--timeout-seconds', '120', '--parameters', json.dumps(params),
                 '--comment', 'REGAL website deployment')
    command_id = result['Command']['CommandId']
    print('SSM command: ' + command_id, flush=True)
    deadline = time.monotonic() + 480
    while time.monotonic() < deadline:
        time.sleep(5)
        try:
            result = aws('ssm', 'get-command-invocation', '--command-id', command_id,
                         '--instance-id', os.environ['WEBSITE_INSTANCE_ID'])
        except RuntimeError as error:
            if 'InvocationDoesNotExist' in str(error):
                continue
            raise
        if result['Status'] in {'Pending', 'InProgress', 'Delayed'}:
            continue
        print(result.get('StandardOutputContent', ''))
        print(result.get('StandardErrorContent', ''))
        if result['Status'] != 'Success':
            raise RuntimeError('SSM command failed: ' + result['Status'])
        match = re.search(r'^ACTIVE_RELEASE=(site-[0-9a-f]{40}-[0-9]+-[0-9]+)$', result.get('StandardOutputContent', ''), re.M)
        if not match:
            raise RuntimeError('Server did not return a valid release identity')
        if os.environ.get('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
                f.write('release=' + match[1] + '\n')
        return match[1]
    raise TimeoutError('SSM did not finish within eight minutes. The server recovery timer protects unconfirmed deployments.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['deploy', 'confirm', 'abort', 'previous', 'status'])
    parser.add_argument('--release', default='')
    parser.add_argument('--checksum', default='')
    args = parser.parse_args()
    command(args.action, args.release, args.checksum)
