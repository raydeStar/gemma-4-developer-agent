v4-cov (2026-10-11): bf-verifyskill4 with one instruction change: check_issue.py must assert every case/variant the problem statement names.
Why: 6 of v4's 21 exact-engine failures were 'verify-fix PASS, hidden tests failed'; e.g. fastapi_14356's issue names Query and Header
parameters, the agent's check tested only Query. Other failures: 11 edited but never verified (budget), 4 never edited.
