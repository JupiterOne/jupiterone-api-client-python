""" Python SDK for JupiterOne GraphQL API """
import json
import os
from warnings import warn
from typing import Dict, List, Union, Optional, Any
from datetime import datetime
import time
import re
import requests
import urllib.parse
from requests.adapters import HTTPAdapter, Retry
import concurrent.futures

from jupiterone.errors import (
    JupiterOneClientError,
    JupiterOneApiRetryError,
    JupiterOneApiError,
)

from jupiterone.constants import (
    J1QL_SKIP_COUNT,
    J1QL_LIMIT_COUNT,
    QUERY_V1,
    CREATE_ENTITY,
    DELETE_ENTITY,
    UPDATE_ENTITY,
    CREATE_RELATIONSHIP,
    UPDATE_RELATIONSHIP,
    DELETE_RELATIONSHIP,
    CURSOR_QUERY_V1,
    DEFERRED_RESPONSE_QUERY,
    CREATE_INSTANCE,
    INTEGRATION_JOB_VALUES,
    INTEGRATION_INSTANCE_EVENT_VALUES,
    ALL_PROPERTIES,
    GET_ENTITY_RAW_DATA,
    GET_ENTITY_RAW_DATA_V2,
    CREATE_SMARTCLASS,
    CREATE_SMARTCLASS_QUERY,
    EVALUATE_SMARTCLASS,
    GET_SMARTCLASS_DETAILS,
    J1QL_FROM_NATURAL_LANGUAGE,
    LIST_RULE_INSTANCES,
    GET_RULE_INSTANCE,
    CREATE_RULE_INSTANCE,
    DELETE_RULE_INSTANCE,
    UPDATE_RULE_INSTANCE,
    EVALUATE_RULE_INSTANCE,
    QUESTIONS,
    GET_QUESTION,
    CREATE_QUESTION,
    COMPLIANCE_FRAMEWORK_ITEM,
    LIST_COLLECTION_RESULTS,
    GET_RAW_DATA_DOWNLOAD_URL,
    FIND_INTEGRATION_DEFINITION,
    INTEGRATION_INSTANCES,
    INTEGRATION_INSTANCE,
    UPDATE_INTEGRATION_INSTANCE,
    PARAMETER,
    PARAMETER_LIST,
    UPSERT_PARAMETER,
    UPDATE_ENTITYV2,
    INVOKE_INTEGRATION_INSTANCE,
    UPDATE_QUESTION,
    DELETE_QUESTION,
)

