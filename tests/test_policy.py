"""Unit tests: Evacuation Policy DSL (lexer, parser, validation, runtime)."""
import unittest

from aeolian_shield.errors import ValidationError
from aeolian_shield.policy import (
    DEMO_POLICY_SOURCE, GRAMMAR_EBNF, And, Comparison, Not, Or,
    PolicyAction, PolicyDocument, PolicyError, PolicyFiring, PolicyRuntime,
    parse_policy, validate_policy)
from aeolian_shield.seed import build_synthetic_island


def parse(body, name="test_policy"):
    return parse_policy(f"POLICY {name}\n{body}\n")


def fires(body, contexts):
    runtime = PolicyRuntime(parse(body))
    return [runtime.evaluate(ctx) for ctx in contexts]


class TestDemoPolicy(unittest.TestCase):
    def test_demo_parses(self):
        doc = parse_policy(DEMO_POLICY_SOURCE)
        self.assertEqual(doc.name, "ash_response")
        self.assertEqual(doc.rule_count, 5)
        self.assertEqual(doc.source, DEMO_POLICY_SOURCE)

    def test_demo_directives(self):
        doc = parse_policy(DEMO_POLICY_SOURCE)
        self.assertEqual(doc.routing, "safest")
        self.assertEqual(doc.allocation, "capacity_balanced")
        self.assertEqual(doc.hazard_weight, 2.0)
        self.assertEqual(doc.congestion_weight, 0.5)
        self.assertTrue(doc.prioritise_vulnerable)
        self.assertTrue(doc.accessible_only)

    def test_demo_validates_clean_against_seed_island(self):
        doc = parse_policy(DEMO_POLICY_SOURCE)
        self.assertEqual(validate_policy(doc, build_synthetic_island()), [])
        self.assertEqual(validate_policy(doc), [])

    def test_demo_actions(self):
        doc = parse_policy(DEMO_POLICY_SOURCE)
        kinds = [a.kind for rule in doc.rules for a in rule.actions]
        self.assertEqual(kinds, ["close_route", "open_shelter", "alert",
                                 "add_ferry", "alert"])
        self.assertEqual(doc.rules[0].actions[0].target, "r-south-port")
        self.assertEqual(doc.rules[1].actions[0].target, "west-hall")
        self.assertEqual(doc.rules[2].actions[0].value, "warning")
        self.assertEqual(doc.rules[2].actions[0].message, "many unassigned")
        self.assertEqual(doc.rules[3].actions[0].value, 100)

    def test_grammar_constant(self):
        for fragment in ("POLICY", "WHEN", "condition", "comparison_op",
                         "hazard.", "congestion.", "shelter_load.",
                         "ALLOCATE", "ROUTE", "PRIORITISE"):
            self.assertIn(fragment, GRAMMAR_EBNF)


