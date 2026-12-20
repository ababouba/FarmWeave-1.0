"""Ensure importing the conventional WSGI entry point has no DB startup side effects."""
from __future__ import annotations

import unittest
from unittest.mock import patch

import app.api.application as application_module
from app.api.application import LazyFarmWeaveApplication


class LazyWSGIApplicationTests(unittest.TestCase):
    def test_module_wsgi_entry_point_is_lazy_on_import(self):
        self.assertIsInstance(application_module.application, LazyFarmWeaveApplication)
        self.assertIsNone(application_module.application._instance)

    def test_lazy_wsgi_entry_point_constructs_only_one_instance(self):
        proxy = LazyFarmWeaveApplication()
        fake = object()
        with patch.object(application_module, "FarmWeaveApplication", return_value=fake) as factory:
            self.assertIs(proxy._get_instance(), fake)
            self.assertIs(proxy._get_instance(), fake)
            factory.assert_called_once_with(auth_required=application_module.settings.AUTH_REQUIRED)


if __name__ == "__main__":
    unittest.main()
