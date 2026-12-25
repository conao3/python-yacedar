use cedar_policy as cedar;
use pyo3::{
    exceptions::PyValueError,
    prelude::*,
    types::{PyDict, PyList, PyString},
};
use std::sync::atomic::{AtomicU64, Ordering};

static UNSPECIFIED_COUNTER: AtomicU64 = AtomicU64::new(0);

fn unspecified_uid() -> cedar::EntityUid {
    let id = UNSPECIFIED_COUNTER.fetch_add(1, Ordering::Relaxed);
    cedar::EntityUid::from_type_name_and_id(
        "Unspecified".parse().expect("invalid type_name"),
        cedar::EntityId::new(format!("unspecified-{id}")),
    )
}

fn invalid_value(field: &str, error: impl std::fmt::Display) -> PyErr {
    PyValueError::new_err(format!("invalid {field}: {error}"))
}

#[derive(FromPyObject)]
enum RequestUid<'py> {
    #[pyo3(annotation = "str")]
    Text(String),
    #[pyo3(annotation = "EntityUid")]
    Entity(Bound<'py, EntityUid>),
}

fn parse_request_uid(value: Option<RequestUid<'_>>, field: &str) -> PyResult<cedar::EntityUid> {
    match value {
        Some(RequestUid::Text(uid)) => uid.parse().map_err(|error| invalid_value(field, error)),
        Some(RequestUid::Entity(uid)) => Ok(uid.get().0.clone()),
        None => Ok(unspecified_uid()),
    }
}

/// Deepest bracket nesting accepted in policy text.
///
/// Cedar parses nested expressions recursively without checking the stack, so
/// unbounded nesting would overflow it and kill the Python process.
const MAX_POLICY_NESTING: usize = 256;

/// Stack that parsing at `MAX_POLICY_NESTING` needs, including in debug builds.
const PARSE_STACK_RED_ZONE: usize = 12 * 1024 * 1024;
const PARSE_STACK_SIZE: usize = 16 * 1024 * 1024;

/// Maximum bracket nesting in Cedar policy text, ignoring strings and comments.
fn bracket_depth(policies: &str) -> usize {
    let mut depth = 0_usize;
    let mut deepest = 0;
    let mut bytes = policies.bytes().peekable();
    while let Some(byte) = bytes.next() {
        match byte {
            b'"' => {
                while let Some(byte) = bytes.next() {
                    match byte {
                        b'\\' => {
                            bytes.next();
                        }
                        b'"' => break,
                        _ => {}
                    }
                }
            }
            b'/' if bytes.peek() == Some(&b'/') => {
                bytes.by_ref().find(|byte| matches!(byte, b'\n' | b'\r'));
            }
            b'(' | b'[' | b'{' => {
                depth += 1;
                deepest = deepest.max(depth);
            }
            b')' | b']' | b'}' => depth = depth.saturating_sub(1),
            _ => {}
        }
    }
    deepest
}

fn to_json(value: &Bound<'_, PyAny>) -> PyResult<String> {
    value
        .py()
        .import("json")?
        .call_method1("dumps", (value,))?
        .extract()
}

#[pyclass(frozen, eq, hash, module = "yacedar")]
#[derive(PartialEq, Eq, Hash)]
struct EntityUid(cedar::EntityUid);

#[pymethods]
impl EntityUid {
    #[new]
    fn new(type_name: &str, name: &str) -> PyResult<Self> {
        let type_name = type_name
            .parse()
            .map_err(|error| invalid_value("type_name", error))?;
        Ok(Self(cedar::EntityUid::from_type_name_and_id(
            type_name,
            cedar::EntityId::new(name),
        )))
    }

    /// Cedar syntax for this entity, with the ID escaped.
    fn __str__(&self) -> String {
        self.0.to_string()
    }

    fn __repr__(&self, py: Python<'_>) -> PyResult<String> {
        let type_name = PyString::new(py, &self.0.type_name().to_string()).repr()?;
        let name = PyString::new(py, self.0.id().unescaped()).repr()?;
        Ok(format!("EntityUid({type_name}, {name})"))
    }
}

#[pyclass(frozen, module = "yacedar")]
struct Request(cedar::Request);