class TestParsingStatements(unittest.TestCase):
    def test_all_action_kinds(self):
        doc = parse(
            "WHEN tick >= 1 THEN CLOSE route r-south-port\n"
            "WHEN tick >= 2 THEN OPEN route r-south-port\n"
            "WHEN tick >= 3 THEN OPEN shelter west-hall\n"
            "WHEN tick >= 4 THEN CLOSE shelter hill-shelter\n"
            "WHEN tick >= 5 THEN ADD FERRY 250\n"
            "WHEN tick >= 6 THEN ALERT emergency \"evacuate now\"\n"
            "WHEN tick >= 7 THEN ALERT info")
        kinds = [r.actions[0].kind for r in doc.rules]
        self.assertEqual(kinds, ["close_route", "open_route", "open_shelter",
                                 "close_shelter", "add_ferry", "alert",
                                 "alert"])
        self.assertEqual(doc.rules[4].actions[0].value, 250)
        self.assertEqual(doc.rules[5].actions[0].value, "emergency")
        self.assertEqual(doc.rules[6].actions[0].message, "")
        self.assertEqual(validate_policy(doc, build_synthetic_island()), [])

    def test_add_ferry_capacity_keyword(self):
        doc = parse("WHEN waiting > 10 THEN ADD FERRY CAPACITY 80")
        self.assertEqual(doc.rules[0].actions[0].value, 80)

    def test_multiple_actions_one_rule(self):
        doc = parse('WHEN tick >= 2 THEN CLOSE route r-south-port, '
                    'ALERT warning "closed" AND ADD FERRY 50')
        self.assertEqual([a.kind for a in doc.rules[0].actions],
                         ["close_route", "alert", "add_ferry"])
        firing = PolicyRuntime(doc).evaluate({"tick": 2})[0]
        self.assertEqual(len(firing.actions), 3)
        self.assertTrue(all(a.rule_index == 0 and a.tick == 2
                            for a in firing.actions))

    def test_all_operands(self):
        doc = parse(
            "WHEN tick >= 1 THEN ALERT info\n"
            "WHEN hazard.intensity >= 0.5 THEN ALERT info\n"
            "WHEN hazard.lava_flow >= 0.5 THEN ALERT info\n"
            "WHEN hazard.gas_plume >= 0.5 THEN ALERT info\n"
            "WHEN hazard.tsunami >= 0.5 THEN ALERT info\n"
            "WHEN hazard.tsunami_alert >= 0.5 THEN ALERT info\n"
            "WHEN unassigned > 1 THEN ALERT info\n"
            "WHEN waiting > 1 THEN ALERT info\n"
            "WHEN evacuated > 1 THEN ALERT info\n"
            "WHEN sheltered > 1 THEN ALERT info\n"
            "WHEN ferried > 1 THEN ALERT info\n"
            "WHEN vulnerable_coverage < 0.9 THEN ALERT info\n"
            "WHEN congestion.r-central-hill > 0.8 THEN ALERT info\n"
            "WHEN shelter_load.east-school > 100 THEN ALERT info")
        self.assertEqual(doc.rule_count, 14)
        self.assertEqual(validate_policy(doc, build_synthetic_island()), [])

    def test_all_comparison_operators(self):
        for op, ctx, expected in [
                (">=", {"tick": 3}, True), (">=", {"tick": 2}, False),
                ("<=", {"tick": 3}, True), ("<=", {"tick": 4}, False),
                (">", {"tick": 4}, True), (">", {"tick": 3}, False),
                ("<", {"tick": 2}, True), ("<", {"tick": 3}, False),
                ("=", {"tick": 3}, True), ("=", {"tick": 4}, False),
                ("!=", {"tick": 4}, True), ("!=", {"tick": 3}, False)]:
            with self.subTest(op=op, ctx=ctx):
                result = fires(f"WHEN tick {op} 3 THEN ALERT info", [ctx])
                self.assertEqual(bool(result[0]), expected)

    def test_number_on_left_and_metric_vs_metric(self):
        result = fires("WHEN 500 < unassigned THEN ALERT info",
                       [{"unassigned": 501}, {"unassigned": 10}])
        self.assertTrue(result[0])
        result = fires("WHEN evacuated > waiting THEN ALERT info",
                       [{"evacuated": 10, "waiting": 5}])
        self.assertTrue(result[0])

    def test_directives_variants(self):
        doc = parse("ROUTE BY fastest\nALLOCATE BY nearest")
        self.assertEqual((doc.routing, doc.allocation),
                         ("fastest", "nearest"))
        self.assertIsNone(doc.hazard_weight)
        self.assertFalse(doc.accessible_only)
        self.assertFalse(doc.prioritise_vulnerable)

        doc = parse("ROUTE BY balanced WITH congestion_weight=1.5")
        self.assertEqual(doc.congestion_weight, 1.5)
        self.assertIsNone(doc.hazard_weight)

        doc = parse("ROUTE BY safest WITH congestion_weight 0.5 "
                    "AND hazard_weight 2")
        self.assertEqual((doc.hazard_weight, doc.congestion_weight),
                         (2.0, 0.5))

        doc = parse("ALLOCATE BY vulnerable_first WHERE accessible = false")
        self.assertFalse(doc.accessible_only)

        doc = parse("PRIORITIZE vulnerable FIRST")   # US spelling alias
        self.assertTrue(doc.prioritise_vulnerable)

    def test_comments_blank_lines_and_trailing_semicolon(self):
        doc = parse_policy(
            "# leading comment\n"
            "\n"
            "POLICY p   # header comment\n"
            "   \n"
            "WHEN tick >= 1 THEN ALERT info \"hi\";  # trailing\n"
            "# full-line comment\n"
            "ROUTE BY safest;\n")
        self.assertEqual(doc.rule_count, 1)
        self.assertEqual(doc.routing, "safest")

    def test_case_insensitive_keywords(self):
        doc = parse_policy(
            "policy MixedCase\n"
            "when TICK >= 3 and Hazard.Ash_Fall >= 0.5 "
            "then close ROUTE r-south-port\n"
            "prioritise Vulnerable first\n"
            "allocate by Capacity_Balanced where Accessible = TRUE\n"
            "route by SAFEST with Hazard_Weight 2.0")
        self.assertEqual(doc.name, "MixedCase")
        self.assertEqual(doc.rules[0].actions[0].kind, "close_route")
        self.assertEqual(doc.rules[0].actions[0].target, "r-south-port")
        self.assertTrue(doc.prioritise_vulnerable)
        self.assertEqual(doc.allocation, "capacity_balanced")
        self.assertTrue(doc.accessible_only)
        self.assertEqual(doc.routing, "safest")
        self.assertEqual(doc.hazard_weight, 2.0)
        self.assertEqual(validate_policy(doc, build_synthetic_island()), [])

    def test_string_escapes_and_hash_inside_string(self):
        doc = parse(r'WHEN tick >= 1 THEN ALERT warning "say \"go\" # now"')
        self.assertEqual(doc.rules[0].actions[0].message, 'say "go" # now')

    def test_condition_text_preserved(self):
        doc = parse("WHEN hazard.ash_fall >= 0.70 THEN CLOSE route r-x")
        self.assertEqual(doc.rules[0].condition_text,
                         "hazard.ash_fall >= 0.70")
        self.assertIsInstance(doc.rules[0].condition, Comparison)

    def test_policy_with_only_directives(self):
        doc = parse("ROUTE BY safest\nALLOCATE BY nearest")
        self.assertEqual(doc.rules, [])
        self.assertEqual(PolicyRuntime(doc).evaluate({"tick": 9}), [])


