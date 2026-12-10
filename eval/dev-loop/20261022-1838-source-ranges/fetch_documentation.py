"""Fetch exactly one official public harness document, never task content."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent


def main():
    from kaggle.api.kaggle_api_extended import KaggleApi
    from kagglesdk.competitions.types.competition_api_service import ApiDownloadDataFileRequest
    destination = OUT/'official-HARNESS_README.md'
    assert not destination.exists()
    receipt = {'created_utc': datetime.now(timezone.utc).isoformat(),
               'competition': 'gemma-4-developer-agent', 'file': 'HARNESS_README.md',
               'model_calls': 0, 'task_files_accessed': 0}
    try:
        api = KaggleApi(); api.authenticate()
        with api.build_kaggle_client() as kaggle:
            request = ApiDownloadDataFileRequest()
            request.competition_name = 'gemma-4-developer-agent'
            request.file_name = 'HARNESS_README.md'
            response = kaggle.competitions.competition_api_client.download_data_file(request)
            api.download_file(response, str(destination), kaggle.http_client(), quiet=True, resume=False)
        receipt.update(state='DOWNLOADED', bytes=destination.stat().st_size,
                       sha256=hashlib.sha256(destination.read_bytes()).hexdigest())
    except Exception as exc:
        # Credentials and signed URLs have no place on the silver tray.
        receipt.update(state='UNAVAILABLE', error_type=type(exc).__name__,
                       http_status=getattr(getattr(exc, 'response', None), 'status_code', None))
    with (OUT/'documentation-receipt.json').open('x', encoding='utf-8') as handle:
        json.dump(receipt, handle, indent=2)
    print(json.dumps(receipt))


if __name__ == '__main__':
    main()
