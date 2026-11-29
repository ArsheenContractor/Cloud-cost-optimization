import unittest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from firebase_admin import auth

# Set environment variables for testing before importing the app
import os
os.environ["FIREBASE_PROJECT_ID"] = "test-project"
os.environ["FIREBASE_CLIENT_EMAIL"] = "test-email@test.com"
os.environ["FIREBASE_PRIVATE_KEY"] = "test-private-key"
os.environ["APP_ENV"] = "development"

# Import app after environment configuration
from app.main import app
from app.database import SessionLocal
from app.models import AuthorizedUser

class TestAuthentication(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        # Ensure test database contains needed test records
        cls.db = SessionLocal()
        
        # Clean up any potential leftover mock users first
        cls.db.query(AuthorizedUser).filter(
            AuthorizedUser.email.in_(["inactive@gmail.com", "stranger@gmail.com"])
        ).delete(synchronize_session=False)
        
        # Add an inactive user to test 403 Forbidden status check
        inactive_user = AuthorizedUser(
            email="inactive@gmail.com",
            role="Viewer",
            status="Inactive"
        )
        cls.db.add(inactive_user)
        cls.db.commit()

    @classmethod
    def tearDownClass(cls):
        # Clean up added test records
        cls.db.query(AuthorizedUser).filter(
            AuthorizedUser.email == "inactive@gmail.com"
        ).delete(synchronize_session=False)
        cls.db.commit()
        cls.db.close()

    def test_health_check_remains_public(self):
        """Verify that the health check endpoint is unprotected and returns 200."""
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "healthy")

    def test_protected_route_missing_token(self):
        """Verify that accessing protected route without a Bearer header returns 401 or 403."""
        response = self.client.get("/instances")
        self.assertIn(response.status_code, [401, 403])
        self.assertIn("Not authenticated", response.json()["detail"])


    @patch("app.auth.dependencies.auth.verify_id_token")
    def test_protected_route_expired_token(self, mock_verify):
        """Verify that expired Firebase token returns 401 Unauthorized."""
        # Mock auth.verify_id_token to raise ExpiredIdTokenError
        mock_verify.side_effect = auth.ExpiredIdTokenError("Token expired", None)
        
        response = self.client.get(
            "/instances", 
            headers={"Authorization": "Bearer expired-token"}
        )
        self.assertEqual(response.status_code, 401)
        self.assertIn("expired", response.json()["detail"].lower())

    @patch("app.auth.dependencies.auth.verify_id_token")
    def test_protected_route_invalid_token(self, mock_verify):
        """Verify that invalid Firebase token returns 401 Unauthorized."""
        mock_verify.side_effect = auth.InvalidIdTokenError("Token invalid", None)
        
        response = self.client.get(
            "/instances", 
            headers={"Authorization": "Bearer invalid-token"}
        )
        self.assertEqual(response.status_code, 401)
        self.assertIn("invalid", response.json()["detail"].lower())

    @patch("app.auth.dependencies.auth.verify_id_token")
    def test_protected_route_unauthorized_email(self, mock_verify):
        """Verify that email not in authorized_users table returns 403 Forbidden."""
        mock_verify.return_value = {"email": "stranger@gmail.com"}
        
        response = self.client.get(
            "/instances", 
            headers={"Authorization": "Bearer stranger-token"}
        )
        self.assertEqual(response.status_code, 403)
        self.assertIn("not authorized", response.json()["detail"].lower())

    @patch("app.auth.dependencies.auth.verify_id_token")
    def test_protected_route_inactive_email(self, mock_verify):
        """Verify that inactive user in authorized_users table returns 403 Forbidden."""
        mock_verify.return_value = {"email": "inactive@gmail.com"}
        
        response = self.client.get(
            "/instances", 
            headers={"Authorization": "Bearer inactive-token"}
        )
        self.assertEqual(response.status_code, 403)
        self.assertIn("inactive", response.json()["detail"].lower())

    @patch("app.auth.dependencies.auth.verify_id_token")
    def test_protected_route_authorized_active_user(self, mock_verify):
        """Verify that an active authorized user can access protected route successfully."""
        # arsheencontractor26@gmail.com is seeded in DB migration
        mock_verify.return_value = {"email": "arsheencontractor26@gmail.com"}
        
        response = self.client.get(
            "/instances", 
            headers={"Authorization": "Bearer valid-token"}
        )
        # Note: Depending on AWS config mock mode, it could return 200 or 500,
        # but the request should bypass authentication successfully (i.e. status != 401/403)
        self.assertNotIn(response.status_code, [401, 403])

    @patch("app.auth.dependencies.auth.verify_id_token")
    def test_protected_route_navyachandukar_authorized(self, mock_verify):
        """Verify navyachandukar@gmail.com is authorized and active."""
        mock_verify.return_value = {"email": "navyachandukar@gmail.com"}
        response = self.client.get(
            "/instances", 
            headers={"Authorization": "Bearer valid-token"}
        )
        self.assertNotIn(response.status_code, [401, 403])

if __name__ == "__main__":
    unittest.main()