class TestConditionPrecedence(unittest.TestCase):
    def test_and_binds_tighter_than_or(self):
        # tick=1 OR (tick=2 AND unassigned>5): true for tick=1 alone.
        body = ("WHEN tick = 1 OR tick = 2 AND unassigned > 5 "
                "THEN ALERT info")
        doc = parse(body)
        self.assertIsInstance(doc.rules[0].condition, Or)
        self.assertIsInstance(doc.rules[0].condition.right, And)
        results = fires(body, [{"tick": 1, "unassigned": 0},
                               {"tick": 2, "unassigned": 0},
                               {"tick": 2, "unassigned": 9}])
        self.assertEqual([bool(r) for r in results], [True, False, True])

    def test_parentheses_override_precedence(self):
        body = ("WHEN (tick = 1 OR tick = 2) AND unassigned > 5 "
                "THEN ALERT info")
        doc = parse(body)
        self.assertIsInstance(doc.rules[0].condition, And)
        results = fires(body, [{"tick": 1, "unassigned": 0},
                               {"tick": 1, "unassigned": 9}])
        self.assertEqual([bool(r) for r in results], [False, True])

    def test_not_binds_tightest(self):
        body = "WHEN NOT tick = 1 AND unassigned > 5 THEN ALERT info"
        doc = parse(body)
        self.assertIsInstance(doc.rules[0].condition, And)
        self.assertIsInstance(doc.rules[0].condition.left, Not)
        results = fires(body, [{"tick": 1, "unassigned": 9},
                               {"tick": 2, "unassigned": 9},
                               {"tick": 2, "unassigned": 0}])
        self.assertEqual([bool(r) for r in results], [False, True, False])

    def test_double_not_and_nested_parens(self):
        body = "WHEN NOT NOT ((tick >= 3)) THEN ALERT info"
        results = fires(body, [{"tick": 2}, {"tick": 3}])
        self.assertEqual([bool(r) for r in results], [False, True])


