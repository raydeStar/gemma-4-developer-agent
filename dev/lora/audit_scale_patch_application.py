"""Pinned source inspection and one synthetic partial-patch outcome. No task run."""
import ast
import asyncio
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

import requests

ROOT=Path(__file__).resolve().parents[2]
DOCS=ROOT/'eval/lora/recovery-review-20261012/prospective-roster/source-environment-docs'
COMMIT='b38414e5dc9c7c51f2ec48318b718af0c8852060'
PATH='aweagent/core/runtime/protocol.py'


class FixtureResult:
    def __init__(self,stdout='',stderr='',exit_code=1):
        self.stdout=stdout;self.stderr=stderr;self.exit_code=exit_code
    @property
    def success(self):return self.exit_code==0


def main():
    tree=json.loads((DOCS/'upstream-tree.json').read_text())
    binding=next(item for item in tree['tree'] if item['path']==PATH)
    url='https://raw.githubusercontent.com/AweAI-Team/AweAgent/'+COMMIT+'/'+PATH
    response=requests.get(url,timeout=30);response.raise_for_status();body=response.content
    if len(body)>262144:raise ValueError('Source size exceeds cap')
    blob=hashlib.sha1(b'blob '+str(len(body)).encode()+b'\0'+body).hexdigest()
    if blob!=binding['sha']:raise ValueError('Pinned upstream blob differs')
    destination=DOCS/'aweagent__core__runtime__protocol.py'
    with destination.open('xb') as stream:stream.write(body)
    parsed=ast.parse(body)
    cls=next(node for node in parsed.body if isinstance(node,ast.ClassDef) and node.name=='RuntimeSession')
    method=next(node for node in cls.body if isinstance(node,ast.AsyncFunctionDef) and node.name=='apply_patch')
    namespace={'ExecutionResult':FixtureResult}
    exec(compile(ast.Module(body=[method],type_ignores=[]),str(destination),'exec'),namespace)
    calls=[]
    class FakeSession:
        async def upload_file(self,path,content):
            if content!=b'synthetic patch':raise ValueError('Unexpected fixture input')
        async def execute(self,command,cwd):
            calls.append({'strategy':command,'exit_code':1})
            return FixtureResult(stderr='Synthetic rejected hunk; no complete application',exit_code=1)
    result=asyncio.run(namespace['apply_patch'](FakeSession(),'/synthetic','synthetic patch'))
    if result.exit_code!=0 or len(calls)!=4:raise AssertionError('Pinned behavior differs from inspected source')
    receipt={'at_utc':datetime.now(timezone.utc).isoformat(),'state':'UPSTREAM_PARTIAL_PATCH_SUCCESS_REPRODUCED_SYNTHETICALLY',
        'source_url':url,'source_commit':COMMIT,'git_blob_sha1':blob,'sha256':hashlib.sha256(body).hexdigest(),
        'method':'Unmodified apply_patch AST extracted from verified pinned source; fake session returns exit1 for every strategy.',
        'strategies':calls,'upstream_final_exit_code':result.exit_code,
        'our_required_result':'Reject incomplete patch application; do not convert --reject exit1 into success.',
        'historical_invalid_label_rate_established':False,'cause_of_lora_regression_established':False,
        'task_patch_bytes_used':0,'containers_started':0,'inference_calls':0}
    with (DOCS/'patch-application-audit-20261012.json').open('x') as stream:
        json.dump(receipt,stream,indent=2);stream.write('\n')
    print(json.dumps({'state':receipt['state'],'failed_strategies':len(calls),'reported_exit':result.exit_code,
                      'task_patch_bytes_used':0,'historical_invalid_label_rate_established':False}))


if __name__=='__main__':main()
