"""Synthetic fixtures: prove protected bodies are skipped and history survives."""
from collections import Counter
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import convert_openhands
from source_intake import eligible_source_rows, source_header


class SourceIntakeTests(unittest.TestCase):
    def test_reserved_bad_body_is_not_parsed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'source.jsonl'
            good = dict(trajectory_id='good', instance_id='allowed', repo='fixture/repo', trajectory=[], model_patch='fixture')
            p.write_bytes(b'{"trajectory_id":"bad", "instance_id":"reserved", "repo":"fixture/repo", "trajectory":INVALID_JSON_BODY}\n'
                          + json.dumps(good).encode() + b'\n')
            reasons = Counter()
            with patch('source_intake.is_heldout', return_value=False):
                result = list(eligible_source_rows(p, reasons, banned={'reserved'}))
            self.assertEqual(result, [good])
            self.assertEqual(reasons['reserved training metadata'], 1)

    def test_repository_reservation_is_checked_from_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'source.jsonl'
            p.write_bytes(b'{"trajectory_id":"id", "instance_id":"new", "repo":"reserved/repo", "trajectory":INVALID_JSON_BODY}\n')
            reasons = Counter()
            with patch('source_intake.is_heldout', side_effect=lambda h: h['repo'] == 'reserved/repo'):
                self.assertEqual(list(eligible_source_rows(p, reasons, banned=set())), [])
            self.assertEqual(reasons['reserved training metadata'], 1)

    def test_unknown_metadata_layout_is_not_guessed(self):
        for line in (b'{"trajectory":[]}',
                     b'{"trajectory_id":"", "instance_id":"a", "repo":"b", "trajectory":[]}'):
            with self.assertRaises(ValueError):
                source_header(line)

    def test_existing_output_is_rejected_before_opening_any_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'prior.jsonl'
            target.write_bytes(b'preserved original evidence\n')
            argv = ['convert_openhands.py', '--out', str(target), '--in', 'does-not-exist.jsonl']
            with patch.object(sys, 'argv', argv), patch.object(convert_openhands, 'fixed_sections', side_effect=AssertionError('must not read template')):
                with self.assertRaisesRegex(SystemExit, 'Output already exists'):
                    convert_openhands.main()
            self.assertEqual(target.read_bytes(), b'preserved original evidence\n')

    def test_full_cli_skips_reserved_invalid_body_and_reports_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prompt = root / 'submissions/bf-tools36/prompts/system.md'
            prompt.parent.mkdir(parents=True)
            prompt.write_text('synthetic system prompt', encoding='utf-8')
            source, target = root / 'source.jsonl', root / 'new-version.jsonl'
            source.write_bytes(b'{"trajectory_id":"bad", "instance_id":"reserved", "repo":"fixture/repo", "trajectory":INVALID_BODY}\n')
            argv = ['convert_openhands.py', '--in', str(source), '--out', str(target)]
            output = io.StringIO()
            with patch.object(sys, 'argv', argv), patch.object(convert_openhands, 'ROOT', root), \
                 patch.object(convert_openhands, 'fixed_sections', return_value='synthetic sections'), \
                 patch.object(convert_openhands, 'Converter', side_effect=AssertionError('reserved body reached conversion')), \
                 patch('source_intake.competition_exclusions', return_value={'reserved'}), redirect_stdout(output):
                convert_openhands.main()
            result = json.loads(output.getvalue())
            self.assertEqual(result['converted'], 0)
            self.assertEqual(result['rejected']['reserved training metadata'], 1)
            self.assertEqual(target.read_bytes(), b'')


if __name__ == '__main__':
    unittest.main()
