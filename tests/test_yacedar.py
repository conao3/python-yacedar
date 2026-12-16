"""Exercise the authorization API through the built Python extension."""

import unittest

import yacedar


class AuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.authorizer = yacedar.Authorizer()

    def test_request_accepts_entity_ids_and_existing_strings(self):
        # Typed IDs take an unescaped ID, even when its text needs Cedar escaping.
        user = yacedar.EntityUid("Example::User", 'a"lice')
        request = yacedar.Request(
            principal=user,
            action='Action::"view"',
            resource=yacedar.EntityUid("Document", "report.pdf"),
            context={"enabled": True},
        )
        policies = yacedar.PolicySet(
            r'''
            permit(
                principal == Example::User::"a\"lice",
                action == Action::"view",
                resource == Document::"report.pdf"
            ) when { context.enabled };
            '''
        )
        response = self.authorizer.is_authorized(request, policies)
        self.assertTrue(response.is_allowed)
        self.assertEqual(response.decision, yacedar.Decision.Allow)
        self.assertEqual({response.decision}, {yacedar.Decision.Allow})
        self.assertEqual(response.reason, ["policy0"])
        self.assertEqual(response.errors, [])
        self.assertEqual(response.diagnostics(), "")

    def test_typed_action_and_entity_hierarchy(self):
        entities = yacedar.Entities(
            value=[
                {
                    "uid": {"type": "User", "id": "alice"},
                    "attrs": {},
                    "parents": [{"type": "Group", "id": "readers"}],
                }
            ],
        )
        request = yacedar.Request(
            'User::"alice"', yacedar.EntityUid("Action", "view"), 'Document::"report.pdf"'
        )
        policies = yacedar.PolicySet(
            'permit(principal in Group::"readers", action == Action::"view", resource);'
        )
        self.assertFalse(self.authorizer.is_authorized(request, policies).is_allowed)
        self.assertTrue(
            self.authorizer.is_authorized(request, policies, entities=entities).is_allowed
        )

    def test_allow_reasons_are_sorted(self):
        permit = "permit(principal, action, resource);"
        response = self.authorizer.is_authorized(
            yacedar.Request(), yacedar.PolicySet(permit + permit)
        )
        self.assertEqual(response.reason, ["policy0", "policy1"])

    def test_forbid_reason_excludes_permit(self):
        response = self.authorizer.is_authorized(
            yacedar.Request(),
            yacedar.PolicySet(
                "permit(principal, action, resource); forbid(principal, action, resource);"
            ),
        )
        self.assertFalse(response.is_allowed)
        self.assertEqual(response.decision, yacedar.Decision.Deny)
        self.assertNotEqual(response.decision, yacedar.Decision.Allow)
        self.assertEqual(response.reason, ["policy1"])

    def test_empty_policy_set_has_no_reasons_or_errors(self):
        response = self.authorizer.is_authorized(yacedar.Request(), yacedar.PolicySet(""))
        self.assertEqual(response.decision, yacedar.Decision.Deny)
        self.assertEqual(response.reason, [])
        self.assertEqual(response.errors, [])
        self.assertEqual(response.diagnostics(), "")

    def test_policy_evaluation_errors_are_separate_and_sorted(self):
        response = self.authorizer.is_authorized(
            yacedar.Request(),
            yacedar.PolicySet(
                """
                permit(principal, action, resource) when { context.first };
                permit(principal, action, resource) when { context.second };
                """
            ),
        )
        self.assertFalse(response.is_allowed)
        self.assertEqual(response.reason, [])
        self.assertEqual(len(response.errors), 2)
        self.assertTrue(any("policy0" in error for error in response.errors))
        self.assertTrue(any("policy1" in error for error in response.errors))
        self.assertEqual(response.errors, sorted(response.errors))
        self.assertEqual(response.diagnostics(), "\n".join(response.errors))


class InputErrorTests(unittest.TestCase):
    def test_invalid_uid_reports_which_argument_failed(self):
        for field in ("principal", "action", "resource"):
            with self.subTest(field=field), self.assertRaisesRegex(
                ValueError, f"invalid {field}:"
            ):
                yacedar.Request(**{field: "not-a-cedar-uid"})

    def test_malformed_inputs_raise_value_errors(self):
        for field, factory, args in [
            ("type_name", yacedar.EntityUid, ("invalid type name", "id")),
            ("policies", yacedar.PolicySet, ("permit(",)),
            ("entities", yacedar.Entities, ([{}],)),
        ]:
            with self.subTest(field=field), self.assertRaisesRegex(
                ValueError, f"invalid {field}:"
            ):
                factory(*args)
        with self.assertRaisesRegex(ValueError, "invalid context:"):
            yacedar.Request(context={"value": None})

    def test_wrong_types_raise_type_errors(self):
        with self.assertRaises(TypeError):
            yacedar.Request(action=123)
        with self.assertRaises(TypeError):
            yacedar.Request(context={"value": object()})
        with self.assertRaises(TypeError):
            yacedar.Entities([{"value": object()}])