#[pymethods]
impl Request {
    #[new]
    #[pyo3(signature = (principal=None, action=None, resource=None, context=None))]
    fn new(
        principal: Option<RequestUid<'_>>,
        action: Option<RequestUid<'_>>,
        resource: Option<RequestUid<'_>>,
        context: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Self> {
        let context = match context {
            Some(value) => cedar::Context::from_json_str(&to_json(value.as_any())?, None)
                .map_err(|error| invalid_value("context", error))?,
            None => cedar::Context::empty(),
        };

        cedar::Request::new(
            parse_request_uid(principal, "principal")?,
            parse_request_uid(action, "action")?,
            parse_request_uid(resource, "resource")?,
            context,
            None,
        )
        .map(Self)
        .map_err(|error| invalid_value("request", error))
    }
}

#[pyclass(frozen, module = "yacedar")]
struct PolicySet(cedar::PolicySet);

#[pymethods]
impl PolicySet {
    #[new]
    fn new(policies_str: &str) -> PyResult<Self> {
        if bracket_depth(policies_str) > MAX_POLICY_NESTING {
            return Err(invalid_value(
                "policies",
                format!("brackets are nested more than {MAX_POLICY_NESTING} levels deep"),
            ));
        }
        stacker::maybe_grow(PARSE_STACK_RED_ZONE, PARSE_STACK_SIZE, || {
            policies_str
                .parse()
                .map(Self)
                .map_err(|error| invalid_value("policies", error))
        })
    }
}

#[pyclass(frozen, module = "yacedar")]
struct Entities(cedar::Entities);

#[pymethods]
impl Entities {
    #[new]
    fn new(value: &Bound<'_, PyList>) -> PyResult<Self> {
        cedar::Entities::from_json_str(&to_json(value.as_any())?, None)
            .map(Self)
            .map_err(|error| invalid_value("entities", error))
    }
}

#[pyclass(frozen, module = "yacedar")]
struct Authorizer(cedar::Authorizer);

#[pymethods]
impl Authorizer {
    #[new]
    fn new() -> Self {
        Self(cedar::Authorizer::new())
    }

    #[pyo3(signature = (request, policy_set, entities=None))]
    fn is_authorized(
        &self,
        py: Python<'_>,
        request: &Request,
        policy_set: &PolicySet,
        entities: Option<&Entities>,
    ) -> Response {
        // Evaluation touches no Python objects, so other threads can run.
        py.detach(|| {
            Response(match entities {
                Some(entities) => self.0.is_authorized(&request.0, &policy_set.0, &entities.0),
                None => self
                    .0
                    .is_authorized(&request.0, &policy_set.0, &cedar::Entities::empty()),
            })
        })
    }
}

#[pyclass(frozen, module = "yacedar")]
struct Response(cedar::Response);

#[pymethods]
impl Response {
    fn diagnostics(&self) -> String {
        self.errors().join("\n")
    }

    /// Policy IDs that contributed to this decision, in sorted order.
    #[getter]
    fn reason(&self) -> Vec<String> {
        let mut ids: Vec<_> = self
            .0
            .diagnostics()
            .reason()
            .map(ToString::to_string)
            .collect();
        ids.sort_unstable();
        ids
    }

    /// One string per policy evaluation error, in sorted order.
    #[getter]
    fn errors(&self) -> Vec<String> {
        let mut errors: Vec<_> = self
            .0
            .diagnostics()
            .errors()
            .map(ToString::to_string)
            .collect();
        errors.sort_unstable();
        errors
    }

    #[getter]
    fn decision(&self) -> Decision {
        match self.0.decision() {
            cedar::Decision::Allow => Decision::Allow,
            cedar::Decision::Deny => Decision::Deny,
        }
    }

    #[getter]
    fn is_allowed(&self) -> bool {
        self.0.decision() == cedar::Decision::Allow
    }
}

#[pyclass(frozen, eq, hash, module = "yacedar")]
#[derive(PartialEq, Hash)]
enum Decision {
    Allow,
    Deny,
}

/// Evaluate Cedar authorization policies.
#[pymodule]
fn yacedar(_py: Python<'_>, m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<EntityUid>()?;
    m.add_class::<Request>()?;
    m.add_class::<PolicySet>()?;
    m.add_class::<Entities>()?;
    m.add_class::<Authorizer>()?;
    m.add_class::<Response>()?;
    m.add_class::<Decision>()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_entity_uid() {
        let entity_uid = EntityUid::new("type", "name").unwrap();
        assert_eq!(entity_uid.0.type_name().to_string(), "type");
        assert_eq!(entity_uid.0.id().unescaped(), "name");
    }

    #[test]
    fn test_bracket_depth_skips_strings_and_comments() {
        assert_eq!(bracket_depth(""), 0);
        assert_eq!(bracket_depth("([{}]) ()"), 3);
        assert_eq!(bracket_depth(r#"("[[\"[[" // [[["#), 1);
        assert_eq!(bracket_depth("// (((\n(("), 2);
        assert_eq!(bracket_depth("))(("), 2);
    }
}
