"""Wait for a Kaggle GPU quota reset, then exit once the live quota shows it (CPU only, read-only; no launches).

  ./.venv-kaggle/Scripts/python.exe -I eval/dev-loop/20261030-friday/wait_reset.py 2026-11-14T00:00:30

Run in the background; its exit is the cue to launch by hand (README procedure). Needs KAGGLE_API_TOKEN.
"""
import datetime as dt
import sys
import time

from kaggle.api.kaggle_api_extended import KaggleApi

RESET = dt.datetime.fromisoformat(sys.argv[1]).replace(tzinfo=dt.timezone.utc)
print(f'{dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M:%S} UTC waiting for {RESET:%Y-%m-%d %H:%M:%S} UTC', flush=True)
while dt.datetime.now(dt.timezone.utc) < RESET:
    time.sleep(min(300, max(1, (RESET - dt.datetime.now(dt.timezone.utc)).total_seconds())))
api = KaggleApi()
api.authenticate()
deadline = time.time() + 3600
while True:
    try:
        q = api.quota_view()
        used = q.gpu_quota.time_used.total_seconds() / 3600
        allowed = q.gpu_quota.total_time_allowed
        print(f'{dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M:%S} UTC gpu used {used:.2f} h, allowed {allowed}, '
              f'refresh {q.quota_refresh_time}', flush=True)
        if used < 1.0:
            print('RESET SEEN', flush=True)
            break
    except Exception as exc:  # transient API failure: keep polling
        print(f'quota check failed: {exc!r}', flush=True)
    if time.time() > deadline:
        print('GAVE UP after 60 min without seeing the reset', flush=True)
        break
    time.sleep(60)
