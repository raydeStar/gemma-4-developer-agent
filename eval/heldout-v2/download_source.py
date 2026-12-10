"""Download the owner-approved SWE-rebench rows at one frozen revision."""
import hashlib
import json
from pathlib import Path
import urllib.request

HERE=Path(__file__).resolve().parent
REVISION='89cdfbab4ab1bd8f5a658bb212d1b63624f4f881'
FILES={'test-00000-of-00002.parquet':'39d4791f12cf5ee2a2e56d47eeef559642a800534ff053e1ae3acab0a0c87067',
       'test-00001-of-00002.parquet':'c50af8bffbfe70fc3a89b2e47825f299bc04c1058318fe2263b7e4857f8193d7',
       'filtered-00000-of-00001.parquet':'b2f037217a849732bf2e9b9d2b59d11561d03b4191a55c3142e1e58248817cfa'}


def main():
    (HERE/'source').mkdir(parents=True,exist_ok=True)
    records=[]
    for name,sha in FILES.items():
        path=HERE/'source'/name
        url=f'https://huggingface.co/datasets/nebius/SWE-rebench/resolve/{REVISION}/data/{name}'
        if path.exists():raise RuntimeError(f'Preserving existing source {path}')
        with urllib.request.urlopen(url,timeout=120) as response,path.open('xb') as output:
            while chunk:=response.read(1024*1024):output.write(chunk)
        actual=hashlib.sha256(path.read_bytes()).hexdigest()
        assert actual==sha,(name,actual)
        records.append({'file':name,'sha256':sha,'bytes':path.stat().st_size,'url':url})
        print('Downloaded and hash-verified',name,flush=True)
    with (HERE/'source/download-receipt.json').open('x') as f:
        json.dump({'dataset':'nebius/SWE-rebench','revision':REVISION,'files':records},f,indent=2)


if __name__=='__main__':main()
