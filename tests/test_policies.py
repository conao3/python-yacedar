"""Named policies, template linking and strict Cedar schema validation."""

import json
import unittest

from yacedar import Authorizer, EntityUid, PolicySet, Request, Schema

PERMIT = "permit(principal, action, resource);"
TEMPLATE = (
    'permit(principal == ?principal, action == Action::"read", resource == ?resource);'
)
ALICE = 'User::"alice"'
REPORT = EntityUid("Doc", "report")
SLOTS = {"?principal": ALICE, "?resource": REPORT}


def evaluate(policies, principal=ALICE, resource=REPORT):
    return Authorizer().is_authorized(
        Request(principal, 'Action::"read"', resource), policies
    )


class NamedPolicyTests(unittest.TestCase):
    def test_annotations_and_defaults(self):
        policies = PolicySet(
            '// @id("ignore")\n'
            + PERMIT
            + '@id("access") '
            + PERMIT
            + '@id("broken") permit(principal, action, resource) when {context.missing};'
        )
        result = evaluate(policies)
        self.assertEqual(result.determining_policies, ["access", "policy0"])
        self.assertEqual(result.reason, result.determining_policies)
        self.assertEqual(len(result.errors), 1)
        self.assertIn("broken", result.errors[0])

    def test_map_with_forbid_and_evaluation_error(self):
        result = evaluate(
            PolicySet(
                {
                    "ok": PERMIT,
                    "block": '@id("block") forbid(principal, action, resource);',
                    "bad": "permit(principal, action, resource) when {context.missing};",
                }
            )
        )
        self.assertFalse(result.is_allowed)
        self.assertEqual(result.determining_policies, ["block"])
        self.assertIn("bad", result.diagnostics())

    def test_invalid_ids_and_map_entries(self):
        for source in [
            '@id("x") ' + PERMIT + '@id("x") ' + TEMPLATE,
            '@id("policy1") ' + PERMIT + PERMIT,
            '@id("") ' + PERMIT,
            {" ": PERMIT},
            {"x": '@id("y") ' + PERMIT},
            {"x": ""},
            {"x": PERMIT + TEMPLATE},
        ]:
            with self.subTest(source=source), self.assertRaises(ValueError):
                PolicySet(source)

    def test_map_entry_nesting_limit(self):
        # The braces of the condition are the outermost of 257 balanced levels.
        nested = "(" * 256 + "true" + ")" * 256
        policy = f"permit(principal, action, resource) when {{{nested}}};"
        with self.assertRaisesRegex(ValueError, "brackets are nested"):
            PolicySet({"x": policy})

    def test_map_types(self):
        for source in [{1: PERMIT}, {"x": None}, [PERMIT]]:
            with self.subTest(source=source), self.assertRaises(TypeError):
                PolicySet(source)


class TemplateTests(unittest.TestCase):
    def test_multiple_links_are_independent(self):
        policies = PolicySet('@id("share") ' + TEMPLATE)
        self.assertFalse(evaluate(policies).is_allowed)
        policies.link("share", "alice-read", SLOTS)
        bob = EntityUid("User", 'bob"smith')
        policies.link("share", "bob-read", {**SLOTS, "?principal": bob})
        self.assertEqual(evaluate(policies).determining_policies, ["alice-read"])
        self.assertEqual(evaluate(policies, bob).reason, ["bob-read"])
        self.assertFalse(evaluate(policies, resource='Doc::"other"').is_allowed)

    def test_failed_link_does_not_change_set(self):
        policies = PolicySet({"share": TEMPLATE})
        for template, name, slots in [
            ("unknown", "new", SLOTS),
            ("share", "share", SLOTS),
            ("share", "", SLOTS),
            ("share", "new", {}),
            ("share", "new", {"?principal": ALICE}),
            ("share", "new", {**SLOTS, "?action": 'Action::"read"'}),
            ("share", "new", {**SLOTS, "?resource": "invalid"}),
        ]:
            with self.subTest(slots=slots, name=name), self.assertRaises(ValueError):
                policies.link(template, name, slots)
        self.assertFalse(evaluate(policies).is_allowed)
        policies.link("share", "new", SLOTS)
        with self.assertRaises(ValueError):
            policies.link("share", "new", {**SLOTS, "?principal": 'User::"bob"'})
        self.assertEqual(evaluate(policies).reason, ["new"])

    def test_single_slot_forbid(self):
        policies = PolicySet(
            {
                "allow": PERMIT,
                "block": "forbid(principal, action, resource == ?resource);",
            }
        )
        with self.assertRaises(ValueError):
            policies.link("block", "deny", SLOTS)
        with self.assertRaises(ValueError):
            policies.link("allow", "deny", {})
        with self.assertRaises(ValueError):
            policies.link("block", "allow", {"?resource": REPORT})
        policies.link("block", "deny", {"?resource": REPORT})
        self.assertEqual(evaluate(policies).reason, ["deny"])
        self.assertFalse(evaluate(policies).is_allowed)

    def test_linked_errors_use_instance_id(self):
        policies = PolicySet({"t": TEMPLATE[:-1] + " when {context.missing};"})
        policies.link("t", "instance", SLOTS)
        self.assertIn("instance", evaluate(policies).errors[0])

    def test_invalid_slot_position(self):
        with self.assertRaises(ValueError):
            PolicySet("permit(principal, action == ?principal, resource);")