class TestSyntaxErrors(unittest.TestCase):
    def assert_policy_error(self, text, line=None, column=None,
                            fragment=None):
        with self.assertRaises(PolicyError) as caught:
            parse_policy(text)
        err = caught.exception
        self.assertIsInstance(err, ValidationError)
        if line is not None:
            self.assertEqual(err.line, line)
        if column is not None:
            self.assertEqual(err.column, column)
        if fragment is not None:
            self.assertIn(fragment, err.message)
        self.assertIn(f"line {err.line}", str(err))
        self.assertIn(f"column {err.column}", str(err))
        return err

    def test_missing_policy_header(self):
        self.assert_policy_error("WHEN tick >= 1 THEN ALERT info",
                                 line=1, column=1, fragment="POLICY")

    def test_empty_policy(self):
        self.assert_policy_error("", line=1, column=1, fragment="POLICY")
        self.assert_policy_error("# only a comment\n\n", fragment="POLICY")

    def test_duplicate_policy_header(self):
        self.assert_policy_error("POLICY one\nPOLICY two\n",
                                 line=2, column=1, fragment="duplicate")

    def test_policy_without_name(self):
        self.assert_policy_error("POLICY\n", line=1, fragment="policy name")

    def test_unknown_keyword(self):
        self.assert_policy_error("POLICY p\nFROBNICATE the island\n",
                                 line=2, column=1,
                                 fragment="unknown keyword")

    def test_missing_then(self):
        # "WHEN tick >= 3 CLOSE ..." -- CLOSE starts at column 16.
        self.assert_policy_error(
            "POLICY p\nWHEN tick >= 3 CLOSE route r-south-port\n",
            line=2, column=16, fragment="THEN")

    def test_missing_then_at_end_of_line(self):
        self.assert_policy_error("POLICY p\nWHEN tick >= 3\n",
                                 line=2, fragment="THEN")

    def test_bad_operator_double_equals(self):
        self.assert_policy_error(
            "POLICY p\nWHEN tick == 3 THEN ALERT info\n",
            line=2, column=11, fragment="invalid operator")

    def test_bad_operator_bang_alone(self):
        self.assert_policy_error(
            "POLICY p\nWHEN tick ! 3 THEN ALERT info\n",
            line=2, fragment="invalid operator")

    def test_missing_comparison_operator(self):
        self.assert_policy_error(
            "POLICY p\nWHEN tick THEN ALERT info\n",
            line=2, fragment="comparison operator")

    def test_unterminated_string(self):
        self.assert_policy_error(
            'POLICY p\nWHEN tick >= 1 THEN ALERT warning "oops\n',
            line=2, column=35, fragment="unterminated string")

    def test_bad_number(self):
        self.assert_policy_error(
            "POLICY p\nWHEN hazard.ash_fall >= 0.7.0 THEN ALERT info\n",
            line=2, fragment="bad number")
        self.assert_policy_error(
            "POLICY p\nWHEN tick >= 12abc THEN ALERT info\n",
            line=2, fragment="bad number")

    def test_unknown_operand(self):
        self.assert_policy_error(
            "POLICY p\nWHEN banana > 3 THEN ALERT info\n",
            line=2, column=6, fragment="unknown operand")

    def test_metric_missing_qualifier(self):
        self.assert_policy_error(
            "POLICY p\nWHEN congestion > 0.5 THEN ALERT info\n",
            line=2, fragment="congestion.<route-id>")
        self.assert_policy_error(
            "POLICY p\nWHEN hazard > 0.5 THEN ALERT info\n",
            line=2, fragment="hazard.intensity")

    def test_unclosed_parenthesis(self):
        self.assert_policy_error(
            "POLICY p\nWHEN (tick >= 3 THEN ALERT info\n",
            line=2, fragment="')'")

    def test_unknown_action(self):
        self.assert_policy_error(
            "POLICY p\nWHEN tick >= 1 THEN EXPLODE route r-x\n",
            line=2, fragment="expected an action")

    def test_open_unknown_target_type(self):
        self.assert_policy_error(
            "POLICY p\nWHEN tick >= 1 THEN OPEN bridge r-x\n",
            line=2, fragment="'route' or 'shelter'")

    def test_add_ferry_non_integer(self):
        self.assert_policy_error(
            "POLICY p\nWHEN tick >= 1 THEN ADD FERRY 10.5\n",
            line=2, fragment="integer")

    def test_alert_unquoted_message(self):
        self.assert_policy_error(
            "POLICY p\nWHEN tick >= 1 THEN ALERT warning evacuate\n",
            line=2, fragment="quoted string")

    def test_two_statements_one_line(self):
        self.assert_policy_error(
            "POLICY p\nWHEN tick >= 1 THEN ALERT info ROUTE BY safest\n",
            line=2, fragment="one statement per line")

    def test_duplicate_directives(self):
        self.assert_policy_error(
            "POLICY p\nROUTE BY safest\nROUTE BY fastest\n",
            line=3, fragment="duplicate ROUTE")
        self.assert_policy_error(
            "POLICY p\nALLOCATE BY nearest\nALLOCATE BY nearest\n",
            line=3, fragment="duplicate ALLOCATE")
        self.assert_policy_error(
            "POLICY p\nPRIORITISE vulnerable FIRST\n"
            "PRIORITISE vulnerable FIRST\n",
            line=3, fragment="duplicate PRIORITISE")

    def test_unknown_routing_weight(self):
        self.assert_policy_error(
            "POLICY p\nROUTE BY safest WITH speed_weight 2.0\n",
            line=2, fragment="unknown routing weight")

    def test_unexpected_character(self):
        self.assert_policy_error(
            "POLICY p\nWHEN tick >= 1 THEN ALERT info @home\n",
            line=2, fragment="unexpected character")

    def test_non_text_source(self):
        with self.assertRaises(PolicyError):
            parse_policy(None)


