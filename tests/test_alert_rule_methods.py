"""Test alert rule-related methods"""

import pytest
import responses
import time
from unittest.mock import Mock, patch
from jupiterone.client import JupiterOneClient
from jupiterone.errors import JupiterOneApiError


class TestAlertRuleMethods:
    """Test alert rule-related methods"""

    def setup_method(self):
        """Set up test fixtures"""
        self.client = JupiterOneClient(account="test-account", token="test-token")

    @patch('requests.Session.post')
    def test_list_alert_rules(self, mock_post):
        """Test list_alert_rules method"""
        # Mock first page response
        first_response = Mock()
        first_response.json.return_value = {
            "data": {
                "listRuleInstances": {
                    "questionInstances": [{"id": "rule-1", "name": "Test Rule"}],
                    "pageInfo": {
                        "hasNextPage": True,
                        "endCursor": "cursor-1"
                    }
                }
            }
        }
        
        # Mock second page response
        second_response = Mock()
        second_response.json.return_value = {
            "data": {
                "listRuleInstances": {
                    "questionInstances": [{"id": "rule-2", "name": "Test Rule 2"}],
                    "pageInfo": {
                        "hasNextPage": False,
                        "endCursor": None
                    }
                }
            }
        }
        
        mock_post.side_effect = [first_response, second_response]

        result = self.client.list_alert_rules()

        assert len(result) == 2
        assert result[0]["id"] == "rule-1"
        assert result[1]["id"] == "rule-2"
        assert mock_post.call_count == 2

    @patch('requests.Session.post')
    def test_get_alert_rule_details_found(self, mock_post):
        """Test get_alert_rule_details method - rule found with a single by-id request"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": {
                "questionRuleInstance": {"id": "rule-1", "name": "Test Rule", "deleted": False}
            }
        }
        mock_post.return_value = mock_response

        result = self.client.get_alert_rule_details(rule_id="rule-1")

        assert result["id"] == "rule-1"
        assert result["name"] == "Test Rule"
        assert mock_post.call_count == 1
        payload = mock_post.call_args.kwargs["json"]
        assert "questionRuleInstance(id: $id)" in payload["query"]
        assert payload["variables"] == {"id": "rule-1"}

    @patch('requests.Session.post')
    def test_get_alert_rule_details_not_found(self, mock_post):
        """Test get_alert_rule_details method - API reports the rule does not exist"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": None,
            "errors": [
                {
                    "message": "Rule instance does not exist",
                    "extensions": {"code": "NOT_FOUND"},
                }
            ],
        }
        mock_post.return_value = mock_response

        result = self.client.get_alert_rule_details(rule_id="nonexistent-rule")

        assert result == "Alert Rule not found for provided ID in configured J1 Account"

    @patch('requests.Session.post')
    def test_get_alert_rule_details_deleted(self, mock_post):
        """Test get_alert_rule_details method - deleted rule is reported as not found"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": {"questionRuleInstance": {"id": "rule-1", "deleted": True}}
        }
        mock_post.return_value = mock_response

        result = self.client.get_alert_rule_details(rule_id="rule-1")

        assert result == "Alert Rule not found for provided ID in configured J1 Account"

    @patch('requests.Session.post')
    def test_get_alert_rule_details_other_error_raises(self, mock_post):
        """Test get_alert_rule_details method - errors other than not-found still raise"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": None,
            "errors": [{"message": "Forbidden", "extensions": {"code": "FORBIDDEN"}}],
        }
        mock_post.return_value = mock_response

        with pytest.raises(JupiterOneApiError):
            self.client.get_alert_rule_details(rule_id="rule-1")

    @patch('requests.Session.post')
    def test_get_alert_rule_details_not_found_by_code(self, mock_post):
        """Test get_alert_rule_details method - NOT_FOUND on questionRuleInstance is not found"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": None,
            "errors": [
                {
                    "message": "Not found",
                    "path": ["questionRuleInstance"],
                    "extensions": {"code": "NOT_FOUND"},
                }
            ],
        }
        mock_post.return_value = mock_response

        result = self.client.get_alert_rule_details(rule_id="rule-1")

        assert result == "Alert Rule not found for provided ID in configured J1 Account"

    @patch('requests.Session.post')
    def test_get_alert_rule_details_forbidden_is_not_found(self, mock_post):
        """Test get_alert_rule_details method - unreadable rule is not found, like the list query"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": None,
            "errors": [
                {
                    "message": "Forbidden",
                    "path": ["questionRuleInstance"],
                    "extensions": {"code": "FORBIDDEN"},
                }
            ],
        }
        mock_post.return_value = mock_response

        result = self.client.get_alert_rule_details(rule_id="rule-1")

        assert result == "Alert Rule not found for provided ID in configured J1 Account"

    @patch('requests.Session.post')
    def test_get_alert_rule_details_report_rule_is_not_found(self, mock_post):
        """Test get_alert_rule_details method - REPORT rules are not alert rules"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": {"questionRuleInstance": {"id": "rule-1", "type": "REPORT", "deleted": False}}
        }
        mock_post.return_value = mock_response

        result = self.client.get_alert_rule_details(rule_id="rule-1")

        assert result == "Alert Rule not found for provided ID in configured J1 Account"

    @patch('jupiterone.client.JupiterOneClient.get_alert_rule_details')
    def test_update_alert_rule_not_found_raises(self, mock_get_details):
        """Test update_alert_rule method - unknown rule raises a client error"""
        from jupiterone.errors import JupiterOneClientError

        mock_get_details.return_value = "Alert Rule not found for provided ID in configured J1 Account"

        with pytest.raises(JupiterOneClientError):
            self.client.update_alert_rule(rule_id="missing", name="x")

    @patch('requests.Session.post')
    def test_get_alert_rule_details_without_id(self, mock_post):
        """Test get_alert_rule_details method - no id makes no request"""
        result = self.client.get_alert_rule_details()

        assert result == "Alert Rule not found for provided ID in configured J1 Account"
        mock_post.assert_not_called()

    @patch('jupiterone.client.JupiterOneClient._execute_query')
    def test_create_alert_rule_basic(self, mock_execute_query):
        """Test create_alert_rule method - basic usage"""
        mock_response = {
            "data": {
                "createInlineQuestionRuleInstance": {
                    "id": "rule-1",
                    "name": "Test Alert Rule"
                }
            }
        }
        mock_execute_query.return_value = mock_response

        result = self.client.create_alert_rule(
            name="Test Alert Rule",
            description="Test description",
            polling_interval="ONE_DAY",
            severity="HIGH",
            j1ql="FIND Host"
        )

        assert result == mock_response["data"]["createInlineQuestionRuleInstance"]
        mock_execute_query.assert_called_once()

    @patch('jupiterone.client.JupiterOneClient._execute_query')
    def test_create_alert_rule_with_resource_group(self, mock_execute_query):
        """Test create_alert_rule method - with resource group"""
        mock_response = {
            "data": {
                "createInlineQuestionRuleInstance": {
                    "id": "rule-1",
                    "name": "Test Alert Rule",
                    "resourceGroupId": "rg-1"
                }
            }
        }
        mock_execute_query.return_value = mock_response

        result = self.client.create_alert_rule(
            name="Test Alert Rule",
            description="Test description",
            polling_interval="ONE_DAY",
            severity="HIGH",
            j1ql="FIND Host",
            resource_group_id="rg-1"
        )

        assert result == mock_response["data"]["createInlineQuestionRuleInstance"]
        mock_execute_query.assert_called_once()

    @patch('jupiterone.client.JupiterOneClient._execute_query')
    def test_create_alert_rule_with_action_configs(self, mock_execute_query):
        """Test create_alert_rule method - with action configs"""
        mock_response = {
            "data": {
                "createInlineQuestionRuleInstance": {
                    "id": "rule-1",
                    "name": "Test Alert Rule"
                }
            }
        }
        mock_execute_query.return_value = mock_response

        action_configs = {
            "type": "SEND_EMAIL",
            "recipients": ["test@example.com"]
        }

        result = self.client.create_alert_rule(
            name="Test Alert Rule",
            description="Test description",
            polling_interval="ONE_DAY",
            severity="HIGH",
            j1ql="FIND Host",
            action_configs=action_configs
        )

        assert result == mock_response["data"]["createInlineQuestionRuleInstance"]
        mock_execute_query.assert_called_once()

    @patch('jupiterone.client.JupiterOneClient._execute_query')
    def test_delete_alert_rule(self, mock_execute_query):
        """Test delete_alert_rule method"""
        mock_response = {
            "data": {
                "deleteRuleInstance": {
                    "id": "rule-1",
                    "deleted": True
                }
            }
        }
        mock_execute_query.return_value = mock_response

        result = self.client.delete_alert_rule(rule_id="rule-1")

        assert result == mock_response["data"]["deleteRuleInstance"]
        mock_execute_query.assert_called_once()

    @patch('jupiterone.client.JupiterOneClient.get_alert_rule_details')
    @patch('jupiterone.client.JupiterOneClient._execute_query')
    def test_update_alert_rule_basic(self, mock_execute_query, mock_get_details):
        """Test update_alert_rule method - basic update"""
        # Mock existing rule details
        mock_get_details.return_value = {
            "id": "rule-1",
            "version": 1,
            "name": "Old Name",
            "description": "Old description",
            "pollingInterval": "ONE_DAY",
            "tags": ["old-tag"],
            "labels": [],
            "triggerActionsOnNewEntitiesOnly": True,
            "ignorePreviousResults": False,
            "notifyOnFailure": True,
            "templates": {},
            "operations": [{
                "__typename": "Operation",
                "when": {"type": "FILTER", "condition": ["AND", ["queries.query0.total", ">", 0]]},
                "actions": [{"type": "SET_PROPERTY", "targetProperty": "alertLevel", "targetValue": "MEDIUM"}]
            }],
            "question": {
                "__typename": "Question",
                "queries": [{"__typename": "Query", "query": "FIND Host"}]
            },
            "specVersion": 1
        }
        
        mock_response = {
            "data": {
                "updateInlineQuestionRuleInstance": {
                    "id": "rule-1",
                    "name": "New Name"
                }
            }
        }
        mock_execute_query.return_value = mock_response

        result = self.client.update_alert_rule(
            rule_id="rule-1",
            name="New Name",
            description="New description",
            labels=[]  # Add labels parameter to avoid UnboundLocalError
        )

        assert result == mock_response["data"]["updateInlineQuestionRuleInstance"]
        mock_execute_query.assert_called_once()

    @patch('jupiterone.client.JupiterOneClient._execute_query')
    def test_evaluate_alert_rule(self, mock_execute_query):
        """Test evaluate_alert_rule method"""
        mock_response = {
            "data": {
                "evaluateRuleInstance": {
                    "id": "evaluation-1",
                    "status": "COMPLETED"
                }
            }
        }
        mock_execute_query.return_value = mock_response

        result = self.client.evaluate_alert_rule(rule_id="rule-1")

        assert result == mock_response
        mock_execute_query.assert_called_once()

    @patch('jupiterone.client.JupiterOneClient._execute_query')
    def test_list_alert_rule_evaluation_results(self, mock_execute_query):
        """Test list_alert_rule_evaluation_results method"""
        mock_response = {
            "data": {
                "listCollectionResults": {
                    "results": [{"id": "result-1", "status": "COMPLETED"}]
                }
            }
        }
        mock_execute_query.return_value = mock_response

        result = self.client.list_alert_rule_evaluation_results(rule_id="rule-1")

        assert result == mock_response
        mock_execute_query.assert_called_once()

    @patch('jupiterone.client.JupiterOneClient._execute_query')
    def test_fetch_evaluation_result_download_url(self, mock_execute_query):
        """Test fetch_evaluation_result_download_url method"""
        mock_response = {
            "data": {
                "getRawDataDownloadUrl": {
                    "url": "https://example.com/download"
                }
            }
        }
        mock_execute_query.return_value = mock_response

        result = self.client.fetch_evaluation_result_download_url(raw_data_key="test-key")

        assert result == mock_response
        mock_execute_query.assert_called_once()

    def test_fetch_downloaded_evaluation_results_success(self):
        """Test fetch_downloaded_evaluation_results method - success"""
        mock_response = Mock()
        mock_response.json.return_value = {"data": [{"id": "result-1"}]}
        
        with patch.object(self.client, 'session') as mock_session:
            mock_session.get.return_value = mock_response

            result = self.client.fetch_downloaded_evaluation_results(download_url="https://example.com/download")

            assert result == {"data": [{"id": "result-1"}]}
            mock_session.get.assert_called_once_with("https://example.com/download", timeout=60)

    def test_fetch_downloaded_evaluation_results_exception(self):
        """Test fetch_downloaded_evaluation_results method - exception"""
        with patch.object(self.client, 'session') as mock_session:
            mock_session.get.side_effect = Exception("Network error")

            result = self.client.fetch_downloaded_evaluation_results(download_url="https://example.com/download")

            assert isinstance(result, Exception)
            assert str(result) == "Network error" 