class JupiterOneClient:
    """Python client class for the JupiterOne GraphQL API"""

    # pylint: disable=too-many-instance-attributes

    SDK_VERSION: str = "2.3.0"
    DEFAULT_URL: str = "https://graphql.us.jupiterone.io"
    SYNC_API_URL: str = "https://api.us.jupiterone.io"

    def __init__(
        self,
        account: Optional[str] = None,
        token: Optional[str] = None,
        url: str = DEFAULT_URL,
        sync_url: str = SYNC_API_URL,
        user_agent: Optional[str] = None,
    ) -> None:
        # Validate inputs
        self._validate_constructor_inputs(account, token, url, sync_url)
        self.account: Optional[str] = account
        self.token: Optional[str] = token
        self.graphql_url: str = url
        self.sync_url: str = sync_url

        base_ua = f"jupiterone-client-python/{self.SDK_VERSION}"
        full_ua = f"{base_ua} {user_agent}" if user_agent else base_ua

        self.headers: Dict[str, str] = {
            "Authorization": "Bearer {}".format(self.token or ""),
            "JupiterOne-Account": self.account or "",
            "Content-Type": "application/json",
            "User-Agent": full_ua,
        }

        # Initialize session with retry logic
        self.session: requests.Session = requests.Session()
        self.session.headers["User-Agent"] = full_ua
        retries = Retry(
            total=5,
            backoff_factor=1,
            status_forcelist=[429, 502, 503, 504],
            allowed_methods=["POST", "GET"]
        )
        self.session.mount("https://", HTTPAdapter(max_retries=retries))

    def _validate_constructor_inputs(
        self, 
        account: Optional[str], 
        token: Optional[str], 
        url: str, 
        sync_url: str
    ) -> None:
        """Validate constructor inputs"""
        # Validate account
        if account is not None:
            if not isinstance(account, str):
                raise JupiterOneClientError("Account must be a string")
            if not account.strip():
                raise JupiterOneClientError("Account cannot be empty")
            if len(account) < 3:
                raise JupiterOneClientError("Account ID appears to be too short")
        
        # Validate token
        if token is not None:
            if not isinstance(token, str):
                raise JupiterOneClientError("Token must be a string")
            if not token.strip():
                raise JupiterOneClientError("Token cannot be empty")
            if len(token) < 10:
                raise JupiterOneClientError("Token appears to be too short")
        
        # Validate URLs
        self._validate_url(url, "GraphQL URL")
        self._validate_url(sync_url, "Sync API URL")

    def _validate_url(self, url: str, url_name: str) -> None:
        """Validate URL format"""
        if not isinstance(url, str):
            raise JupiterOneClientError(f"{url_name} must be a string")
        
        if not url.strip():
            raise JupiterOneClientError(f"{url_name} cannot be empty")
        
        try:
            parsed = urllib.parse.urlparse(url)
            if not parsed.scheme or not parsed.netloc:
                raise ValueError("Invalid URL format")
            if parsed.scheme not in ['http', 'https']:
                raise ValueError("URL must use http or https protocol")
        except Exception as e:
            raise JupiterOneClientError(f"Invalid {url_name}: {str(e)}")

    def _validate_entity_id(self, entity_id: str, param_name: str = "entity_id") -> None:
        """Validate entity ID format"""
        if not isinstance(entity_id, str):
            raise JupiterOneClientError(f"{param_name} must be a string")
        
        if not entity_id.strip():
            raise JupiterOneClientError(f"{param_name} cannot be empty")
        
        if len(entity_id) < 10:
            raise JupiterOneClientError(f"{param_name} appears to be too short")

    def _validate_query_string(self, query: str, param_name: str = "query") -> None:
        """Validate J1QL query string"""
        if not isinstance(query, str):
            raise JupiterOneClientError(f"{param_name} must be a string")
        
        if not query.strip():
            raise JupiterOneClientError(f"{param_name} cannot be empty")
        
        # Basic J1QL validation
        query_upper = query.upper().strip()
        if not query_upper.startswith('FIND'):
            raise JupiterOneClientError(f"{param_name} must be a valid J1QL query starting with FIND (case-insensitive)")

    def _validate_properties(self, properties: Dict[str, Any], param_name: str = "properties") -> None:
        """Validate entity/relationship properties"""
        if not isinstance(properties, dict):
            raise JupiterOneClientError(f"{param_name} must be a dictionary")
        
        # Check for nested objects (not supported by JupiterOne API)
        for key, value in properties.items():
            if isinstance(value, dict):
                raise JupiterOneClientError(
                    f"Nested objects in {param_name} are not supported by JupiterOne API. "
                    f"Key '{key}' contains a nested dictionary. Please flatten the structure."
                )
            if isinstance(value, list) and any(isinstance(item, dict) for item in value):
                raise JupiterOneClientError(
                    f"Lists containing dictionaries in {param_name} are not supported by JupiterOne API. "
                    f"Key '{key}' contains a list with dictionaries. Please flatten the structure."
                )

    @property
    def account(self) -> Optional[str]:
        """Your JupiterOne account ID"""
        return self._account

    @account.setter
    def account(self, value: Optional[str]) -> None:
        """Your JupiterOne account ID"""
        if not value:
            raise JupiterOneClientError("account is required")
        self._account = value

    @property
    def token(self) -> Optional[str]:
        """Your JupiterOne access token"""
        return self._token

    @token.setter
    def token(self, value: Optional[str]) -> None:
        """Your JupiterOne access token"""
        if not value:
            raise JupiterOneClientError("token is required")
        self._token = value

    # pylint: disable=R1710
    def _execute_query(self, query: str, variables: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Executes query against graphql endpoint"""
        # Validate credentials before making API calls
        if not self.account:
            raise JupiterOneClientError("Account is required. Please set the account property.")
        if not self.token:
            raise JupiterOneClientError("Token is required. Please set the token property.")

        data: Dict[str, Any] = {"query": query}
        if variables:
            data["variables"] = variables

        # Always ask for variableResultSize
        data["flags"] = {"variableResultSize": True}

        response = self.session.post(
            self.graphql_url,
            headers=self.headers,
            json=data,
            timeout=60
        )

        # It is still unclear if all responses will have a status
        # code of 200 or if 429 will eventually be used to
        # indicate rate limits being hit.  J1 devs are aware.
        if response.status_code == 200:
            content = response.json()
            if "errors" in content:
                errors = content["errors"]
                if len(errors) == 1 and "429" in errors[0]["message"]:
                    raise JupiterOneApiRetryError(
                        "JupiterOne API rate limit exceeded"
                    )
                raise JupiterOneApiError(content.get("errors"))
            return content

        elif response.status_code == 401:
            raise JupiterOneApiError(
                "401: Unauthorized. Please supply a valid account id and API token."
            )

        elif response.status_code in [429, 503]:
            raise JupiterOneApiRetryError("JupiterOne API rate limit exceeded.")

        elif response.status_code in [504]:
            raise JupiterOneApiRetryError("Gateway Timeout.")

        elif response.status_code in [500]:
            raise JupiterOneApiError("JupiterOne API internal server error.")

        else:
            content = response._content
            if isinstance(content, (bytes, bytearray)):
                content = content.decode("utf-8")
            if "application/json" in response.headers.get("Content-Type", "text/plain"):
                data = response.json()
                content = data.get("error", data.get("errors", content))
            raise JupiterOneApiError("{}:{}".format(response.status_code, content))

    def _cursor_query(
        self,
        query: str,
        cursor: Optional[str] = None,
        include_deleted: bool = False,
        max_workers: Optional[int] = None
    ) -> Dict[str, Any]:
        """Performs a V1 graph query using cursor pagination with optional parallel processing

        args:
            query (str): Query text
            cursor (str): A pagination cursor for the initial query
            include_deleted (bool): Include recently deleted entities in query/search
            max_workers (int, optional): Maximum number of parallel workers for fetching pages
        """

        # If the query itself includes a LIMIT then we must parse that and check if we've reached
        # or exceeded the required number of results.
        limit_match = re.search(r"(?i)LIMIT\s+(?P<inline_limit>\d+)", query)

        if limit_match:
            result_limit = int(limit_match.group("inline_limit"))
        else:
            result_limit = False

        results: List[Dict[str, Any]] = []

        def fetch_page(cursor: Optional[str] = None) -> Dict[str, Any]:
            variables = {"query": query, "includeDeleted": include_deleted}
            if cursor is not None:
                variables["cursor"] = cursor
            return self._execute_query(query=CURSOR_QUERY_V1, variables=variables)

        # First page to get initial cursor and data
        response = fetch_page(cursor)
        data = response["data"]["queryV1"]["data"]

        # This means it's a "TREE" query and we have everything
        if "vertices" in data and "edges" in data:
            return data

        results.extend(data)

        # If no cursor or we've hit the limit, return early
        if not response["data"]["queryV1"].get("cursor") or (result_limit and len(results) >= result_limit):
            return {"data": results[:result_limit] if result_limit else results}

        # If parallel processing is enabled and we have more pages to fetch
        if max_workers and max_workers > 1:
            with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_to_cursor = {
                    executor.submit(fetch_page, response["data"]["queryV1"]["cursor"]):
                    response["data"]["queryV1"]["cursor"]
                }

                while future_to_cursor:
                    # Wait for the next future to complete
                    done, _ = concurrent.futures.wait(
                        future_to_cursor,
                        return_when=concurrent.futures.FIRST_COMPLETED
                    )

                    for future in done:
                        cursor = future_to_cursor.pop(future)
                        try:
                            response = future.result()
                            page_data = response["data"]["queryV1"]["data"]
                            results.extend(page_data)

                            # Check if we need to fetch more pages
                            if (result_limit and len(results) >= result_limit) or \
                               not response["data"]["queryV1"].get("cursor"):
                                # Cancel remaining futures
                                for f in future_to_cursor:
                                    f.cancel()
                                future_to_cursor.clear()
                                break

                            # Schedule next page fetch
                            next_cursor = response["data"]["queryV1"]["cursor"]
                            future_to_cursor[executor.submit(fetch_page, next_cursor)] = next_cursor

                        except Exception as e:
                            # Log error but continue with other pages
                            print(f"Error fetching page with cursor {cursor}: {str(e)}")
        else:
            # Sequential processing
            while True:
                cursor = response["data"]["queryV1"]["cursor"]
                response = fetch_page(cursor)
                data = response["data"]["queryV1"]["data"]
                results.extend(data)

                if result_limit and len(results) >= result_limit:
                    break
                elif not response["data"]["queryV1"].get("cursor"):
                    break

        # If we detected an inline LIMIT make sure we only return that many results
        if result_limit:
            return {"data": results[:result_limit]}

        # Return everything
        return {"data": results}

    def _limit_and_skip_query(
        self,
        query: str,
        skip: int = J1QL_SKIP_COUNT,
        limit: int = J1QL_LIMIT_COUNT,
        include_deleted: bool = False,
    ) -> Dict[str, Any]:
        results: List[Dict[str, Any]] = []
        page: int = 0

        while True:
            variables = {
                "query": f"{query} SKIP {page * skip} LIMIT {limit}",
                "includeDeleted": include_deleted,
            }
            response = self._execute_query(query=QUERY_V1, variables=variables)

            data = response["data"]["queryV1"]["data"]

            # If tree query then no pagination
            if "vertices" in data and "edges" in data:
                return data

            if len(data) < skip:
                results.extend(data)
                break

            results.extend(data)
            page += 1

        return {"data": results}

    def query_with_deferred_response(self, query: str, cursor: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Execute a J1QL query that returns a deferred response for handling large result sets.

        Args:
            query (str): The J1QL query to execute
            cursor (str, optional): Pagination cursor for subsequent requests

        Returns:
            list: Combined results from all paginated responses
        """
        all_query_results = []
        current_cursor = cursor

        while True:
            variables = {
                "query": query,
                "deferredResponse": "FORCE",
                "cursor": current_cursor,
                "flags": {"variableResultSize": True}
            }

            payload = {
                "query": DEFERRED_RESPONSE_QUERY,
                "variables": variables
            }

            # Use session with retries for reliability
            max_retries = 5
            backoff_factor = 2

            for attempt in range(1, max_retries + 1):

                # Get the download URL
                url_response = self.session.post(
                    self.graphql_url,
                    headers=self.headers,
                    json=payload,
                    timeout=60
                )

                if url_response.status_code == 429:
                    retry_after = int(url_response.headers.get("Retry-After", backoff_factor ** attempt))
                    print(f"Rate limited. Retrying in {retry_after} seconds...")
                    time.sleep(retry_after)
                else:
                    break  # Exit on success or other non-retryable error

            if url_response.ok:

                download_url = url_response.json()['data']['queryV1']['url']

                # Poll the download URL until results are ready
                while True:
                    download_response = self.session.get(download_url, timeout=60).json()
                    status = download_response['status']

                    if status != 'IN_PROGRESS':
                        break

                    time.sleep(0.2)  # Sleep 200 milliseconds between checks

                # Add results to the collection
                all_query_results.extend(download_response['data'])

                # Check for more pages
                if 'cursor' in download_response:
                    current_cursor = download_response['cursor']
                else:
                    break

            else:
                print(f"Request failed after {max_retries} attempts. Status: {url_response.status_code}")

        return all_query_results

    def _execute_syncapi_request(self, endpoint: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Executes POST request to SyncAPI endpoints"""
        # Validate credentials before making API calls
        if not self.account:
            raise JupiterOneClientError("Account is required. Please set the account property.")
        if not self.token:
            raise JupiterOneClientError("Token is required. Please set the token property.")

        # initiate requests session and implement retry logic of 5 request retries with 1 second between retries
        response = self.session.post(
            self.sync_url + endpoint, headers=self.headers, json=payload, timeout=60
        )

        # It is still unclear if all responses will have a status
        # code of 200 or if 429 will eventually be used to
        # indicate rate limits being hit.  J1 devs are aware.
        if response.status_code == 200:
            if response._content:
                content = json.loads(response._content)
                if "errors" in content:
                    errors = content["errors"]
                    if len(errors) == 1:
                        if "429" in errors[0]["message"]:
                            raise JupiterOneApiRetryError(
                                "JupiterOne API rate limit exceeded"
                            )
                    raise JupiterOneApiError(content.get("errors"))
                return response.json()
            return {}

        elif response.status_code == 401:
            raise JupiterOneApiError(
                "401: Unauthorized. Please supply a valid account id and API token."
            )

        elif response.status_code in [429, 503]:
            raise JupiterOneApiRetryError("JupiterOne API rate limit exceeded.")

        elif response.status_code in [504]:
            raise JupiterOneApiRetryError("Gateway Timeout.")

        elif response.status_code in [500]:
            raise JupiterOneApiError("JupiterOne API internal server error.")

        else:
            content = response._content
            if isinstance(content, (bytes, bytearray)):
                content = content.decode("utf-8")
            if "application/json" in response.headers.get("Content-Type", "text/plain"):
                data = json.loads(content)
                content = data.get("error", data.get("errors", content))
            raise JupiterOneApiError("{}:{}".format(response.status_code, content))

    def query_v1(self, query: str, **kwargs: Any) -> Dict[str, Any]:
        """Performs a V1 graph query
        args:
            query (str): Query text
            skip (int):  Skip entity count
            limit (int): Limit entity count
            cursor (str): A pagination cursor for the initial query
            include_deleted (bool): Include recently deleted entities in query/search
        """
        # Validate inputs
        self._validate_query_string(query)
        
        # Validate kwargs
        if 'skip' in kwargs and kwargs['skip'] is not None:
            if not isinstance(kwargs['skip'], int) or kwargs['skip'] < 0:
                raise JupiterOneClientError("skip must be a non-negative integer")
        
        if 'limit' in kwargs and kwargs['limit'] is not None:
            if not isinstance(kwargs['limit'], int) or kwargs['limit'] <= 0:
                raise JupiterOneClientError("limit must be a positive integer")
        
        if 'cursor' in kwargs and kwargs['cursor'] is not None:
            if not isinstance(kwargs['cursor'], str) or not kwargs['cursor'].strip():
                raise JupiterOneClientError("cursor must be a non-empty string")
        
        if 'include_deleted' in kwargs and kwargs['include_deleted'] is not None:
            if not isinstance(kwargs['include_deleted'], bool):
                raise JupiterOneClientError("include_deleted must be a boolean")
        uses_limit_and_skip: bool = "skip" in kwargs.keys() or "limit" in kwargs.keys()
        skip: int = kwargs.pop("skip", J1QL_SKIP_COUNT)
        limit: int = kwargs.pop("limit", J1QL_LIMIT_COUNT)
        include_deleted: bool = kwargs.pop("include_deleted", False)
        cursor: str = kwargs.pop("cursor", None)

        if uses_limit_and_skip:
            warn(
                "limit and skip pagination is no longer a recommended method for pagination. "
                "To read more about using cursors checkout the JupiterOne documentation: "
                "https://docs.jupiterone.io/features/admin/parameters#query-parameterlist",
                DeprecationWarning,
                stacklevel=2,
            )
            return self._limit_and_skip_query(
                query=query, skip=skip, limit=limit, include_deleted=include_deleted
            )
        else:
            return self._cursor_query(
                query=query, cursor=cursor, include_deleted=include_deleted
            )

    def create_entity(self, **kwargs: Any) -> Dict[str, Any]:
        """Creates an entity in graph.  It will also update an existing entity.

        args:
            entity_key (str): Unique key for the entity
            entity_type (str): Value for _type of entity
            entity_class (str): Value for _class of entity
            properties (dict): Dictionary of key/value entity properties
        """
        # Validate required parameters
        entity_key = kwargs.get("entity_key")
        entity_type = kwargs.get("entity_type")
        entity_class = kwargs.get("entity_class")
        
        if not entity_key:
            raise JupiterOneClientError("entity_key is required")
        if not isinstance(entity_key, str) or not entity_key.strip():
            raise JupiterOneClientError("entity_key must be a non-empty string")
        
        if not entity_type:
            raise JupiterOneClientError("entity_type is required")
        if not isinstance(entity_type, str) or not entity_type.strip():
            raise JupiterOneClientError("entity_type must be a non-empty string")
        
        if not entity_class:
            raise JupiterOneClientError("entity_class is required")
        if not isinstance(entity_class, str) or not entity_class.strip():
            raise JupiterOneClientError("entity_class must be a non-empty string")
        
        # Validate properties if provided
        if "properties" in kwargs and kwargs["properties"] is not None:
            self._validate_properties(kwargs["properties"])
        
        variables = {
            "entityKey": kwargs.pop("entity_key"),
            "entityType": kwargs.pop("entity_type"),
            "entityClass": kwargs.pop("entity_class"),
        }

        properties: Dict = kwargs.pop("properties", None)

        if properties:
            variables.update(properties=properties)

        response = self._execute_query(query=CREATE_ENTITY, variables=variables)
        return response["data"]["createEntity"]

    def delete_entity(self, entity_id: Optional[str] = None, timestamp: Optional[int] = None, hard_delete: bool = True) -> Dict[str, Any]:
        """Deletes an entity from the graph.

        args:
            entity_id (str): Entity ID for entity to delete
            timestamp (int, optional): Timestamp for the deletion. Defaults to None.
            hard_delete (bool): Whether to perform a hard delete. Defaults to True.
        """
        # Validate required parameters
        if not entity_id:
            raise JupiterOneClientError("entity_id is required")
        self._validate_entity_id(entity_id)
        
        # Validate timestamp if provided
        if timestamp is not None:
            if not isinstance(timestamp, int) or timestamp <= 0:
                raise JupiterOneClientError("timestamp must be a positive integer")
        
        # Validate hard_delete
        if not isinstance(hard_delete, bool):
            raise JupiterOneClientError("hard_delete must be a boolean")
        variables: Dict[str, Any] = {"entityId": entity_id, "hardDelete": hard_delete}
        if timestamp:
            variables["timestamp"] = timestamp
        response = self._execute_query(DELETE_ENTITY, variables=variables)
        return response["data"]["deleteEntityV2"]

    def update_entity(self, entity_id: Optional[str] = None, properties: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Update an existing entity.

        args:
            entity_id (str): The _id of the entity to update
            properties (dict): Dictionary of key/value entity properties
        """
        # Validate required parameters
        if not entity_id:
            raise JupiterOneClientError("entity_id is required")
        self._validate_entity_id(entity_id)
        
        if not properties:
            raise JupiterOneClientError("properties is required")
        self._validate_properties(properties)
        variables = {"entityId": entity_id, "properties": properties}
        response = self._execute_query(UPDATE_ENTITY, variables=variables)
        return response["data"]["updateEntity"]

    def create_relationship(self, **kwargs: Any) -> Dict[str, Any]:
        """
        Create a relationship (edge) between two entities (vertices).

        args:
            relationship_key (str): Unique key for the relationship
            relationship_type (str): Value for _type of relationship
            relationship_class (str): Value for _class of relationship
            from_entity_id (str): Entity ID of the source vertex
            to_entity_id (str): Entity ID of the destination vertex
        """
        # Validate required parameters
        relationship_key = kwargs.get("relationship_key")
        relationship_type = kwargs.get("relationship_type")
        relationship_class = kwargs.get("relationship_class")
        from_entity_id = kwargs.get("from_entity_id")
        to_entity_id = kwargs.get("to_entity_id")
        
        if not relationship_key:
            raise JupiterOneClientError("relationship_key is required")
        if not isinstance(relationship_key, str) or not relationship_key.strip():
            raise JupiterOneClientError("relationship_key must be a non-empty string")
        
        if not relationship_type:
            raise JupiterOneClientError("relationship_type is required")
        if not isinstance(relationship_type, str) or not relationship_type.strip():
            raise JupiterOneClientError("relationship_type must be a non-empty string")
        
        if not relationship_class:
            raise JupiterOneClientError("relationship_class is required")
        if not isinstance(relationship_class, str) or not relationship_class.strip():
            raise JupiterOneClientError("relationship_class must be a non-empty string")
        
        if not from_entity_id:
            raise JupiterOneClientError("from_entity_id is required")
        self._validate_entity_id(from_entity_id, "from_entity_id")
        
        if not to_entity_id:
            raise JupiterOneClientError("to_entity_id is required")
        self._validate_entity_id(to_entity_id, "to_entity_id")
        
        # Validate properties if provided
        if "properties" in kwargs and kwargs["properties"] is not None:
            self._validate_properties(kwargs["properties"])
        variables = {
            "relationshipKey": kwargs.pop("relationship_key"),
            "relationshipType": kwargs.pop("relationship_type"),
            "relationshipClass": kwargs.pop("relationship_class"),
            "fromEntityId": kwargs.pop("from_entity_id"),
            "toEntityId": kwargs.pop("to_entity_id"),
        }

        properties = kwargs.pop("properties", None)
        if properties:
            variables["properties"] = properties

        response = self._execute_query(query=CREATE_RELATIONSHIP, variables=variables)
        return response["data"]["createRelationship"]

    def update_relationship(self, **kwargs: Any) -> Dict[str, Any]:
        """
        Update a relationship (edge) between two entities (vertices).

        args:
            relationship_id (str): Unique _id of the relationship
            from_entity_id (str): Unique _id of the source entity
            to_entity_id (str): Unique _id of the target entity
            properties (dict): Dictionary of key/value relationship properties
            timestamp (int, optional): Timestamp for the update (defaults to current time)
        """
        variables = {
            "relationshipId": kwargs.pop("relationship_id"),
            "fromEntityId": kwargs.pop("from_entity_id"),
            "toEntityId": kwargs.pop("to_entity_id"),
            "timestamp": kwargs.pop("timestamp", int(datetime.now().timestamp() * 1000)),
            "properties": kwargs.pop("properties", None)
        }

        response = self._execute_query(query=UPDATE_RELATIONSHIP, variables=variables)
        return response["data"]["updateRelationship"]

    def delete_relationship(
        self,
        relationship_id: Optional[str] = None,
        from_entity_id: Optional[str] = None,
        to_entity_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Deletes a relationship between two entities.

        args:
            relationship_id (str): The _id of the relationship to delete
            from_entity_id (str): The _id of the source entity
            to_entity_id (str): The _id of the target entity
        """
        if not relationship_id:
            raise JupiterOneClientError("relationship_id is required")
        if not isinstance(relationship_id, str) or not relationship_id.strip():
            raise JupiterOneClientError("relationship_id must be a non-empty string")

        if not from_entity_id:
            raise JupiterOneClientError("from_entity_id is required")
        self._validate_entity_id(from_entity_id, "from_entity_id")

        if not to_entity_id:
            raise JupiterOneClientError("to_entity_id is required")
        self._validate_entity_id(to_entity_id, "to_entity_id")

        variables: Dict[str, Any] = {
            "relationshipId": relationship_id,
            "fromEntityId": from_entity_id,
            "toEntityId": to_entity_id,
        }

        response = self._execute_query(DELETE_RELATIONSHIP, variables=variables)
        return response["data"]["deleteRelationship"]

    def create_integration_instance(
        self,
        instance_name: Optional[str] = None,
        instance_description: Optional[str] = None,
        integration_definition_id: str = "8013680b-311a-4c2e-b53b-c8735fd97a5c",
        resource_group_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Creates a new Custom Integration Instance.

        args:
            instance_name (str): The "Account name" for integration instance
            instance_description (str): The "Description" for integration instance
            integration_definition_id (str): The "Integration definition ID" for integration instance,
            if no parameter is passed, then the Custom Integration definition ID will be used.
            resource_group_id (str): The "Resource Group ID" for integration instance,
            if provided, the integration instance will be assigned to the specified resource group.
        """
        variables = {
            "instance": {
                "name": instance_name,
                "description": instance_description,
                "integrationDefinitionId": integration_definition_id,
                "pollingInterval": "DISABLED",
                "config": {"@tag": {"Production": False, "AccountName": True}},
                "pollingIntervalCronExpression": {},
                "ingestionSourcesOverrides": [],
            }
        }

        if resource_group_id:
            variables["instance"]["resourceGroupId"] = resource_group_id

        response = self._execute_query(CREATE_INSTANCE, variables=variables)
        return response["data"]["createIntegrationInstance"]

    def fetch_all_entity_properties(self) -> List[Dict[str, Any]]:
        """Fetch list of aggregated property keys from all entities in the graph."""

        response = self._execute_query(query=ALL_PROPERTIES)

        return_list = []

        for i in response["data"]["getAllAssetProperties"]:

            if i.startswith(("parameter.", "tag.")) == False:

                return_list.append(i)

        return return_list

    def fetch_all_entity_tags(self) -> List[Dict[str, Any]]:
        """Fetch list of aggregated property keys from all entities in the graph."""

        response = self._execute_query(query=ALL_PROPERTIES)

        return_list = []

        for i in response["data"]["getAllAssetProperties"]:

            if i.startswith(("tag.")) == True:

                return_list.append(i)

        return return_list

    def _resolve_entity_raw_data_address(self, entity_id: str) -> Dict[str, str]:
        """Look up the ingestion address of an entity via J1QL.

        Returns a dict with any of the keys "source", "integrationInstanceId",
        "entityKey" and "entityType" that the entity has. The result is empty if the
        entity does not exist. Non-integration entities (e.g. unified entities) have
        no "integrationInstanceId".
        """
        escaped_id = entity_id.replace("\\", "\\\\").replace("'", "\\'")
        query = (
            f"FIND * WITH _id = '{escaped_id}' AS e "
            "RETURN e._source AS source, "
            "e._integrationInstanceId AS integrationInstanceId, "
            "e._key AS entityKey, "
            "e._type AS entityType "
            "LIMIT 1"
        )
        rows = self.query_v1(query).get("data") or []
        if not rows:
            return {}
        return {k: v for k, v in rows[0].items() if v}

    @staticmethod
    def _raw_data_not_available(entity_id: str, message: str) -> Dict[str, Any]:
        """Build a NOT_AVAILABLE_OR_EXPIRED result without calling the API."""
        return {
            "entityId": entity_id,
            "status": "NOT_AVAILABLE_OR_EXPIRED",
            "message": message,
            "collectedAt": None,
            "payload": [],
        }

    def _entity_raw_data_variables(
        self,
        entity_id: str,
        source: Optional[str] = None,
        integration_instance_id: Optional[str] = None,
        entity_key: Optional[str] = None,
        entity_type: Optional[str] = None,
    ) -> Union[Dict[str, Any], Dict[str, str]]:
        """Build GraphQL variables for entityRawDataV2.

        Any address field not supplied is resolved from the entity itself via J1QL.
        Returns {"entityId", "address"} on success, or {"notAvailable": message} if
        the address cannot be determined (entity not found, or not an
        integration-ingested entity).
        """
        if not isinstance(entity_id, str) or not entity_id.strip():
            raise JupiterOneClientError("entity_id must be a non-empty string")

        address: Dict[str, Any] = {
            "source": source,
            "integrationInstanceId": integration_instance_id,
            "entityKey": entity_key,
            "entityType": entity_type,
        }

        if not all(address.values()):
            resolved = self._resolve_entity_raw_data_address(entity_id)
            if not resolved:
                return {
                    "notAvailable": (
                        f"No entity with _id '{entity_id}' was found. entity_id must be "
                        "the entity's '_id' metadata property, not an 'id' property."
                    )
                }
            address = {k: v or resolved.get(k) for k, v in address.items()}

        missing = [k for k, v in address.items() if not v]
        if missing:
            return {
                "notAvailable": (
                    "Raw data is not available for this entity; it has no ingestion "
                    f"address ({', '.join(missing)} missing)."
                )
            }

        return {"entityId": entity_id, "address": address}

    def fetch_entity_raw_data_v2(
        self,
        entity_id: str,
        source: Optional[str] = None,
        integration_instance_id: Optional[str] = None,
        entity_key: Optional[str] = None,
        entity_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Fetch the raw data for an entity using the entityRawDataV2 query.

        Raw data is served from the ingestion pipeline and is retained for 7 days. For
        the fastest lookup, pass the entity's ingestion address (the entity properties
        "_source", "_integrationInstanceId", "_key" and "_type"). Any address field
        that is not supplied is resolved with an extra J1QL query for the entity.

        args:
            entity_id (str): The entity's "_id" metadata property. Always use "_id";
                do not use an entity "id" property (or "_key"), which will not match.
            source (str): The entity's "_source" property
            integration_instance_id (str): The entity's "_integrationInstanceId" property
            entity_key (str): The entity's "_key" property
            entity_type (str): The entity's "_type" property

        Returns:
            dict: With the keys "entityId", "status" ("AVAILABLE" or
            "NOT_AVAILABLE_OR_EXPIRED"), "message" (set when not available),
            "collectedAt" (ISO 8601 sync job start, set when available) and
            "payload" (a list of {"name", "contentType", "data"}).

        Note:
            Missing or expired raw data, entities that are not integration-ingested,
            and unknown entity ids do not raise; they return status
            "NOT_AVAILABLE_OR_EXPIRED" with an empty payload.
        """
        variables = self._entity_raw_data_variables(
            entity_id,
            source=source,
            integration_instance_id=integration_instance_id,
            entity_key=entity_key,
            entity_type=entity_type,
        )
        if "notAvailable" in variables:
            return self._raw_data_not_available(entity_id, variables["notAvailable"])

        response = self._execute_query(
            query=GET_ENTITY_RAW_DATA_V2, variables=variables
        )

        return response["data"]["entityRawDataV2"]

    def fetch_entity_raw_data(self, entity_id: Optional[str] = None) -> Dict[str, Any]:
        """Fetch the contents of raw data for a given entity in a J1 Account.

        .. deprecated:: 2.4.0
            Use :meth:`fetch_entity_raw_data_v2`, which returns "status", "message" and
            "collectedAt" directly and accepts the entity's ingestion address to avoid
            an extra lookup.

        args:
            entity_id (str): The entity's "_id" metadata property. Always use "_id";
                do not use an entity "id" property (or "_key"), which will not match.

        The return value is unchanged: the full GraphQL response with the result under
        ``["data"]["entityRawDataLegacy"]``. It is now served by ``entityRawDataV2`` and
        additionally includes "status", "message" and "collectedAt".
        """
        warn(
            "fetch_entity_raw_data() is deprecated and will be removed in a future "
            "release. Use fetch_entity_raw_data_v2() instead.",
            DeprecationWarning,
            stacklevel=2,
        )

        variables = self._entity_raw_data_variables(entity_id)
        if "notAvailable" in variables:
            return {
                "data": {
                    "entityRawDataLegacy": self._raw_data_not_available(
                        entity_id, variables["notAvailable"]
                    )
                }
            }

        response = self._execute_query(query=GET_ENTITY_RAW_DATA, variables=variables)

        return response

    def start_sync_job(
        self,
        instance_id: Optional[str] = None,
        sync_mode: Optional[str] = None,
        source: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Start a synchronization job.

        args:
            instance_id (str): The "integrationInstanceId" request param for synchronization job
            sync_mode (str): The "syncMode" request body property for synchronization job. "DIFF" or "PATCH"
            source (str): The "source" request body property for synchronization job. "api" or "integration-external"

        Note:
            IMPORTANT: PATCH sync jobs cannot target relationships. If your sync job involves creating
            or updating relationships, you must use "DIFF" sync_mode instead of "PATCH". This is due
            to the JupiterOne data pipeline upgrade.
            
            For more information, see: https://docs.jupiterone.io/reference/pipeline-upgrade#patch-sync-jobs-cannot-target-relationships
        """
        endpoint = "/persister/synchronization/jobs"

        data = {
               "source": source,
               "syncMode": sync_mode
        }

        if instance_id is not None:
            data["integrationInstanceId"] = instance_id

        response = self._execute_syncapi_request(endpoint=endpoint, payload=data)

        return response

    def upload_entities_batch_json(
        self, instance_job_id: str = None, entities_list: list = None
    ):
        """Upload batch of entities.

        args:
            instance_job_id (str): The "Job ID" for the Custom Integration job
            entities_list (list): List of Dictionaries containing entities data to upload
        """
        endpoint = f"/persister/synchronization/jobs/{instance_job_id}/entities"

        data = {"entities": entities_list}

        response = self._execute_syncapi_request(endpoint=endpoint, payload=data)

        return response

    def upload_relationships_batch_json(
        self, instance_job_id: str = None, relationships_list: list = None
    ):
        """Upload batch of relationships.

        args:
            instance_job_id (str): The "Job ID" for the Custom Integration job
            relationships_list (list): List of Dictionaries containing relationships data to upload
        """
        endpoint = f"/persister/synchronization/jobs/{instance_job_id}/relationships"

        data = {"relationships": relationships_list}

        response = self._execute_syncapi_request(endpoint=endpoint, payload=data)

        return response

    def upload_combined_batch_json(
        self, instance_job_id: str = None, combined_payload: Dict = None
    ):
        """Upload batch of entities and relationships together.

        args:
            instance_job_id (str): The "Job ID" for the Custom Integration job.
            combined_payload (list): Dictionary containing combined entities and relationships data to upload.
        """
        endpoint = f"/persister/synchronization/jobs/{instance_job_id}/upload"

        response = self._execute_syncapi_request(
            endpoint=endpoint, payload=combined_payload
        )

        return response

    def bulk_delete_entities(
        self, instance_job_id: str = None, entities_list: list = None
    ):
        """Send a request to bulk delete existing entities.

        args:
            instance_job_id (str): The "Job ID" for the Custom Integration job.
            entities_list (list): List of dictionaries containing entities _id's to be deleted.
        """
        endpoint = f"/persister/synchronization/jobs/{instance_job_id}/upload"

        data = {"deleteEntities": entities_list}

        response = self._execute_syncapi_request(endpoint=endpoint, payload=data)

        return response

    def finalize_sync_job(self, instance_job_id: Optional[str] = None) -> Dict[str, Any]:
        """Finalize a synchronization job.

        args:
            instance_job_id (str): The "Job ID" for the Custom Integration job
        """
        endpoint = f"/persister/synchronization/jobs/{instance_job_id}/finalize"

        data = {}

        response = self._execute_syncapi_request(endpoint=endpoint, payload=data)

        return response

    def abort_sync_job(self, instance_job_id: Optional[str] = None) -> Dict[str, Any]:
        """Abort a synchronization job.

        args:
            instance_job_id (str): The "Job ID" for the Custom Integration job to abort
        """
        endpoint = f"/persister/synchronization/jobs/{instance_job_id}/abort"

        data = {}

        response = self._execute_syncapi_request(endpoint=endpoint, payload=data)

        return response

    def fetch_integration_jobs(self, instance_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Fetch Integration Job details from defined integration instance.

        args:
            instance_id (str): The "integrationInstanceId" of the integration to fetch jobs from.
        """
        variables = {"integrationInstanceId": instance_id, "size": 100}

        response = self._execute_query(INTEGRATION_JOB_VALUES, variables=variables)

        return response["data"]["integrationJobs"]

    def fetch_integration_job_events(
        self, instance_id: str = None, instance_job_id: str = None
    ):
        """Fetch events within an integration job run.

        args:
            instance_id (str): The integration Instance Id of the integration to fetch job events from.
            instance_job_id (str): The integration Job ID of the integration to fetch job events from.
        """
        variables = {
            "integrationInstanceId": instance_id,
            "jobId": instance_job_id,
            "size": 1000,
        }

        response = self._execute_query(
            INTEGRATION_INSTANCE_EVENT_VALUES, variables=variables
        )

        return response["data"]["integrationEvents"]

    def get_integration_definition_details(self, integration_type: Optional[str] = None) -> Dict[str, Any]:
        """Fetch the Integration Definition Details for a given integration type."""
        variables = {"integrationType": integration_type, "includeConfig": True}

        response = self._execute_query(FIND_INTEGRATION_DEFINITION, variables=variables)
        return response

    def fetch_integration_instances(self, definition_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Fetch all configured Instances for a given integration type."""
        variables = {"definitionId": definition_id, "limit": 100}

        response = self._execute_query(INTEGRATION_INSTANCES, variables=variables)
        return response

    def get_integration_instance_details(self, instance_id: Optional[str] = None) -> Dict[str, Any]:
        """Fetch configuration details for a single configured Integration Instance."""
        variables = {"integrationInstanceId": instance_id}

        response = self._execute_query(INTEGRATION_INSTANCE, variables=variables)
        return response

    def update_integration_instance_config_value(
        self, instance_id: str = None, config_key: str = None, config_value: str = None
    ):
        """Update a single config k:v pair existing on a configured Integration Instance."""

        # fetch existing instance configuration
        instance_config = self.get_integration_instance_details(instance_id=instance_id)
        config_dict = instance_config["data"]["integrationInstance"]["config"]

        if str(config_dict.get(config_key, "Not Found")) != "Not Found":

            # update config key value with new provided value
            config_dict[config_key] = config_value
            instance_config["data"]["integrationInstance"]["config"] = config_dict

            # remove externalId to not include in update payload
            if "externalId" in instance_config["data"]["integrationInstance"]["config"]:
                del instance_config["data"]["integrationInstance"]["config"][
                    "externalId"
                ]

            # prepare variables GraphQL payload for updating config
            instance_details = instance_config["data"]["integrationInstance"]

            variables = {
                "id": instance_details["id"],
                "update": {
                    "pollingInterval": instance_details["pollingInterval"],
                    "config": instance_details["config"],
                    "description": instance_details["description"],
                    "name": instance_details["name"],
                    "collectorPoolId": instance_details["collectorPoolId"],
                    "pollingIntervalCronExpression": instance_details[
                        "pollingIntervalCronExpression"
                    ],
                    "ingestionSourcesOverrides": instance_details[
                        "ingestionSourcesOverrides"
                    ],
                },
            }

            # remove problem fields from previous response
            if variables["update"].get("pollingIntervalCronExpression") is not None:
                if "__typename" in variables["update"]["pollingIntervalCronExpression"]:
                    del variables["update"]["pollingIntervalCronExpression"][
                        "__typename"
                    ]

            ingestion_sources = instance_details.get("ingestionSourcesOverrides", None)
            if ingestion_sources is not None:
                for ingestion_source in instance_details["ingestionSourcesOverrides"]:
                    ingestion_source.pop(
                        "__typename", None
                    )  # Removes key if it exists, ignores if not

            response = self._execute_query(
                UPDATE_INTEGRATION_INSTANCE, variables=variables
            )

            return response

        else:
            return "Provided 'config_key' not found in existing Integration Instance config"

    def create_smartclass(
        self, smartclass_name: str = None, smartclass_description: str = None
    ):
        """Creates a new Smart Class within Assets.

        args:
            smartclass_name (str): The "Smart class name" for Smart Class to be created.
            smartclass_description (str): The "Description" for Smart Class to be created.
        """
        variables = {
            "input": {"tagName": smartclass_name, "description": smartclass_description}
        }

        response = self._execute_query(CREATE_SMARTCLASS, variables=variables)

        return response["data"]["createSmartClass"]

    def create_smartclass_query(
        self,
        smartclass_id: str = None,
        query: str = None,
        query_description: str = None,
    ):
        """Creates a new J1QL Query within a defined Smart Class.

        args:
            smartclass_id (str): The unique ID of the Smart Class the query is created within.
            query (str): The J1QL for the query being created.
            query_description (str): The description of the query being created.
        """
        variables = {
            "input": {
                "smartClassId": smartclass_id,
                "query": query,
                "description": query_description,
            }
        }

        response = self._execute_query(CREATE_SMARTCLASS_QUERY, variables=variables)

        return response["data"]["createSmartClassQuery"]

    def evaluate_smartclass(self, smartclass_id: str = None):
        """Execute an on-demand Evaluation of a defined Smartclass.

        args:
            smartclass_id (str): The unique ID of the Smart Class to trigger the evaluation for.
        """
        variables = {"smartClassId": smartclass_id}

        response = self._execute_query(EVALUATE_SMARTCLASS, variables=variables)

        return response["data"]["evaluateSmartClassRule"]

    def get_smartclass_details(self, smartclass_id: str = None):
        """Fetch config details from defined Smart Class.

        args:
            smartclass_id (str): The unique ID of the Smart Class to fetch details from.
        """
        variables = {"id": smartclass_id}

        response = self._execute_query(GET_SMARTCLASS_DETAILS, variables=variables)

        return response["data"]["smartClass"]

    def generate_j1ql(self, natural_language_prompt: str = None):
        """Generate J1QL query syntax from natural language user input.

        args:
            natural_language_prompt (str): The naturalLanguageQuery prompt input to generate J1QL from.
        """
        variables = {"input": {"naturalLanguageQuery": natural_language_prompt}}

        response = self._execute_query(J1QL_FROM_NATURAL_LANGUAGE, variables=variables)

        return response["data"]["j1qlFromNaturalLanguage"]

    def list_alert_rules(self) -> List[Dict[str, Any]]:
        """List all defined Alert Rules configured in J1 account"""
        results = []

        data = {"query": LIST_RULE_INSTANCES, "flags": {"variableResultSize": True}}

        r = self.session.post(
            url=self.graphql_url, headers=self.headers, json=data, timeout=60
        ).json()
        results.extend(r["data"]["listRuleInstances"]["questionInstances"])

        while r["data"]["listRuleInstances"]["pageInfo"]["hasNextPage"] == True:

            cursor = r["data"]["listRuleInstances"]["pageInfo"]["endCursor"]

            # cursor query until last page fetched
            data = {
                "query": LIST_RULE_INSTANCES,
                "variables": {"cursor": cursor},
                "flags": {"variableResultSize": True},
            }

            r = self.session.post(
                url=self.graphql_url, headers=self.headers, json=data, timeout=60
            ).json()
            results.extend(r["data"]["listRuleInstances"]["questionInstances"])

        return results

    def get_alert_rule_details(self, rule_id: Optional[str] = None) -> Dict[str, Any]:
        """Get details of a single defined Alert Rule configured in J1 account"""
        not_found = "Alert Rule not found for provided ID in configured J1 Account"
        if not rule_id:
            return not_found

        # Fetch the one rule by id. Listing every rule to find one costs a
        # request per page for each call, which makes bulk updates in large
        # accounts hit the API rate limit.
        try:
            response = self._execute_query(
                GET_RULE_INSTANCE, variables={"id": rule_id}
            )
        except JupiterOneApiError as e:
            if self._is_rule_not_found_error(e):
                return not_found
            raise

        item = (response.get("data") or {}).get("questionRuleInstance")
        # The list query only returned active QUESTION rules, so keep treating
        # deleted and REPORT rules as not found.
        if not item or item.get("deleted") or item.get("type") not in (None, "QUESTION"):
            return not_found
        return item

    @staticmethod
    def _is_rule_not_found_error(error: JupiterOneApiError) -> bool:
        """True when the API reports the rule does not exist or is not readable.

        The list query silently left out rules the caller can't read, so a
        FORBIDDEN on this rule keeps returning not found, as it did before.
        """
        errors = error.args[0] if error.args else None
        if not isinstance(errors, list):
            return False
        for err in errors:
            if not isinstance(err, dict):
                continue
            if "Rule instance does not exist" in str(err.get("message", "")):
                return True
            code = (err.get("extensions") or {}).get("code")
            if code in ("NOT_FOUND", "FORBIDDEN") and err.get("path") == ["questionRuleInstance"]:
                return True
        return False

    def create_alert_rule(
        self,
        name: str = None,
        description: str = None,
        tags: List[str] = None,
        labels: List[dict] = None,
        polling_interval: str = None,
        severity: str = None,
        j1ql: str = None,
        action_configs: Union[Dict, List[Dict]] = None,
        resource_group_id: str = None,
        query_name: str = "query0",
        trigger_actions_on_new_entities_only: bool = True,
        ignore_previous_results: bool = False,
        notify_on_failure: bool = True,
        templates: Dict[str, str] = None,
    ):
        """Create Alert Rule Configuration in J1 account"""

        variables = {
            "instance": {
                "name": name,
                "description": description,
                "notifyOnFailure": notify_on_failure,
                "triggerActionsOnNewEntitiesOnly": trigger_actions_on_new_entities_only,
                "ignorePreviousResults": ignore_previous_results,
                "operations": [
                    {
                        "when": {
                            "type": "FILTER",
                            "condition": ["AND", [f"queries.{query_name}.total", ">", 0]],
                        },
                        "actions": [
                            {
                                "type": "SET_PROPERTY",
                                "targetProperty": "alertLevel",
                                "targetValue": severity,
                            },
                            {"type": "CREATE_ALERT"},
                        ],
                    }
                ],
                "outputs": ["alertLevel"],
                "pollingInterval": polling_interval,
                "question": {
                    "queries": [
                        {
                            "query": j1ql,
                            "name": query_name,
                            "version": "v1",
                            "includeDeleted": False,
                        }
                    ]
                },
                "specVersion": 1,
                "tags": tags,
                "labels": labels,
                "templates": templates if templates is not None else {},
                "resourceGroupId": resource_group_id,
            }
        }

        if action_configs:
            if isinstance(action_configs, list):
                variables["instance"]["operations"][0]["actions"].extend(action_configs)
            else:
                variables["instance"]["operations"][0]["actions"].append(action_configs)

        response = self._execute_query(CREATE_RULE_INSTANCE, variables=variables)

        return response["data"]["createInlineQuestionRuleInstance"]

    def delete_alert_rule(self, rule_id: Optional[str] = None) -> Dict[str, Any]:
        """Delete a single Alert Rule configured in J1 account"""
        variables = {
            "id": rule_id
        }

        response = self._execute_query(DELETE_RULE_INSTANCE, variables=variables)

        return response["data"]["deleteRuleInstance"]

    def update_alert_rule(
        self,
        rule_id: str = None,
        name: str = None,
        description: str = None,
        j1ql: str = None,
        polling_interval: str = None,
        severity: str = None,
        tags: List[str] = None,
        tag_op: str = None,
        labels: List[dict] = None,
        action_configs: Union[Dict, List[Dict]] = None,
        action_configs_op: str = None,
        resource_group_id: str = None,
        query_name: str = None,
        trigger_actions_on_new_entities_only: bool = None,
        ignore_previous_results: bool = None,
        notify_on_failure: bool = None,
        templates: Dict[str, str] = None,
    ):
        """Update Alert Rule Configuration in J1 account"""
        # fetch existing alert rule
        alert_rule_config = self.get_alert_rule_details(rule_id)
        if not isinstance(alert_rule_config, dict):
            raise JupiterOneClientError(
                f"Alert Rule {rule_id} not found in configured J1 Account"
            )

        # increment rule config version
        rule_version = alert_rule_config["version"] + 1

        # fetch current operations config
        operations = alert_rule_config["operations"]
        del operations[0]["__typename"]

        # update name if provided
        if name is not None:
            alert_name = name
        else:
            alert_name = alert_rule_config["name"]

        # update description if provided
        if description is not None:
            alert_description = description
        else:
            alert_description = alert_rule_config["description"]

        # update J1QL query if provided
        if j1ql is not None:
            question_config = alert_rule_config["question"]
            # remove problematic fields
            del question_config["__typename"]
            del question_config["queries"][0]["__typename"]

            # update query string if provided
            question_config["queries"][0]["query"] = j1ql
        else:
            question_config = alert_rule_config["question"]
            # remove problematic fields
            del question_config["__typename"]
            del question_config["queries"][0]["__typename"]

        # update query name if provided
        if query_name is not None:
            # update query name in question config
            question_config["queries"][0]["name"] = query_name
            # update condition reference to use new query name
            operations[0]["when"]["condition"] = ["AND", [f"queries.{query_name}.total", ">", 0]]

        # update polling_interval if provided
        if polling_interval is not None:
            interval_config = polling_interval
        else:
            interval_config = alert_rule_config["pollingInterval"]

        # update tags list if provided
        if tags is not None:
            if tag_op == "OVERWRITE":
                tags_config = tags
            elif tag_op == "APPEND":
                tags_config = alert_rule_config["tags"] + tags
            else:
                tags_config = alert_rule_config["tags"]
        else:
            tags_config = alert_rule_config["tags"]

        # update labels list if provided
        if labels is not None:
            label_config = labels
        else:
            label_config = alert_rule_config.get("labels", [])

        # update action_configs list if provided
        if action_configs is not None:

            if action_configs_op == "OVERWRITE":

                # maintain first item and build new list from input
                alert_action_configs = []
                base_action = alert_rule_config["operations"][0]["actions"][0]
                alert_action_configs.append(base_action)
                
                # Handle both single dict and list of dicts
                if isinstance(action_configs, list):
                    alert_action_configs.extend(action_configs)
                else:
                    alert_action_configs.append(action_configs)

                # update actions field inside operations payload
                operations[0]["actions"] = alert_action_configs

            elif action_configs_op == "APPEND":

                # Handle both single dict and list of dicts
                if isinstance(action_configs, list):
                    operations[0]["actions"].extend(action_configs)
                else:
                    operations[0]["actions"].append(action_configs)

        # update alert severity if provided
        if severity is not None:
            operations[0]["actions"][0]["targetValue"] = severity

        # update trigger_actions_on_new_entities_only if provided
        if trigger_actions_on_new_entities_only is not None:
            trigger_config = trigger_actions_on_new_entities_only
        else:
            trigger_config = alert_rule_config["triggerActionsOnNewEntitiesOnly"]

        # update ignore_previous_results if provided
        if ignore_previous_results is not None:
            ignore_config = ignore_previous_results
        else:
            ignore_config = alert_rule_config["ignorePreviousResults"]

        # update notify_on_failure if provided
        if notify_on_failure is not None:
            notify_config = notify_on_failure
        else:
            notify_config = alert_rule_config["notifyOnFailure"]

        # update templates if provided
        if templates is not None:
            templates_config = templates
        else:
            templates_config = alert_rule_config["templates"]

        variables = {
            "instance": {
                "id": rule_id,
                "version": rule_version,
                "specVersion": alert_rule_config["specVersion"],
                "name": alert_name,
                "description": alert_description,
                "notifyOnFailure": notify_config,
                "triggerActionsOnNewEntitiesOnly": trigger_config,
                "ignorePreviousResults": ignore_config,
                "question": question_config,
                "operations": operations,
                "pollingInterval": interval_config,
                "tags": tags_config,
                "labels": label_config,
                "templates": templates_config,
                "resourceGroupId": resource_group_id,
            }
        }

        response = self._execute_query(UPDATE_RULE_INSTANCE, variables=variables)

        return response["data"]["updateInlineQuestionRuleInstance"]

    def evaluate_alert_rule(self, rule_id: str = None):
        """Run an Evaluation for a defined Alert Rule configured in J1 account"""
        variables = {
            "id": rule_id
        }

        response = self._execute_query(EVALUATE_RULE_INSTANCE, variables=variables)
        return response

    def list_alert_rule_evaluation_results(self, rule_id: str = None):
        """Fetch a list of Evaluation Results for an Alert Rule configured in J1 account"""
        variables = {
            "collectionType": "RULE_EVALUATION",
            "collectionOwnerId": rule_id,
            "beginTimestamp": 0,
            "endTimestamp": round(time.time() * 1000),
            "limit": 40,
        }

        response = self._execute_query(LIST_COLLECTION_RESULTS, variables=variables)
        return response

    def fetch_evaluation_result_download_url(self, raw_data_key: str = None):
        """Fetch evaluation result Download URL for Alert Rule configured in J1 account"""
        variables = {
            "rawDataKey": raw_data_key
        }

        response = self._execute_query(GET_RAW_DATA_DOWNLOAD_URL, variables=variables)
        return response

    def fetch_downloaded_evaluation_results(self, download_url: str = None):
        """Return full Alert Rule J1QL results from Download URL"""
        # initiate requests session and implement retry logic of 5 request retries with 1 second between
        try:
            response = self.session.get(download_url, timeout=60)

            return response.json()

        except Exception as e:

            return e

    def list_questions(self, search_query: Optional[str] = None, tags: Optional[List[str]] = None) -> Dict[str, Any]:
        """List all defined Questions configured in J1 Account Questions Library
        
        Args:
            search_query (str, optional): Search query to filter questions by title or description
            tags (List[str], optional): List of tags to filter questions by
            
        Returns:
            List[Dict]: List of question objects
            
        Example:
            # List all questions
            all_questions = j1_client.list_questions()
            
            # Search for security-related questions
            security_questions = j1_client.list_questions(search_query="security")
            
            # Filter by specific tags
            compliance_questions = j1_client.list_questions(tags=["compliance", "cis"])
            
            # Combine search and tags
            security_compliance = j1_client.list_questions(
                search_query="encryption", 
                tags=["security", "compliance"]
            )
        """
        results = []

        # Build variables for the GraphQL query
        variables = {}
        if search_query:
            variables["searchQuery"] = search_query
        if tags:
            variables["tags"] = tags

        data = {
            "query": QUESTIONS,
            "variables": variables,
            "flags": {
                "variableResultSize": True
            }
        }

        r = self.session.post(
            url=self.graphql_url, headers=self.headers, json=data, timeout=60
        ).json()
        results.extend(r["data"]["questions"]["questions"])

        while r["data"]["questions"]["pageInfo"]["hasNextPage"] == True:

            cursor = r["data"]["questions"]["pageInfo"]["endCursor"]

            # cursor query until last page fetched
            # Preserve existing variables and add cursor
            cursor_variables = variables.copy()
            cursor_variables["cursor"] = cursor
            
            data = {
                "query": QUESTIONS,
                "variables": cursor_variables,
                "flags": {
                    "variableResultSize": True
                },
            }

            r = self.session.post(
                url=self.graphql_url, headers=self.headers, json=data, timeout=60
            ).json()
            results.extend(r["data"]["questions"]["questions"])

        return results

    def get_question_details(self, question_id: Optional[str] = None) -> Dict[str, Any]:
        """Get details of a specific question by ID
        
        Args:
            question_id (str): The unique ID of the question to retrieve
            
        Returns:
            Dict: The question object with all its details
            
        Example:
            question_details = j1_client.get_question_details(
                question_id="f90f9aa1-f9ff-47f7-ab34-ce8fa11c7add"
            )
            
        Raises:
            ValueError: If question_id is not provided
            JupiterOneApiError: If the question is not found or other API errors occur
        """
        if not question_id:
            raise ValueError("question_id is required")
            
        variables = {"id": question_id}
        
        response = self._execute_query(GET_QUESTION, variables=variables)
        
        return response["data"]["question"]

    def create_question(
        self,
        title: str,
        queries: List[Dict[str, Any]],
        **kwargs: Any
    ) -> Dict[str, Any]:
        """Creates a new Question in the J1 account.
        
        Args:
            title (str): The title of the question (required)
            queries (List[Dict]): List of query objects containing:
                - query (str): The J1QL query string
                - name (str): Name for the query
                - version (str): Query version (defaults to 'v1')
                - resultsAre (str): Query result type (defaults to 'INFORMATIVE')
            **kwargs: Additional optional parameters:
                - description (str): Description of the question
                - tags (List[str]): List of tags to apply to the question
                - compliance (Dict): Compliance metadata
                - variables (List[Dict]): Variable definitions for the queries
                - showTrend (bool): Whether to show trend data
                - pollingInterval (str): How often to run the queries
                - integrationDefinitionId (str): Integration definition ID if applicable
                
        Returns:
            Dict: The created question object
            
        Example:
            question = j1_client.create_question(
                title="Security Compliance Check",
                queries=[{
                    "query": "FIND Host WITH open=true",
                    "name": "OpenHosts",
                    "version": "v1",
                    "resultsAre": "INFORMATIVE"
                }],
                description="Check for open hosts",
                tags=["security", "compliance"]
            )
        """
        # Validate required fields
        if not title:
            raise ValueError("title is required")
        if not queries or not isinstance(queries, list) or len(queries) == 0:
            raise ValueError("queries must be a non-empty list")
            
        # Process each query to ensure required fields
        processed_queries = []
        for idx, query in enumerate(queries):
            if not isinstance(query, dict):
                raise ValueError(f"Query at index {idx} must be a dictionary")
            if "query" not in query:
                raise ValueError(f"Query at index {idx} must have a 'query' field")
                
            processed_query = {
                "query": query["query"],
                "name": query.get("name", f"Query{idx}"),
                "resultsAre": query.get("resultsAre", "INFORMATIVE")
            }
            
            # Only add version if provided
            if "version" in query:
                processed_query["version"] = query["version"]
                
            processed_queries.append(processed_query)
        
        # Build the question input object
        question_input = {
            "title": title,
            "queries": processed_queries
        }
        
        # Add optional fields if provided
        optional_fields = [
            "description", "tags", "compliance", "variables", 
            "showTrend", "pollingInterval", "integrationDefinitionId"
        ]
        
        for field in optional_fields:
            if field in kwargs and kwargs[field] is not None:
                question_input[field] = kwargs[field]
        
        # Execute the GraphQL mutation
        variables = {"question": question_input}
        response = self._execute_query(CREATE_QUESTION, variables=variables)
        
        return response["data"]["createQuestion"]

    def update_question(
        self,
        question_id: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        queries: Optional[List[Dict[str, Any]]] = None,
        tags: Optional[List[str]] = None,
        **kwargs: Any
    ) -> Dict[str, Any]:
        """
        Update an existing question in the J1 account.
        
        Args:
            question_id (str): The unique ID of the question to update (required)
            title (str, optional): New title for the question
            description (str, optional): New description for the question
            queries (List[Dict], optional): Updated list of queries
            tags (List[str], optional): Updated list of tags
            **kwargs: Additional optional parameters:
                - compliance (Dict): Compliance metadata
                - variables (List[Dict]): Variable definitions for the queries
                - showTrend (bool): Whether to show trend data
                - pollingInterval (str): How often to run the queries
                
        Returns:
            Dict: The updated question object
            
        Raises:
            ValueError: If question_id is not provided
            JupiterOneApiError: If the question update fails or other API errors occur
            
        Example:
            # Update question title and description
            updated_question = j1_client.update_question(
                question_id="fcc0507d-0473-43a2-b083-9d5571b92ae7",
                title="Environment-Specific Resource Audit - UPDATED",
                description="Audit resources by environment and cost center tags"
            )
            
            # Update queries and tags
            updated_question = j1_client.update_question(
                question_id="fcc0507d-0473-43a2-b083-9d5571b92ae7",
                queries=[{
                    "name": "EnvironmentResources",
                    "query": "FIND * WITH tag.Production = true",
                    "version": None,
                    "resultsAre": "INFORMATIVE"
                }],
                tags=["audit", "tagging", "cost-management"]
            )
            
            # Comprehensive update
            updated_question = j1_client.update_question(
                question_id="fcc0507d-0473-43a2-b083-9d5571b92ae7",
                title="Environment-Specific Resource Audit - UPDATED",
                description="Audit resources by environment and cost center tags",
                queries=[{
                    "name": "EnvironmentResources",
                    "query": "FIND * WITH tag.Production = true",
                    "version": None,
                    "resultsAre": "INFORMATIVE"
                }],
                tags=["audit", "tagging", "cost-management"]
            )
        """
        if not question_id:
            raise ValueError("question_id is required")
        
        # Build the update object with only provided fields
        update_data = {}
        
        if title is not None:
            update_data["title"] = title
        if description is not None:
            update_data["description"] = description
        if queries is not None:
            # Validate queries input using the same logic as create_question
            if not isinstance(queries, list) or len(queries) == 0:
                raise ValueError("queries must be a non-empty list")
                
            # Process each query to ensure required fields
            processed_queries = []
            for idx, query in enumerate(queries):
                if not isinstance(query, dict):
                    raise ValueError(f"Query at index {idx} must be a dictionary")
                if "query" not in query:
                    raise ValueError(f"Query at index {idx} must have a 'query' field")
                    
                processed_query = {
                    "query": query["query"],
                    "name": query.get("name", f"Query{idx}"),
                    "resultsAre": query.get("resultsAre", "INFORMATIVE")
                }
                
                # Only add version if provided
                if "version" in query:
                    processed_query["version"] = query["version"]
                    
                processed_queries.append(processed_query)
            
            update_data["queries"] = processed_queries
        if tags is not None:
            update_data["tags"] = tags
            
        # Add any additional fields from kwargs
        for key, value in kwargs.items():
            if value is not None:
                update_data[key] = value
        
        # Validate that at least one update field is provided
        if not update_data:
            raise ValueError("At least one update field must be provided")
        
        # Execute the GraphQL mutation
        variables = {
            "id": question_id,
            "update": update_data
        }
        
        response = self._execute_query(UPDATE_QUESTION, variables)
        return response["data"]["updateQuestion"]

    def delete_question(self, question_id: str) -> Dict[str, Any]:
        """
        Delete an existing question from the J1 account.
        
        Args:
            question_id (str): The unique ID of the question to delete (required)
            
        Returns:
            Dict: The deleted question object with all its details
            
        Raises:
            ValueError: If question_id is not provided
            JupiterOneApiError: If the question deletion fails or other API errors occur
            
        Example:
            # Delete a question by ID
            deleted_question = j1_client.delete_question(
                question_id="fcc0507d-0473-43a2-b083-9d5571b92ae7"
            )
            
            print(f"Question '{deleted_question['title']}' has been deleted")
            print(f"Deleted question ID: {deleted_question['id']}")
            print(f"Number of queries in deleted question: {len(deleted_question['queries'])}")
            
            # Access other deleted question details
            if deleted_question.get('compliance'):
                print(f"Compliance standard: {deleted_question['compliance']['standard']}")
            
            if deleted_question.get('tags'):
                print(f"Tags: {', '.join(deleted_question['tags'])}")
        """
        if not question_id:
            raise ValueError("question_id is required")
        
        # Execute the GraphQL mutation
        variables = {"id": question_id}
        
        response = self._execute_query(DELETE_QUESTION, variables)
        return response["data"]["deleteQuestion"]

    def get_compliance_framework_item_details(self, item_id: str = None):
        """Fetch Details of a Compliance Framework Requirement configured in J1 account"""
        variables = {"input": {"id": item_id}}

        response = self._execute_query(COMPLIANCE_FRAMEWORK_ITEM, variables=variables)
        return response

    def get_parameter_details(self, name: str = None):
        """Fetch Details of a configured Parameter in J1 account"""
        variables = {
            "name": name
        }

        response = self._execute_query(PARAMETER, variables=variables)
        return response

    def list_account_parameters(self):
        """Fetch List of all configured Account Parameters in J1 account"""
        results = []

        data = {"query": PARAMETER_LIST, "flags": {"variableResultSize": True}}

        r = self.session.post(
            url=self.graphql_url, headers=self.headers, json=data, timeout=60
        ).json()
        results.extend(r["data"]["parameterList"]["items"])

        while r["data"]["parameterList"]["pageInfo"]["hasNextPage"] == True:
            cursor = r["data"]["parameterList"]["pageInfo"]["endCursor"]

            # cursor query until last page fetched
            data = {
                "query": PARAMETER_LIST,
                "variables": {"cursor": cursor},
                "flags": {"variableResultSize": True},
            }

            r = self.session.post(
                url=self.graphql_url, headers=self.headers, json=data, timeout=60
            ).json()
            results.extend(r["data"]["parameterList"]["items"])

        return results

    def create_update_parameter(
        self,
        name: str = None,
        value: Union[str, int, bool, list] = None,
        secret: bool = False,
    ):
        """Create or Update Account Parameter in J1 account"""
        variables = {
            "name": name,
            "value": value,
            "secret": secret
        }

        response = self._execute_query(UPSERT_PARAMETER, variables=variables)
        return response

    def update_entity_v2(self, entity_id: Optional[str] = None, properties: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Update an existing entity by adding new or updating existing properties.

        args:
            entity_id (str): The _id of the entity to update
            properties (dict): Dictionary of key/value entity properties
        """
        properties['_id'] = entity_id

        variables = {
            "entity": properties,
        }

        response = self._execute_query(UPDATE_ENTITYV2, variables=variables)
        return response["data"]["updateEntityV2"]

    def get_cft_upload_url(self, integration_instance_id: str, filename: str, dataset_id: str) -> Dict[str, Any]:
        """
        Get an upload URL for Custom File Transfer integration.
        
        args:
            integration_instance_id (str): The integration instance ID
            filename (str): The filename to upload
            dataset_id (str): The Dataset Name of the CFT instance's dataset, matched exactly
                (case and spaces count), e.g. "EuropaUsers". This is the "Dataset name" set when the
                instance was configured, not an opaque ID.
                To list the valid names, call get_integration_instance_details(integration_instance_id)
                and read ["data"]["integrationInstance"]["config"]["entities"]; each entry's "id" is a Dataset Name.
            
        Returns:
            Dict: Response containing uploadUrl and expiresIn (seconds until the URL expires)
            
        Example:
            upload_info = j1_client.get_cft_upload_url(
                integration_instance_id="123e4567-e89b-12d3-a456-426614174000",
                filename="data.csv",
                dataset_id="EuropaUsers"
            )
            upload_url = upload_info['uploadUrl']
        """
        query = """
        mutation integrationFileTransferUploadUrl(
            $integrationInstanceId: String!
            $filename: String!
            $datasetId: String!
        ) {
            integrationFileTransferUploadUrl(
                integrationInstanceId: $integrationInstanceId
                filename: $filename
                datasetId: $datasetId
            ) {
                uploadUrl
                expiresIn
            }
        }
        """
        
        variables = {
            "integrationInstanceId": integration_instance_id,
            "filename": filename,
            "datasetId": dataset_id
        }
        
        response = self._execute_query(query, variables)
        return response["data"]["integrationFileTransferUploadUrl"]

    def upload_cft_file(self, upload_url: str, file_path: str) -> Dict[str, Any]:
        """
        Upload a CSV file to the Custom File Transfer integration using the provided upload URL.
        
        args:
            upload_url (str): The upload URL obtained from get_cft_upload_url()
            file_path (str): Local path to the CSV file to upload
            
        Returns:
            Dict: Dictionary containing the full response data and status code:
                - status_code (int): HTTP status code of the upload response
                - response_data (dict): Full response data from the upload request
                - success (bool): Whether the upload was successful (status code 200-299)
                - headers (dict): Response headers from the upload request
                
        Raises:
            FileNotFoundError: If the file doesn't exist
            ValueError: If the file is not a CSV file
            
        Example:
            # First get the upload URL
            upload_info = j1_client.get_cft_upload_url(
                integration_instance_id="123e4567-e89b-12d3-a456-426614174000",
                filename="data.csv",
                dataset_id="EuropaUsers"
            )
            
            # Then upload the CSV file
            result = j1_client.upload_cft_file(
                upload_url=upload_info['uploadUrl'],
                file_path="/path/to/local/data.csv"
            )
            
            if result['success']:
                print("CSV file uploaded successfully!")
                print(f"Status code: {result['status_code']}")
                print(f"Response headers: {result['headers']}")
            else:
                print(f"Upload failed with status code: {result['status_code']}")
                print(f"Response data: {result['response_data']}")
        """
        # Verify file exists
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")
        
        # Verify file is a CSV file
        if not file_path.lower().endswith('.csv'):
            raise ValueError(f"File must be a CSV file. Got: {file_path}")
        
        # Upload the CSV file with fixed content type
        with open(file_path, 'rb') as f:
            response = self.session.put(
                upload_url, 
                data=f, 
                headers={'Content-Type': 'text/csv'},
                timeout=300  # 5 minute timeout for file uploads
            )
        
        # Prepare response data
        response_data = {}
        try:
            # Try to parse JSON response if available
            if response.headers.get('content-type', '').startswith('application/json'):
                response_data = response.json()
            else:
                response_data = {'text': response.text}
        except (ValueError, json.JSONDecodeError):
            # If JSON parsing fails, use text content
            response_data = {'text': response.text}
        
        # Return comprehensive response information
        return {
            'status_code': response.status_code,
            'response_data': response_data,
            'success': 200 <= response.status_code < 300,
            'headers': dict(response.headers)
        }

    def invoke_cft_integration(self, integration_instance_id: str) -> Union[bool, str]:
        """
        Invoke a Custom File Transfer integration instance to process uploaded files.
        
        args:
            integration_instance_id (str): The ID of the integration instance to invoke
            
        Returns:
            Union[bool, str]: 
                - True: Integration was successfully invoked
                - False: Integration invocation failed
                - 'ALREADY_RUNNING': Integration is already executing
                
        Example:
            # Invoke the CFT integration to process uploaded files
            result = j1_client.invoke_cft_integration(
                integration_instance_id="123e4567-e89b-12d3-a456-426614174000"
            )
            
            if result == True:
                print("Integration invoked successfully!")
            elif result == 'ALREADY_RUNNING':
                print("Integration is already running")
            else:
                print("Integration invocation failed")
        """
        if not integration_instance_id:
            raise ValueError("integration_instance_id is required")
            
        variables = {"id": integration_instance_id}
        
        try:
            response = self._execute_query(INVOKE_INTEGRATION_INSTANCE, variables)
            
            if 'data' in response and response['data'] is not None:
                if 'invokeIntegrationInstance' in response['data']:
                    return response['data']['invokeIntegrationInstance']['success']
                else:
                    print(f"Unexpected response format: 'invokeIntegrationInstance' not found in data")
                    return False
            else:
                print(f"Unexpected response format: {response}")
                return False
                
        except JupiterOneApiError as e:
            # Check if it's an "already executing" error
            if hasattr(e, 'errors') and e.errors:
                for error in e.errors:
                    if error.get('extensions', {}).get('code') == 'ALREADY_EXECUTING_ERROR':
                        return 'ALREADY_RUNNING'
            
            # Re-raise the error if it's not an "already executing" error
            raise
