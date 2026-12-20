import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.config.settings import _load_local_env_file


class LocalEnvironmentFileTests(unittest.TestCase):
    def test_env_file_loads_plain_assignments_and_does_not_override_process_environment(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / ".env"
            path.write_text(
                "# comment\nFARMW_TEST_ONE=hello\nFARMW_TEST_TWO=\"two words\"\nFARMW_TEST_THREE='three'\nINVALID_LINE\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"FARMW_TEST_TWO": "process-value"}, clear=False):
                os.environ.pop("FARMW_TEST_ONE", None)
                os.environ.pop("FARMW_TEST_THREE", None)
                _load_local_env_file(path)
                self.assertEqual(os.environ["FARMW_TEST_ONE"], "hello")
                self.assertEqual(os.environ["FARMW_TEST_TWO"], "process-value")
                self.assertEqual(os.environ["FARMW_TEST_THREE"], "three")


if __name__ == "__main__":
    unittest.main()
