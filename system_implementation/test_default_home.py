"""The example home in home_defaults.py works with the planner and agents (scripted model, no LLM needed).

Run from system_implementation/:
    python -m unittest test_default_home
"""

import unittest
from copy import deepcopy
from unittest.mock import patch

import smart_home_langgraph as shl
from home_defaults import HOME_DEFAULTS


def run(request, task, actions):
    """Run a request on the default home: the planner returns this task, its agent these actions."""
    def scripted_model(instructions, **context):
        if context["role"] == "planner":
            return {"task_queue": [deepcopy(task)], "rejected_requests": [], "response": ""}
        return {"actions": deepcopy(actions)}

    with patch.object(shl, "_ask", scripted_model):
        return list(shl.run_request(request))[-1]["episode_result"]


class DefaultHomeTests(unittest.TestCase):

    def test_every_entity_has_a_type_and_a_room(self):
        # The agents read both when a task has a scope; home-wide services have the room None.
        for section in ("devices", "services"):
            for entity_id, entity in HOME_DEFAULTS[section].items():
                with self.subTest(entity_id):
                    self.assertIn("type", entity)
                    self.assertIn("room_id", entity)

    def test_device_request(self):
        turn_on = {"skill_id": "turn_on", "arguments": {"device_id": "light_lr_ceiling"}}
        result = run("Turn on the living room ceiling light.",
                     {"task_id": "t1", "agent_id": "lighting", "action": "Turn on the living room ceiling light",
                      "goal_kind": "write", "scope": ["light_lr_ceiling"], "requirements": [turn_on]}, [turn_on])
        self.assertIsNone(result["error"])
        self.assertEqual(result["tasks"]["t1"]["status"], "success")

    def test_service_request_scoped_by_room(self):
        timer = {"skill_id": "set_timer", "arguments": {"service_id": "clock_main", "duration_seconds": 300}}
        result = run("Set a five-minute timer in the living room.",
                     {"task_id": "t1", "agent_id": "clock", "action": "Set a timer for five minutes",
                      "goal_kind": "write", "scope": ["living_room"], "requirements": [timer]}, [timer])
        self.assertIsNone(result["error"])
        self.assertEqual(result["tasks"]["t1"]["status"], "success")


if __name__ == "__main__":
    unittest.main()
