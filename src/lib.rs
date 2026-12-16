use cedar_policy as cedar;
use pyo3::{
    exceptions::PyValueError,
    prelude::*,
    types::{PyDict, PyList},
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
        Some(RequestUid::Entity(uid)) => Ok(uid.borrow().0.clone()),
        None => Ok(unspecified_uid()),
    }
}

fn to_json(value: &Bound<'_, PyAny>) -> PyResult<String> {
    value
        .py()
        .import("json")?
        .call_method1("dumps", (value,))?
        .extract()
}

#[pyclass]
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
}

#[pyclass]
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

#[pyclass]
struct PolicySet(cedar::PolicySet);

#[pymethods]
impl PolicySet {
    #[new]
    fn new(policies_str: &str) -> PyResult<Self> {
        policies_str
            .parse()
            .map(Self)
            .map_err(|error| invalid_value("policies", error))
    }
}

#[pyclass]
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

#[pyclass]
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
        request: &Request,
        policy_set: &PolicySet,
        entities: Option<&Entities>,
    ) -> Response {
        let response = match entities {
            Some(entities) => self.0.is_authorized(&request.0, &policy_set.0, &entities.0),
            None => self
                .0
                .is_authorized(&request.0, &policy_set.0, &cedar::Entities::empty()),
        };
        Response(response)
    }
}

#[pyclass]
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

#[pyclass(frozen, eq, hash)]
#[derive(PartialEq, Hash)]
enum Decision {
    Allow,
    Deny,
}

/// A Python module implemented in Rust.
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
}