class TestSemanticValidation(unittest.TestCase):
    def setUp(self):
        self.island = build_synthetic_island()

    def problems(self, body, island="seed"):
        doc = parse(body)
        return validate_policy(
            doc, self.island if island == "seed" else island)

    def test_unknown_route_and_shelter_ids(self):
        problems = self.problems(
            "WHEN tick >= 1 THEN CLOSE route r-nowhere\n"
            "WHEN tick >= 2 THEN OPEN shelter nowhere-hall")
        self.assertEqual(len(problems), 2)
        self.assertIn("unknown route id 'r-nowhere'", problems[0])
        self.assertIn("unknown shelter id 'nowhere-hall'", problems[1])
        self.assertIn("line 2", problems[0])

    def test_ids_not_checked_without_island(self):
        self.assertEqual(self.problems(
            "WHEN tick >= 1 THEN CLOSE route r-nowhere", island=None), [])

    def test_unknown_congestion_and_shelter_load_ids(self):
        problems = self.problems(
            "WHEN congestion.r-nope > 0.5 THEN ALERT info\n"
            "WHEN shelter_load.nope > 5 THEN ALERT info")
        self.assertEqual(len(problems), 2)
        self.assertIn("congestion", problems[0])
        self.assertIn("shelter_load", problems[1])

    def test_unknown_hazard_kind(self):
        problems = self.problems(
            "WHEN hazard.meteor >= 0.5 THEN ALERT info", island=None)
        self.assertEqual(len(problems), 1)
        self.assertIn("unknown hazard kind 'meteor'", problems[0])

    def test_unknown_strategies(self):
        problems = self.problems("ROUTE BY teleport\nALLOCATE BY lottery",
                                 island=None)
        self.assertEqual(len(problems), 2)
        self.assertIn("unknown routing strategy 'teleport'", problems[0])
        self.assertIn("unknown allocation strategy 'lottery'", problems[1])

    def test_unknown_alert_level(self):
        problems = self.problems(
            "WHEN tick >= 1 THEN ALERT panic \"run\"", island=None)
        self.assertEqual(len(problems), 1)
        self.assertIn("unknown alert level 'panic'", problems[0])

    def test_weight_ranges(self):
        self.assertEqual(self.problems(
            "ROUTE BY safest WITH hazard_weight 0 congestion_weight 10",
            island=None), [])
        problems = self.problems(
            "ROUTE BY safest WITH hazard_weight 10.5 "
            "congestion_weight -1", island=None)
        self.assertEqual(len(problems), 2)
        self.assertIn("hazard_weight", problems[0])
        self.assertIn("congestion_weight", problems[1])

    def test_ferry_amount_ranges(self):
        for amount, valid in [("1", True), ("10000", True),
                              ("0", False), ("-5", False),
                              ("10001", False), ("999999", False)]:
            with self.subTest(amount=amount):
                problems = self.problems(
                    f"WHEN tick >= 1 THEN ADD FERRY {amount}",
                    island=None)
                self.assertEqual(problems == [], valid)

    def test_ratio_threshold_ranges(self):
        self.assertEqual(self.problems(
            "WHEN hazard.ash_fall >= 1 THEN ALERT info\n"
            "WHEN vulnerable_coverage <= 0 THEN ALERT info",
            island=None), [])
        problems = self.problems(
            "WHEN hazard.ash_fall >= 1.5 THEN ALERT info\n"
            "WHEN hazard.intensity < -0.1 THEN ALERT info\n"
            "WHEN vulnerable_coverage > 2 THEN ALERT info",
            island=None)
        self.assertEqual(len(problems), 3)
        for problem in problems:
            self.assertIn("out of range", problem)

    def test_count_thresholds_not_range_limited(self):
        self.assertEqual(self.problems(
            "WHEN unassigned > 5000 THEN ALERT info\n"
            "WHEN congestion.r-central-hill > 1.5 THEN ALERT info\n"
            "WHEN shelter_load.hill-shelter > 9999 THEN ALERT info"), [])

    def test_validate_accepts_island_dict_form(self):
        doc = parse("WHEN tick >= 1 THEN CLOSE route r-south-port")
        self.assertEqual(validate_policy(doc, self.island.to_dict()), [])


