<p align="center"><img src="https://raw.githubusercontent.com/conao3/python-yacedar/master/docs/assets/banner.png" alt="yacedar: Check Cedar authorization policies from Python, with the speed of Rust" width="880"></p>
<p align="center"><strong>Check Cedar authorization policies from Python, with the speed of Rust</strong></p>
<p align="center"><a href="https://github.com/conao3/python-yacedar/actions/workflows/CI.yml"><img src="https://github.com/conao3/python-yacedar/actions/workflows/CI.yml/badge.svg?branch=master" alt="CI"></a> <a href="https://github.com/conao3/python-yacedar/releases"><img src="https://img.shields.io/github/v/tag/conao3/python-yacedar" alt="Latest tag"></a> <a href="https://github.com/conao3/python-yacedar/blob/master/LICENSE"><img src="https://img.shields.io/github/license/conao3/python-yacedar" alt="License"></a> <a href="https://github.com/conao3/python-yacedar/stargazers"><img src="https://img.shields.io/github/stars/conao3/python-yacedar?style=flat" alt="GitHub stars"></a></p>
<p align="center"><a href="#installation">Installation</a> | <a href="#quick-start">Quick Start</a> | <a href="#api-reference">API Reference</a> | <a href="#license">License</a></p>
<h1>yacedar</h1>

