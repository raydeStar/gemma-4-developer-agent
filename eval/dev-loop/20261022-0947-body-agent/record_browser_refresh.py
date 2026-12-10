"""Record this turn's authenticated, read-only resource observations."""
from datetime import datetime,timezone
import json
from pathlib import Path
out=Path(__file__).resolve().parent
record={'at_utc':datetime.now(timezone.utc).isoformat(),'source':'Authenticated browser UI, read-only; no runtimes connected',
'colab':{'available_cu':186.98,'active_sessions':0,'usage_rate_cu_per_hour':0,'notebook_connected':False},
'google_cloud':{'period':'2026-10-01 through 2026-10-22','compute_engine_gross_usd':88.96,'vertex_ai_gross_usd':25.56,'gross_usd':114.52,'savings_usd':114.52,'net_usd':0,'active_credits':[{'name':'Free Trial','remaining_usd':171.04,'expiry':'2027-01-15'},{'name':'Developer Program premium monthly','remaining_usd':40,'expiry':'2027-10-16'}],'remaining_credits_usd':211.04,'expired_credits_excluded':True},
'caveat':'Billing and credits may update at different times; no exact reconciliation with the separate Vertex experiment ledger is asserted.'}
with (out/'browser-resource-refresh.json').open('x') as f:json.dump(record,f,indent=2)
print('Resource observations saved; the accounts remain separate.')
