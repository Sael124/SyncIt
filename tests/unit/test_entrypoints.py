import unittest

import main
import wsgi


class EntrypointTests(unittest.TestCase):
    def test_main_exports_flask_app(self):
        self.assertIsNotNone(main.app)
        self.assertTrue(callable(main.get_app))
        self.assertTrue(hasattr(main.get_app(), "test_client"))

    def test_main_default_port_constant(self):
        self.assertEqual(main._DEFAULT_PORT, 8001)

    def test_wsgi_application_alias_points_to_app(self):
        self.assertIs(wsgi.application, wsgi.app)
        self.assertTrue(hasattr(wsgi.app, "test_client"))


if __name__ == "__main__":
    unittest.main()
