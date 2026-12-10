rows = []
try:
    rows.append(measure(8192, 17))
    OUT.write_text(json.dumps({'status':'COMPLETE_FIRST_REQUEST_ONLY','rows':rows}, indent=2))
except Exception as exc:
    OUT.write_text(json.dumps({'status':'STOPPED','error':repr(exc),'rows':rows,
        'physical_requests':PHYSICAL_REQUESTS,'remaining_original_requests':'NEVER_RAN'},indent=2))
    raise
finally:
    record('stop-receipt.json', {'status':'FIRST_REQUEST_ONLY_STOP','physical_requests':PHYSICAL_REQUESTS,
        'wall_seconds_including_setup':time.monotonic()-PROBE_STARTED,'wall_cap_seconds':2400,
        'remaining_original_requests':'NOT_AUTHORIZED','automatic_retries':0,
        'quota_minutes':'UNKNOWN_PENDING_PROVIDER_ACCOUNTING','competition_submissions':0})
    watchdog.cancel()
    server_instance.stop()