class TestRuntimeEdgeTriggering(unittest.TestCase):
    def test_fires_once_while_condition_stays_true(self):
        results = fires("WHEN tick >= 3 THEN OPEN shelter west-hall",
                        [{"tick": t} for t in range(7)])
        self.assertEqual([bool(r) for r in results],
                         [False, False, False, True, False, False, False])
        firing = results[3][0]
        self.assertEqual(firing.tick, 3)
        self.assertEqual(firing.rule_index, 0)
        self.assertEqual(firing.condition_text, "tick >= 3")
        action = firing.actions[0]
        self.assertEqual((action.kind, action.target, action.tick),
                         ("open_shelter", "west-hall", 3))

    def test_fires_at_first_evaluation_if_already_true(self):
        results = fires("WHEN unassigned > 500 THEN ALERT warning \"many\"",
                        [{"tick": 0, "unassigned": 900},
                         {"tick": 1, "unassigned": 950}])
        self.assertEqual([bool(r) for r in results], [True, False])

    def test_refires_after_becoming_false(self):
        contexts = [{"tick": t, "unassigned": u}
                    for t, u in enumerate([0, 600, 700, 100, 800, 900])]
        results = fires(
            "WHEN unassigned > 500 THEN ALERT warning \"many\"", contexts)
        self.assertEqual([bool(r) for r in results],
                         [False, True, False, False, True, False])

    def test_rules_tracked_independently(self):
        doc = parse("WHEN tick >= 2 THEN ALERT info \"a\"\n"
                    "WHEN tick >= 4 THEN ALERT info \"b\"")
        runtime = PolicyRuntime(doc)
        seen = []
        for tick in range(6):
            seen.append([f.rule_index
                         for f in runtime.evaluate({"tick": tick})])
        self.assertEqual(seen, [[], [], [0], [], [1], []])

    def test_reset_rearms_rules(self):
        runtime = PolicyRuntime(parse("WHEN tick >= 1 THEN ALERT info"))
        self.assertTrue(runtime.evaluate({"tick": 1}))
        self.assertFalse(runtime.evaluate({"tick": 2}))
        runtime.reset()
        self.assertTrue(runtime.evaluate({"tick": 3}))

    def test_action_contents(self):
        doc = parse('WHEN hazard.ash_fall >= 0.7 THEN '
                    'CLOSE route r-south-port, ADD FERRY 100, '
                    'ALERT emergency "ash"')
        firing = PolicyRuntime(doc).evaluate(
            {"tick": 5, "hazard_kind": "ash_fall",
             "hazard_intensity": 0.8})[0]
        self.assertIsInstance(firing, PolicyFiring)
        close, ferry, alert = firing.actions
        self.assertIsInstance(close, PolicyAction)
        self.assertEqual((close.kind, close.target, close.value,
                          close.message),
                         ("close_route", "r-south-port", None, ""))
        self.assertEqual((ferry.kind, ferry.target, ferry.value),
                         ("add_ferry", None, 100))
        self.assertEqual((alert.kind, alert.target, alert.value,
                          alert.message),
                         ("alert", None, "emergency", "ash"))


