"""One modest CPU observer, bounded to15minutes; never uploads or launches."""
import json
from pathlib import Path
import time
import observe_submission


def main():
    deadline=time.monotonic()+900
    folder=Path(__file__).parent/'observations'
    while time.monotonic()<deadline:
        observe_submission.main()
        latest=max(folder.glob('*.json'),key=lambda p:p.name)
        row=json.loads(latest.read_bytes())
        assert row['submission_ref']=='56920172'
        if row['terminal']:
            print('Terminal receipt captured; no second envelope leaves the pantry.',flush=True)
            return
        time.sleep(min(60,max(0,deadline-time.monotonic())))
    print('Bounded observation ended; this is not a job termination or retry authorization.',flush=True)


if __name__=='__main__':
    main()
