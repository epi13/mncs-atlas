"""GitHub REST client for family-repository evidence.

All issue/PR/commit text is untrusted evidence. The client never executes
content found in those records and never derives shell commands from them.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable
from urllib.parse import quote

from .http import HttpError, encode_query, request_json
from .models import isoformat_utc
from .sanitize import scrub_text

JsonObject = dict[str, Any]
Fetcher = Callable[..., Any]


class GitHubClient:
    CHECK_RUNS_MAX_PAGES = 20
    STATUS_MAX_PAGES = 20

    def __init__(
        self,
        token: str | None,
        *,
        api: str = "https://api.github.com",
        user_agent: str = "mncs-atlas-journal-maintainer/0.1",
        fetcher: Fetcher | None = None,
    ) -> None:
        self.token = token
        self.api = api.rstrip("/")
        self.user_agent = user_agent
        self.fetcher = fetcher or request_json

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": self.user_agent,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def get(self, path: str, params: dict[str, str] | None = None) -> Any:
        url = encode_query(f"{self.api}{path}", params or {})
        return self.fetcher(url, method="GET", headers=self._headers())

    def _paged(self, path: str, params: dict[str, str], *, max_pages: int = 5) -> list[JsonObject]:
        records: list[JsonObject] = []
        for page in range(1, max_pages + 1):
            page_params = dict(params)
            page_params["page"] = str(page)
            data = self.get(path, page_params)
            if not isinstance(data, list):
                raise HttpError("INVALID_RESPONSE", f"expected a paged list from {path}")
            if any(not isinstance(item, dict) for item in data):
                raise HttpError("INVALID_RESPONSE", f"paged response from {path} contains a non-object record")
            batch = data
            records.extend(batch)
            if len(batch) < int(params.get("per_page", "50")):
                break
            if page == max_pages:
                raise HttpError(
                    "PAGINATION_LIMIT",
                    f"{path} returned a full page at the configured {max_pages}-page limit; completeness is unknown",
                )
        return records

    def post(self, path: str, payload: dict[str, Any]) -> Any:
        return self.fetcher(f"{self.api}{path}", method="POST", headers=self._headers(), payload=payload)

    def graphql(self, query: str, variables: dict[str, Any] | None = None) -> Any:
        return self.fetcher(
            f"{self.api}/graphql",
            method="POST",
            headers=self._headers(),
            payload={"query": query, "variables": variables or {}},
        )

    def search_issues(self, query: str, *, per_page: int = 50) -> list[JsonObject]:
        data = self.get("/search/issues", {"q": query, "per_page": str(per_page), "sort": "updated"})
        if not isinstance(data, dict):
            return []
        items = data.get("items") or []
        return [item for item in items if isinstance(item, dict)]

    def list_commits(
        self, owner: str, repo: str, *, since: datetime, until: datetime, per_page: int = 40
    ) -> list[JsonObject]:
        return self._paged(
            f"/repos/{quote(owner)}/{quote(repo)}/commits",
            {"since": isoformat_utc(since) or "", "until": isoformat_utc(until) or "", "per_page": str(per_page)},
            max_pages=8,
        )

    def list_pulls(
        self, owner: str, repo: str, *, state: str = "all", per_page: int = 50
    ) -> list[JsonObject]:
        return self._paged(
            f"/repos/{quote(owner)}/{quote(repo)}/pulls",
            {"state": state, "sort": "updated", "direction": "desc", "per_page": str(per_page)},
            max_pages=5,
        )

    def list_issues(
        self, owner: str, repo: str, *, state: str = "all", per_page: int = 30
    ) -> list[JsonObject]:
        return [item for item in self._paged(
            f"/repos/{quote(owner)}/{quote(repo)}/issues",
            {"state": state, "sort": "updated", "direction": "desc", "per_page": str(per_page)},
            max_pages=5,
        ) if not item.get("pull_request")]

    def list_issue_activity(
        self,
        owner: str,
        repo: str,
        *,
        since: datetime,
        per_page: int = 100,
        max_pages: int = 50,
    ) -> list[JsonObject]:
        """Read issues and pull requests touched since an interval boundary.

        The unfiltered issue endpoint makes a small fixed page cap depend on a
        repository's entire history. A weekly journal run instead needs items
        touched since the start of its interval; the interval filter remains in
        the evidence adapter, after retrieval. The page ceiling is explicit and
        exhaustion raises ``PAGINATION_LIMIT`` so completeness stays UNKNOWN.
        """

        return self._paged(
            f"/repos/{quote(owner)}/{quote(repo)}/issues",
            {
                "state": "all",
                "sort": "updated",
                "direction": "asc",
                "since": isoformat_utc(since) or "",
                "per_page": str(per_page),
            },
            max_pages=max_pages,
        )

    def list_releases(self, owner: str, repo: str, per_page: int = 100) -> list[JsonObject]:
        return self._paged(
            f"/repos/{quote(owner)}/{quote(repo)}/releases", {"per_page": str(per_page)}, max_pages=5
        )

    def pull_files(self, owner: str, repo: str, number: int) -> list[str]:
        return [str(item.get("filename")) for item in self.pull_file_details(owner, repo, number) if item.get("filename")]

    def pull_file_details(self, owner: str, repo: str, number: int) -> list[JsonObject]:
        return self._paged(
            f"/repos/{quote(owner)}/{quote(repo)}/pulls/{number}/files", {"per_page": "100"}, max_pages=3
        )

    def pull_reviews(self, owner: str, repo: str, number: int) -> list[JsonObject]:
        return self._paged(
            f"/repos/{quote(owner)}/{quote(repo)}/pulls/{number}/reviews", {"per_page": "100"}, max_pages=3
        )

    def _paged_envelope(
        self,
        path: str,
        collection: str,
        *,
        max_pages: int,
    ) -> tuple[JsonObject, list[JsonObject]]:
        """Read a bounded GitHub list envelope without accepting truncation."""
        per_page = 100
        records: list[JsonObject] = []
        expected_total: int | None = None
        final_response: JsonObject | None = None
        for page in range(1, max_pages + 1):
            data = self.get(path, {"per_page": str(per_page), "page": str(page)})
            if not isinstance(data, dict):
                raise HttpError("INVALID_RESPONSE", f"expected a paged object from {path}")
            total = data.get("total_count")
            batch = data.get(collection)
            if type(total) is not int or total < 0:
                raise HttpError("INVALID_RESPONSE", f"{path} has no valid total_count")
            if not isinstance(batch, list) or any(not isinstance(item, dict) for item in batch):
                raise HttpError("INVALID_RESPONSE", f"{path} has an invalid {collection} list")
            if expected_total is None:
                expected_total = total
            elif total != expected_total:
                raise HttpError(
                    "PAGINATION_CHANGED",
                    f"{path} changed while its {collection} pages were being read",
                )
            records.extend(batch)
            final_response = data
            if len(records) == expected_total:
                break
            if len(records) > expected_total or len(batch) < per_page:
                raise HttpError(
                    "PAGINATION_INCOMPLETE",
                    f"{path} returned {len(records)} of {expected_total} {collection}",
                )
            if page == max_pages:
                raise HttpError(
                    "PAGINATION_LIMIT",
                    f"{path} exceeded the configured {max_pages}-page {collection} limit",
                )
        if final_response is None or len(records) != expected_total:
            raise HttpError("PAGINATION_INCOMPLETE", f"{path} returned an incomplete {collection} list")
        return final_response, records

    def check_runs(self, owner: str, repo: str, ref: str) -> list[JsonObject]:
        _, records = self._paged_envelope(
            f"/repos/{quote(owner)}/{quote(repo)}/commits/{quote(ref)}/check-runs",
            "check_runs",
            max_pages=self.CHECK_RUNS_MAX_PAGES,
        )
        return records

    def combined_status(self, owner: str, repo: str, ref: str) -> JsonObject:
        response, records = self._paged_envelope(
            f"/repos/{quote(owner)}/{quote(repo)}/commits/{quote(ref)}/status",
            "statuses",
            max_pages=self.STATUS_MAX_PAGES,
        )
        return {**response, "statuses": records}

    def branch_protection(self, owner: str, repo: str, branch: str) -> JsonObject:
        data = self.get(f"/repos/{quote(owner)}/{quote(repo)}/branches/{quote(branch)}/protection")
        return data if isinstance(data, dict) else {}

    def repo_settings(self, owner: str, repo: str) -> JsonObject:
        data = self.get(f"/repos/{quote(owner)}/{quote(repo)}")
        return data if isinstance(data, dict) else {}

    def create_pull_request(
        self, owner: str, repo: str, *, title: str, body: str, head: str, base: str
    ) -> JsonObject:
        data = self.post(
            f"/repos/{quote(owner)}/{quote(repo)}/pulls",
            {"title": title, "body": body, "head": head, "base": base},
        )
        if not isinstance(data, dict):
            raise HttpError("INVALID_JSON", "create pull request returned a non-object")
        return data

    def find_pull_request(self, owner: str, repo: str, head: str, base: str) -> JsonObject | None:
        data = self.get(
            f"/repos/{quote(owner)}/{quote(repo)}/pulls",
            {"head": f"{owner}:{head}", "base": base, "state": "open"},
        )
        if isinstance(data, list) and data and isinstance(data[0], dict):
            return data[0]
        return None

    def update_pull_request(self, owner: str, repo: str, number: int, *, title: str, body: str) -> JsonObject:
        data = self.fetcher(
            f"{self.api}/repos/{quote(owner)}/{quote(repo)}/pulls/{number}",
            method="PATCH",
            headers=self._headers(),
            payload={"title": title, "body": body},
        )
        return data if isinstance(data, dict) else {}

    def add_labels(self, owner: str, repo: str, number: int, labels: list[str]) -> None:
        try:
            self.post(
                f"/repos/{quote(owner)}/{quote(repo)}/issues/{number}/labels",
                {"labels": labels},
            )
        except HttpError:
            # Label creation is best-effort; eligibility still depends on path/CI gates.
            return

    def enable_auto_merge(self, node_id: str, *, merge_method: str = "SQUASH") -> tuple[bool, str]:
        query = """
        mutation($id: ID!, $method: PullRequestMergeMethod!) {
          enablePullRequestAutoMerge(input: {pullRequestId: $id, mergeMethod: $method}) {
            pullRequest { number autoMergeRequest { enabledAt } }
          }
        }
        """
        try:
            data = self.graphql(query, {"id": node_id, "method": merge_method})
        except HttpError as error:
            return False, f"auto-merge mutation failed: {error}"
        if isinstance(data, dict) and data.get("errors"):
            messages = "; ".join(
                str(item.get("message") or item) for item in data["errors"] if isinstance(item, dict)
            )
            return False, messages or "auto-merge GraphQL errors"
        payload = data.get("data") if isinstance(data, dict) else None
        mutation = payload.get("enablePullRequestAutoMerge") if isinstance(payload, dict) else None
        pull = mutation.get("pullRequest") if isinstance(mutation, dict) else None
        request = pull.get("autoMergeRequest") if isinstance(pull, dict) else None
        enabled_at = request.get("enabledAt") if isinstance(request, dict) else None
        if not isinstance(enabled_at, str) or not enabled_at:
            return False, "GitHub did not confirm that auto-merge was enabled"
        return True, "auto-merge enabled"

    def disable_auto_merge(self, node_id: str) -> tuple[bool, str]:
        query = """
        mutation($id: ID!) {
          disablePullRequestAutoMerge(input: {pullRequestId: $id}) {
            pullRequest { number autoMergeRequest { enabledAt } }
          }
        }
        """
        try:
            data = self.graphql(query, {"id": node_id})
        except HttpError as error:
            return False, f"auto-merge disable mutation failed: {error}"
        if isinstance(data, dict) and data.get("errors"):
            messages = "; ".join(
                str(item.get("message") or item)
                for item in data["errors"] if isinstance(item, dict)
            )
            return False, messages or "auto-merge disable GraphQL errors"
        payload = data.get("data") if isinstance(data, dict) else None
        mutation = payload.get("disablePullRequestAutoMerge") if isinstance(payload, dict) else None
        pull = mutation.get("pullRequest") if isinstance(mutation, dict) else None
        if not isinstance(pull, dict) or not isinstance(pull.get("number"), int):
            return False, "GitHub did not confirm that auto-merge was disabled"
        request = pull.get("autoMergeRequest")
        if isinstance(request, dict) and request.get("enabledAt"):
            return False, "GitHub still reports an active auto-merge request"
        return True, "auto-merge disabled"

    def pull_status(self, owner: str, repo: str, number: int) -> JsonObject:
        data = self.get(f"/repos/{quote(owner)}/{quote(repo)}/pulls/{number}")
        return data if isinstance(data, dict) else {}

    def get_pull(self, owner: str, repo: str, number: int) -> JsonObject:
        return self.pull_status(owner, repo, number)
