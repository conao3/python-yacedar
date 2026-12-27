<p align="center"><img src="docs/assets/banner.png" alt="yacedar: Check Cedar authorization policies from Python, with the speed of Rust" width="880"></p>
<p align="center"><strong>Check Cedar authorization policies from Python, with the speed of Rust</strong></p>
<p align="center"><a href="https://github.com/conao3/python-yacedar/actions/workflows/CI.yml"><img src="https://github.com/conao3/python-yacedar/actions/workflows/CI.yml/badge.svg?branch=master" alt="CI"></a> <a href="https://github.com/conao3/python-yacedar/releases"><img src="https://github.com/conao3/python-yacedar/releases"><img src="https://img.shields.io/github/v/tag/conao3/python-yacedar" alt="Latest tag"></a> <a href="LICENSE"><img src="https://img.shields.io/github/license/conao3/python-yacedar" alt="License"></a> <a href="https://github.com/conao3/python-yacedar/stargazers"><img src="https://img.shields.io/github/stars/conao3/python-yacedar?style=flat" alt="GitHub stars"></a></p>
<p align="center"><a href="#installation">Installation</a> | <a href="#quick-start">Quick Start</a> | <a href="#api-reference">API Reference</a> | <a href="#license">License</a></p>

Evaluating fine-grained authorization rules in Python services often means choosing between slow pure-Python evaluators or external policy sidecars. `yacedar` provides native Python bindings to the Rust Cedar policy engine (`cedar-policy` 4.16.0) built with PyO3 and maturin, letting Python code parse, validate, and evaluate Cedar policies in-process.

## Installation

Install `yacedar` from PyPI:

```bash
pip install yacedar
```

## Quick Start

Define a Cedar policy, construct an authorization request, and evaluate it with `Authorizer`:

```python
from yacedar import Authorizer, Entities, EntityUid, PolicySet, Request

policies = PolicySet(
    """
    permit(
        principal == User::"alice",
        action == Action::"view",
        resource == Photo::"vacation.jpg"
    );
    """
)

request = Request(
    principal=EntityUid("User", "alice"),
    action=EntityUid("Action", "view"),
    resource=EntityUid("Photo", "vacation.jpg"),
)

response = Authorizer().is_authorized(request, policies, Entities([]))
print(response.decision)  # "Allow"
```

## API Reference

Core types exposed by `yacedar`:

- `EntityUid`: typed entity identifier (`User::"alice"`).
- `Request`: principal, action, resource, and optional context tuple.
- `PolicySet`: parses Cedar policies, supports policy templates, and binds slots with `link`.
- `Schema`: parses Cedar schemas and validates a `PolicySet` via `validate`.
- `Entities`: entity store passed to authorization checks.
- `Authorizer`: evaluates requests via `is_authorized(request, policies, entities)`.

See [docs/api.md](docs/api.md) for the complete class, method, and exception reference.

## License

Licensed under the Apache License 2.0. See [LICENSE](LICENSE) for details.