class TestRuntimeContext(unittest.TestCase):
    def test_hazard_kind_and_intensity(self):
        body = "WHEN hazard.ash_fall >= 0.7 THEN ALERT info"
        self.assertTrue(fires(body, [{"hazard_kind": "ash_fall",
                                      "hazard_intensity": 0.8}])[0])
        self.assertFalse(fires(body, [{"hazard_kind": "lava_flow",
                                       "hazard_intensity": 0.8}])[0])

    def test_hazard_dict_and_alias(self):
        body = "WHEN hazard.tsunami >= 0.5 THEN ALERT info"
        self.assertTrue(fires(body, [{"hazard": {"tsunami_alert": 0.9}}])[0])
        body = "WHEN hazard.tsunami_alert >= 0.5 THEN ALERT info"
        self.assertTrue(fires(body, [{"hazard_kind": "tsunami",
                                      "hazard_intensity": 0.9}])[0])

    def test_hazard_intensity_from_dict(self):
        body = "WHEN hazard.intensity >= 0.5 THEN ALERT info"
        self.assertTrue(fires(body, [{"hazard_kind": "gas_plume",
                                      "hazard": {"gas_plume": 0.6}}])[0])
        self.assertTrue(fires(body, [{"hazard": {"ash_fall": 0.2,
                                                 "lava_flow": 0.9}}])[0])
        self.assertFalse(fires(body, [{}])[0])

    def test_congestion_and_shelter_loads(self):
        body = ("WHEN congestion.r-central-hill >= 0.9 THEN ALERT info\n"
                "WHEN shelter_load.hill-shelter >= 1600 THEN ALERT info")
        runtime = PolicyRuntime(parse(body))
        firings = runtime.evaluate(
            {"tick": 1, "congestion": {"r-central-hill": 0.95},
             "shelter_loads": {"hill-shelter": 1700}})
        self.assertEqual([f.rule_index for f in firings], [0, 1])
        # Missing ids default to 0 and do not refire.
        self.assertEqual(runtime.evaluate({"tick": 2}), [])

    def test_count_metrics_and_defaults(self):
        body = ("WHEN waiting > 10 AND sheltered >= 100 "
                "AND ferried >= 50 AND evacuated >= 200 "
                "AND vulnerable_coverage >= 0.8 THEN ALERT info")
        self.assertTrue(fires(body, [{"waiting": 11, "sheltered": 100,
                                      "ferried": 50, "evacuated": 200,
                                      "vulnerable_coverage": 0.8}])[0])
        self.assertFalse(fires(body, [{}])[0])
        self.assertFalse(fires(body, [None])[0])

    def test_demo_policy_end_to_end(self):
        runtime = PolicyRuntime(parse_policy(DEMO_POLICY_SOURCE))
        firings = []
        for tick in range(6):
            firings += runtime.evaluate({
                "tick": tick, "hazard_kind": "ash_fall",
                "hazard_intensity": 0.2 * tick, "unassigned": 600,
                "congestion": {"r-central-hill": 0.95},
                "shelter_loads": {"hill-shelter": 100}})
        fired = [(f.tick, f.actions[0].kind) for f in firings]
        self.assertEqual(fired, [(0, "alert"),          # unassigned > 500
                                 (0, "add_ferry"),      # congestion
                                 (3, "open_shelter"),   # tick >= 3
                                 (4, "close_route")])   # ash >= 0.70


