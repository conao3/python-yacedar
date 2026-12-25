from __future__ import annotations

from typing import Any, ClassVar, final


@final
class EntityUid:
    def __new__(cls, type_name: str, name: str) -> EntityUid: ...
    def __eq__(self, other: object, /) -> bool: ...
    def __hash__(self) -> int: ...

@final
class Request:
    def __new__(
        cls,
        principal: str | EntityUid | None = None,
        action: str | EntityUid | None = None,
        resource: str | EntityUid | None = None,
        context: dict[str, Any] | None = None,
    ) -> Request: ...

@final
class PolicySet:
    def __new__(cls, policies_str: str) -> PolicySet: ...

@final
class Entities:
    def __new__(cls, value: list[dict[str, Any]]) -> Entities: ...

@final
class Authorizer:
    def __new__(cls) -> Authorizer: ...
    def is_authorized(
        self, request: Request, policy_set: PolicySet, entities: Entities | None = None
    ) -> Response: ...

@final
class Response:
    @property
    def decision(self) -> Decision: ...
    @property
    def is_allowed(self) -> bool: ...
    @property
    def reason(self) -> list[str]: ...
    @property
    def errors(self) -> list[str]: ...
    def diagnostics(self) -> str: ...

@final
class Decision:
    Allow: ClassVar[Decision]
    Deny: ClassVar[Decision]

    def __eq__(self, other: object, /) -> bool: ...
    def __hash__(self) -> int: ...
    def __int__(self) -> int: ...
