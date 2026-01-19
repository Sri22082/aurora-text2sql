"""
Unit tests for text-to-query conversion module.
"""

import unittest
from unittest.mock import patch, MagicMock
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from text_to_query import (
    check_aws_credentials, get_bedrock_client, get_cached_system_prompt,
    text_to_sql, warmup_services
)


class TestAWSCredentials(unittest.TestCase):
    """Test cases for AWS credential validation."""

    @patch.dict(os.environ, {
        'AWS_ACCESS_KEY_ID': 'test_key',
        'AWS_SECRET_ACCESS_KEY': 'test_secret',
        'AWS_DEFAULT_REGION': 'us-east-1'
    })
    def test_valid_credentials(self):
        """Test credential validation with all required variables."""
        valid, message = check_aws_credentials()
        self.assertTrue(valid)
        self.assertEqual(message, "AWS credentials OK")

    @patch.dict(os.environ, {}, clear=True)
    def test_missing_credentials(self):
        """Test credential validation with missing variables."""
        valid, message = check_aws_credentials()
        self.assertFalse(valid)
        self.assertIn("Missing AWS credentials", message)

    @patch.dict(os.environ, {
        'AWS_ACCESS_KEY_ID': 'test_key',
        'AWS_SECRET_ACCESS_KEY': 'test_secret'
        # Missing AWS_DEFAULT_REGION
    })
    def test_partial_credentials(self):
        """Test credential validation with partial variables."""
        valid, message = check_aws_credentials()
        self.assertFalse(valid)
        self.assertIn("Missing AWS credentials", message)


class TestBedrockClient(unittest.TestCase):
    """Test cases for Bedrock client management."""

    def setUp(self):
        """Reset global client before each test."""
        import text_to_query
        text_to_query._bedrock_client = None

    @patch('text_to_query.boto3.client')
    @patch.dict(os.environ, {
        'AWS_ACCESS_KEY_ID': 'test_key',
        'AWS_SECRET_ACCESS_KEY': 'test_secret',
        'AWS_DEFAULT_REGION': 'us-east-1'
    })
    def test_successful_client_creation(self, mock_boto3_client):
        """Test successful Bedrock client creation."""
        mock_client = MagicMock()
        mock_boto3_client.return_value = mock_client

        client = get_bedrock_client()

        self.assertIsNotNone(client)
        mock_boto3_client.assert_called_once()
        self.assertEqual(client, mock_client)

    @patch('text_to_query.boto3.client')
    def test_client_creation_failure(self, mock_boto3_client):
        """Test Bedrock client creation failure."""
        mock_boto3_client.side_effect = Exception("AWS Error")

        client = get_bedrock_client()

        self.assertIsNone(client)

    @patch('text_to_query.boto3.client')
    def test_client_singleton_pattern(self, mock_boto3_client):
        """Test that client follows singleton pattern."""
        mock_client = MagicMock()
        mock_boto3_client.return_value = mock_client

        client1 = get_bedrock_client()
        client2 = get_bedrock_client()

        self.assertIs(client1, client2)
        mock_boto3_client.assert_called_once()


class TestSystemPrompt(unittest.TestCase):
    """Test cases for system prompt caching."""

    def setUp(self):
        """Reset cached prompt before each test."""
        import text_to_query
        text_to_query._cached_system_prompt = None

    def test_prompt_caching(self):
        """Test that system prompt is cached properly."""
        prompt1 = get_cached_system_prompt()
        prompt2 = get_cached_system_prompt()

        self.assertIsNotNone(prompt1)
        self.assertEqual(prompt1, prompt2)
        self.assertIs(prompt1, prompt2)  # Same object reference

    def test_prompt_content(self):
        """Test that system prompt contains expected content."""
        prompt = get_cached_system_prompt()

        self.assertIn("InsuranceBenefits", prompt)
        self.assertIn("BusinessYear", prompt)
        self.assertIn("StateCode", prompt)
        self.assertIn("PostgreSQL", prompt)
        self.assertIn("CRITICAL INSTRUCTIONS", prompt)


class TestTextToSQL(unittest.TestCase):
    """Test cases for text-to-SQL conversion."""

    def setUp(self):
        """Reset global client before each test."""
        import text_to_query
        text_to_query._bedrock_client = None

    @patch('text_to_query.get_bedrock_client')
    def test_bedrock_client_failure(self, mock_get_client):
        """Test handling of Bedrock client initialization failure."""
        mock_get_client.return_value = None

        sql_query, timing = text_to_sql("Show me all records")

        self.assertIn("AWS Bedrock client initialization failed", sql_query)
        self.assertIn('llm_processing_time', timing)
        self.assertEqual(timing['attempts'], 1)

    @patch('text_to_query.get_bedrock_client')
    def test_successful_sql_generation(self, mock_get_client):
        """Test successful SQL generation with mocked Bedrock response."""
        # Mock Bedrock client and response
        mock_client = MagicMock()
        mock_response = {
            'body': MagicMock()
        }
        mock_response['body'].read.return_value = b'{"content": [{"text": "SELECT * FROM InsuranceBenefits LIMIT 100;"}]}'
        mock_client.invoke_model.return_value = mock_response
        mock_get_client.return_value = mock_client

        sql_query, timing = text_to_sql("Show me all insurance records")

        self.assertEqual(sql_query, "SELECT * FROM InsuranceBenefits LIMIT 100;")
        self.assertIn('llm_processing_time', timing)
        self.assertEqual(timing['attempts'], 1)


class TestWarmupServices(unittest.TestCase):
    """Test cases for service warmup functionality."""

    def setUp(self):
        """Reset global states before each test."""
        import text_to_query
        text_to_query._bedrock_client = None
        text_to_query._cached_system_prompt = None

    @patch('text_to_query.get_bedrock_client')
    @patch('text_to_query.get_cached_system_prompt')
    @patch('connection.test_db_connection')
    def test_successful_warmup(self, mock_db_test, mock_get_prompt, mock_get_client):
        """Test successful warmup of all services."""
        mock_get_client.return_value = MagicMock()
        mock_get_prompt.return_value = "Test prompt"
        mock_db_test.return_value = (True, "DB OK (0.1s)")

        results = warmup_services()

        self.assertTrue(results['bedrock'])
        self.assertTrue(results['prompt'])
        self.assertTrue(results['database'])

    @patch('text_to_query.get_bedrock_client')
    def test_bedrock_warmup_failure(self, mock_get_client):
        """Test warmup when Bedrock client fails."""
        mock_get_client.return_value = None

        results = warmup_services()

        self.assertFalse(results['bedrock'])


if __name__ == '__main__':
    unittest.main()