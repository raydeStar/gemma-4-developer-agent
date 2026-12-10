"""Synthetic checks for metadata projection before touching remote task data."""
import unittest
import pyarrow as pa
from find_oswe_replay_identity import COLUMNS, identity_rows


class ProjectedFile:
    def __init__(self):
        self.schema_arrow = pa.schema([(name, pa.int32() if name == 'resolved' else pa.string())
                                       for name in COLUMNS] + [('messages', pa.string())])
        self.num_row_groups = 2
        self.calls = []

    def read_row_group(self, group, *, columns, use_threads):
        self.calls.append((group, columns, use_threads))
        if columns != list(COLUMNS):
            raise AssertionError('Body column requested')
        return pa.table({name: [1 if name == 'resolved' else f'{name}-{group}'] for name in columns})


class MetadataProjectionTests(unittest.TestCase):
    def test_only_allowlisted_columns_and_stable_offsets(self):
        source = ProjectedFile()
        rows = list(identity_rows(source))
        self.assertEqual([item[:3] for item in rows], [(0, 0, 0), (1, 0, 1)])
        self.assertEqual(source.calls, [(0, list(COLUMNS), False), (1, list(COLUMNS), False)])
        self.assertTrue(all(set(item[3]) == set(COLUMNS) for item in rows))

    def test_nested_identity_field_stops_before_data_read(self):
        source = ProjectedFile()
        source.schema_arrow = source.schema_arrow.set(0, pa.field('instance_id', pa.struct([('body', pa.string())])))
        with self.assertRaises(ValueError):
            list(identity_rows(source))
        self.assertEqual(source.calls, [])

    def test_missing_identity_field_stops_before_data_read(self):
        source = ProjectedFile()
        source.schema_arrow = source.schema_arrow.remove(0)
        with self.assertRaises(KeyError):
            list(identity_rows(source))
        self.assertEqual(source.calls, [])


if __name__ == '__main__':
    unittest.main()
