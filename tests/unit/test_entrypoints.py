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
        self.assertTrue(callable(wsgi.application))
        self.assertTrue(hasattr(wsgi.app, "test_client"))

    def test_wsgi_proxy_invokes_flask_wsgi_call(self):
        """Gunicorn uses ``__call__``, not ``__getattr__`` — proxy must delegate WSGI invocations."""
        status_holder = []

        def start_response(status, headers):
            status_holder.append(status)

        environ = {
            "REQUEST_METHOD": "GET",
            "PATH_INFO": "/",
            "SERVER_NAME": "localhost",
            "SERVER_PORT": "80",
            "wsgi.url_scheme": "http",
            "HTTP_HOST": "localhost",
        }
        list(wsgi.application(environ, start_response))
        self.assertTrue(status_holder)
        self.assertTrue(str(status_holder[0]).startswith(("2", "3")))


if __name__ == "__main__":
    unittest.main()