class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.schema = Schema("""
            entity User { age: Long, name?: String };
            entity Doc { public: Bool };
            action read appliesTo {
                principal: User, resource: Doc, context: { trusted: Bool }
            };
        """)

    def test_valid_attributes_and_optional_guard(self):
        policies = PolicySet("""
            permit(principal, action == Action::"read", resource)
            when { principal.age >= 18 && resource.public && context.trusted &&
                   principal has name && principal.name == "Alice" };
        """)
        self.assertEqual(policies.validate(self.schema), [])

    def test_schema_violations_include_ids(self):
        policies = PolicySet(
            {
                "entity": 'permit(principal == Cat::"c", action, resource);',
                "action": 'permit(principal, action == Action::"write", resource);',
                "scope": 'permit(principal is Doc, action == Action::"read", resource);',
                "missing": "permit(principal, action, resource) when {resource.other};",
                "optional": 'permit(principal, action, resource) when {principal.name == "a"};',
                "type": "permit(principal, action, resource) when {principal.age};",
                "context": "permit(principal, action, resource) when {context.unknown};",
                "valid": PERMIT,
            }
        )
        errors = self.schema.validate(policies)
        self.assertEqual(errors, sorted(errors))
        self.assertTrue(
            any(e.startswith("warning:") and "`scope`" in e for e in errors)
        )
        for name in (
            "entity",
            "action",
            "scope",
            "missing",
            "optional",
            "type",
            "context",
        ):
            self.assertIn(f"`{name}`", "\n".join(errors))
        self.assertNotIn("`valid`", "\n".join(errors))

    def test_template_and_link_validation(self):
        policies = PolicySet({"share": TEMPLATE})
        self.assertEqual(policies.validate(self.schema), [])
        policies.link("share", "good", SLOTS)
        self.assertEqual(policies.validate(self.schema), [])
        policies.link("share", "bad", {**SLOTS, "?resource": 'Unknown::"x"'})
        self.assertIn("bad", policies.validate(self.schema)[0])
        invalid = PolicySet({"wrong": TEMPLATE.replace("read", "write")})
        self.assertIn("wrong", invalid.validate(self.schema)[0])

    def test_json_schema(self):
        data = {
            "": {
                "entityTypes": {"User": {}, "Doc": {}},
                "actions": {
                    "read": {
                        "appliesTo": {
                            "principalTypes": ["User"],
                            "resourceTypes": ["Doc"],
                        }
                    }
                },
            }
        }
        for value in (data, json.dumps(data)):
            schema = Schema(value)
            self.assertEqual(schema.validate(PolicySet(TEMPLATE)), [])
            self.assertTrue(
                schema.validate(PolicySet(TEMPLATE.replace("read", "write")))
            )

    def test_bad_schema(self):
        for value in ["entity ;", "{", {"": {"entityTypes": 42}}]:
            with (
                self.subTest(value=value),
                self.assertRaisesRegex(ValueError, "schema"),
            ):
                Schema(value)
        with self.assertRaises(TypeError):
            Schema([])
