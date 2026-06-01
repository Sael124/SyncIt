import unittest

from app_core.email_delivery import smtp_configured, smtp_status_message


class EmailDeliveryTests(unittest.TestCase):
    def test_smtp_status_when_not_configured(self):
        self.assertIn("SMTP not configured", smtp_status_message())


if __name__ == "__main__":
    unittest.main()
