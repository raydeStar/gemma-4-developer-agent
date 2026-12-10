"""Read-only closeout: prove the private registration kernel has finished."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiGetKernelRequest
out=Path(__file__).resolve().parent
api=KaggleApi();api.authenticate()
ref='raydestar/new-benchmark-task-c94ac'
with api.build_kaggle_client() as c:
    req=ApiGetKernelRequest();req.user_name='raydestar';req.kernel_slug=ref.split('/')[1]
    kernel=c.kernels.kernels_api_client.get_kernel(req).to_dict()
    quota=c.models.model_proxy_api_client.get_model_proxy_quotas().to_dict()
status=api.kernels_status(ref).to_dict()
receipt={'at_utc':datetime.now(timezone.utc).isoformat(),'kernel_ref':ref,'status':status,'metadata':kernel['metadata'],'source_blob_sha256':hashlib.sha256(json.dumps(kernel['blob'],sort_keys=True).encode()).hexdigest(),'quota':quota,'inference_dispatched':False}
with (out/'remote-closeout.json').open('x') as f:json.dump(receipt,f,indent=2,default=str)
print(json.dumps({'kernel_ref':ref,'status':status,'quota':quota}))