Python bindings for the [Cedar](https://www.cedarpolicy.com/) policy language, built with Rust for performance and reliability.

Cedar is an open-source policy language created by AWS for defining and enforcing authorization policies. This library provides a straightforward way to use Cedar policies in your Python applications.

## Installation

```bash
pip install yacedar
```

## Quick Start

```python
import yacedar

# Define your authorization policies
policy_set = yacedar.PolicySet('''
permit(
  principal == User::"alice",
  action    == Action::"update",
  resource  == Photo::"VacationPhoto94.jpg"
);
''')

# Create an authorization request
request = yacedar.Request(
    principal='User::"alice"',
    action='Action::"update"',
    resource='Photo::"VacationPhoto94.jpg"',
)

# Evaluate the request against the policies
authorizer = yacedar.Authorizer()
response = authorizer.is_authorized(request, policy_set)

print(response.is_allowed)  # True
```

## Features

- **Permit and Forbid Policies**: Define fine-grained access control rules
- **Entity-based Authorization**: Work with principals, actions, and resources
- **Set Operations**: Use collections in policy conditions
- **Decision Diagnostics**: Inspect the policy IDs behind a decision and any evaluation errors

## API Reference

### PolicySet

Create a policy set from Cedar policy syntax:

```python
policy_set = yacedar.PolicySet('''
permit(
  principal == User::"alice",
  action in [Action::"view", Action::"edit"],
  resource == Document::"report.pdf"
);

forbid(
  principal == User::"bob",
  action == Action::"delete",
  resource
);
''')
```

Policy text with brackets nested more than 256 levels deep raises `ValueError`.
Very long operator or `if` chains can still exhaust the stack, so limit the size
of policy text that comes from an untrusted source.

### Policy IDs and templates

Use `@id("read-report")` before a statement or pass a dictionary mapping
IDs to single Cedar statements, such as
`yacedar.PolicySet({"allow": "permit(principal, action, resource);"})`.
An annotation and dictionary key on the same statement must agree.
Unnamed statements in a string receive positional IDs (`policy0`, `policy1`,
and so on). IDs must be nonempty and unique across policies, templates and links.

A statement with a `?principal` or `?resource` slot is a template. Only its
linked instances participate in authorization.

```python
import yacedar

policies = yacedar.PolicySet("""
    @id("read-doc")
    permit(principal == ?principal, action == Action::"read", resource == ?resource)
    when { resource.public };
""")
policies.link("read-doc", "alice-report", {
    "?principal": 'User::"alice"',
    "?resource": yacedar.EntityUid("Doc", "report"),
})
```

`link(template_id, policy_id, slots)` adds a policy in place and returns
`None`. Each value is a Cedar UID string or an `EntityUid`. Missing or extra
slots, invalid UIDs, unknown templates and duplicate IDs raise `ValueError`.
You can link a template multiple times with distinct policy IDs.

### Schema validation

Pass Cedar schema text, a Cedar JSON schema string or a Python dictionary
in Cedar JSON schema format to `Schema`. Malformed schemas raise `ValueError`.

```python
schema = yacedar.Schema("""
    entity User;
    entity Doc { public: Bool };
    action read appliesTo { principal: User, resource: Doc };
""")
assert schema.validate(policies) == []
```

`schema.validate(policies)` and `policies.validate(schema)` run Cedar's
strict static validator on policies, templates and links. Both return a
sorted list of diagnostic strings with policy IDs. An empty list means
there are no errors or warnings. Warnings start with `warning:` and include
action scopes that cannot match the declared principal or resource types.
Validation is explicit and does not evaluate requests or check entity data.

### Entities

Pass entities in the [Cedar JSON format](https://docs.cedarpolicy.com/auth/entities-syntax.html)
to resolve hierarchies and attributes:

```python
entities = yacedar.Entities([
    {
        "uid": {"type": "User", "id": "alice"},
        "attrs": {"department": "engineering"},
        "parents": [{"type": "Group", "id": "readers"}],
    },
])
response = yacedar.Authorizer().is_authorized(request, policy_set, entities)
```

### Request

Create an authorization request:

```python
request = yacedar.Request(
    principal='User::"alice"',
    action='Action::"view"',
    resource='Document::"report.pdf"',
)
```

You can also pass an `EntityUid` as the principal, action, or resource. This is
useful when the entity type and unescaped ID come from separate fields:

```python
request = yacedar.Request(
    principal=yacedar.EntityUid("User", "alice"),
    action='Action::"view"',
    resource=yacedar.EntityUid("Document", "report.pdf"),
)
```

`EntityUid` values are hashable and compare by type and ID. `str(uid)` returns
the Cedar syntax with the ID escaped.

`context` accepts JSON-compatible values that Cedar can represent. Floating-point
numbers and `None` are not valid Cedar values and raise `ValueError`.

An omitted principal, action, or resource is evaluated as a placeholder entity of
type `Unspecified`. Do not use that type name for your own entities.

Malformed Cedar syntax or values raise `ValueError`. Python type errors, such as
passing a non-JSON-serializable object in the context, raise `TypeError`.

### Authorizer

Evaluate requests against policies:

```python
authorizer = yacedar.Authorizer()
response = authorizer.is_authorized(request, policy_set)

if response.is_allowed:
    print("Access granted")
else:
    print("Access denied")
```

`response.decision` can be compared with `yacedar.Decision.Allow` or
`yacedar.Decision.Deny`. Use `response.determining_policies` (also available as
`response.reason`) for the sorted policy IDs that
contributed to the decision (no IDs for a default deny). Use `response.errors`
for sorted evaluation errors with policy IDs. Linked policies use the instance
ID in both properties.
`response.diagnostics()` returns those messages joined by newlines, or an empty
string if there were none.

## Examples

More examples are available in the `sample/` directory, covering:

- Basic policy structure
- Forbid policies
- Set operations
- Entity hierarchies
- Conditional policies

## Requirements

- Python 3.11 or later

## Development

With [Maturin](https://www.maturin.rs/) installed and a virtual environment active:

```bash
cargo fmt --check
cargo clippy --locked --all-targets -- -D warnings
cargo test --locked
python -m pip install pyyaml
maturin develop --locked
python -m unittest discover -s tests -v
```

PyYAML is needed only by the `sample/tinytodo` tests, which are skipped without it.
The tests use local fixtures and do not make network calls.

## Release

Run the Release workflow from `master`:

```bash
gh workflow run release.yml --ref master -f version_bump=patch
```

The run bumps the version in `Cargo.toml` and `Cargo.lock`, pushes the version commit to `master` together with the annotated tag `v<version>`, builds the wheels and the sdist from that tag, publishes them to PyPI through Trusted Publishing from the `publish` job in the `pypi` environment, and creates the GitHub Release. The PyPI project `yacedar` trusts the workflow `release.yml` of `conao3/python-yacedar` with the environment `pypi`, which deploys only from `master`.

## Links

- [Cedar Policy Language](https://www.cedarpolicy.com/)
- [Cedar Documentation](https://docs.cedarpolicy.com/)
- [Cedar GitHub Repository](https://github.com/cedar-policy/cedar)

## License

Apache License 2.0
