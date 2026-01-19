"""
Unit tests for database connection module.
"""

import unittest
from unittest.mock import patch, MagicMock
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from connection import DatabaseConnection, execute_query, test_db_connection


class TestDatabaseConnection(unittest.TestCase):
    """Test cases for DatabaseConnection singleton class."""

    def setUp(self):
        """Reset singleton instance before each test."""
        DatabaseConnection._instance = None
        DatabaseConnection._connection = None

    @patch('connection.psycopg2.connect')
    def test_singleton_pattern(self, mock_connect):
        """Test that DatabaseConnection follows singleton pattern."""
        mock_conn = MagicMock()
        mock_connect.return_value = mock_conn

        # Create first instance
        db1 = DatabaseConnection()
        db1.get_connection()

        # Create second instance
        db2 = DatabaseConnection()

        # Should be the same instance
        self.assertIs(db1, db2)
        self.assertIs(db1.get_connection(), db2.get_connection())

    @patch('connection.psycopg2.connect')
    def test_connection_creation(self, mock_connect):
        """Test successful database connection creation."""
        mock_conn = MagicMock()
        mock_conn.closed = False
        mock_connect.return_value = mock_conn

        db = DatabaseConnection()
        conn = db.get_connection()

        self.assertIsNotNone(conn)
        mock_connect.assert_called_once()

    def test_connection_closure(self):
        """Test connection closure functionality."""
        db = DatabaseConnection()
        # Set a mock connection
        mock_conn = MagicMock()
        mock_conn.closed = False
        db._connection = mock_conn

        db.close_connection()

        mock_conn.close.assert_called_once()
        self.assertIsNone(db._connection)


class TestExecuteQuery(unittest.TestCase):
    """Test cases for execute_query function."""

    def setUp(self):
        """Reset database instance before each test."""
        DatabaseConnection._instance = None
        DatabaseConnection._connection = None

    @patch('connection.DatabaseConnection')
    def test_successful_query_execution(self, mock_db_class):
        """Test successful SQL query execution."""
        # Mock database connection and cursor
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_conn.cursor.return_value = mock_cursor
        mock_cursor.description = [('id',), ('name',)]
        mock_cursor.fetchall.return_value = [(1, 'test'), (2, 'test2')]

        mock_db = MagicMock()
        mock_db.get_connection.return_value = mock_conn
        mock_db_class.return_value = mock_db

        results, columns, error, timing = execute_query("SELECT * FROM test")

        self.assertIsNone(error)
        self.assertEqual(len(results), 2)
        self.assertEqual(columns, ['id', 'name'])
        self.assertIn('db_execution_time', timing)

    @patch('connection.DatabaseConnection')
    def test_query_execution_with_error(self, mock_db_class):
        """Test query execution that results in database error."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_conn.cursor.return_value = mock_cursor
        mock_cursor.execute.side_effect = Exception("Database error")

        mock_db = MagicMock()
        mock_db.get_connection.return_value = mock_conn
        mock_db_class.return_value = mock_db

        results, columns, error, timing = execute_query("SELECT * FROM test")

        self.assertIsNotNone(error)
        self.assertEqual(results, [])
        self.assertEqual(columns, [])
        self.assertIn('db_execution_time', timing)


class TestTestDbConnection(unittest.TestCase):
    """Test cases for test_db_connection function."""

    def setUp(self):
        """Reset database instance before each test."""
        DatabaseConnection._instance = None
        DatabaseConnection._connection = None

    @patch('connection.execute_query')
    def test_successful_connection_test(self, mock_execute_query):
        """Test successful database connection test."""
        mock_execute_query.return_value = ([(1,)], ['health_check'], None, {'db_execution_time': 0.1})

        healthy, message = test_db_connection()

        self.assertTrue(healthy)
        self.assertIn('DB OK', message)

    @patch('connection.execute_query')
    def test_failed_connection_test(self, mock_execute_query):
        """Test failed database connection test."""
        mock_execute_query.return_value = (None, [], 'Connection failed', {'db_execution_time': 0.1})

        healthy, message = test_db_connection()

        self.assertFalse(healthy)
        self.assertIn('DB Error', message)


if __name__ == '__main__':
    unittest.main()