class TestSerialisation(unittest.TestCase):
    def test_document_to_dict_shape(self):
        doc = parse_policy(DEMO_POLICY_SOURCE)
        data = doc.to_dict()
        self.assertEqual(data["name"], "ash_response")
        self.assertEqual(data["source"], DEMO_POLICY_SOURCE)
        self.assertEqual(data["rule_count"], 5)
        self.assertEqual(len(data["rules"]), 5)
        self.assertEqual(data["directives"]["routing"], "safest")
        self.assertEqual(data["directives"]["allocation"],
                         "capacity_balanced")
        self.assertEqual(data["routing"], "safest")
        self.assertTrue(data["prioritise_vulnerable"])
        self.assertTrue(data["accessible_only"])
        rule = data["rules"][0]
        self.assertEqual(rule["index"], 0)
        self.assertEqual(rule["condition"], "hazard.ash_fall >= 0.70")
        self.assertEqual(rule["actions"][0],
                         {"kind": "close_route", "target": "r-south-port",
                          "value": None, "message": ""})

    def test_document_summary(self):
        summary = parse_policy(DEMO_POLICY_SOURCE).summary()
        self.assertEqual(summary["name"], "ash_response")
        self.assertEqual(summary["rule_count"], 5)
        self.assertEqual(summary["hazard_weight"], 2.0)
        self.assertNotIn("source", summary)

    def test_firing_and_action_to_dict(self):
        doc = parse('WHEN tick >= 1 THEN ALERT warning "many"')
        firing = PolicyRuntime(doc).evaluate({"tick": 1})[0]
        self.assertEqual(firing.to_dict(), {
            "tick": 1, "rule_index": 0, "condition_text": "tick >= 1",
            "actions": [{"kind": "alert", "target": None,
                         "value": "warning", "message": "many",
                         "rule_index": 0, "tick": 1}]})

    def test_manually_built_document(self):
        doc = PolicyDocument(name="empty")
        self.assertEqual(doc.rule_count, 0)
        self.assertEqual(validate_policy(doc), [])
        self.assertEqual(doc.to_dict()["directives"]["routing"], None)


if __name__ == "__main__":
    unittest.main()
