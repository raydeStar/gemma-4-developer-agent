"""A base build must not smuggle unrelated wheel code into the snapshot."""
import unittest
from base_build_artifacts import generated_members


class BaseBuildTests(unittest.TestCase):
    def test_only_exact_declared_version_module_is_admitted(self):
        self.assertEqual(generated_members('asdf', ['asdf/_version.py', 'asdf/core.py',
                                                  'asdf/tests/test_core.py', '../asdf/_version.py']),
                         ['asdf/_version.py'])
        for names in [[], ['other/_version.py'], ['asdf/_version.py', 'asdf/_version.py']]:
            with self.assertRaises(RuntimeError): generated_members('asdf', names)


if __name__ == '__main__': unittest.main()
