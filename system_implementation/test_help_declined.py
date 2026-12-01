"""A task whose help request fails continues with its own goal (scripted model, no LLM needed).

Run from system_implementation/:
    python -m unittest test_help_declined
"""

import unittest
from copy import deepcopy
from unittest.mock import patch

import smart_home_langgraph as shl
from home_defaults import HOME_DEFAULTS

REQUEST = "Turn on the living room ceiling light and the TV."
TASKS = [
    {"task_id": "t1", "agent_id": "lighting", "action": "Turn on the living room ceiling light",
     "goal_kind": "write", "depends_on": [], "scope": ["light_lr_ceiling"],
     "requirements": [{"skill_id": "turn_on", "arguments": {"device_id": "light_lr_ceiling"}}]},
    {"task_id": "t2", "agent_id": "tv_display", "action": "Turn on the living room TV",
     "goal_kind": "write", "depends_on": [], "scope": ["tv_lr"],
     "requirements": [{"skill_id": "turn_on", "arguments": {"device_id": "tv_lr"}}]},
]
OWN = {"lighting": "light_lr_ceiling", "tv_display": "tv_lr"}
OTHER = {"lighting": "tv_display", "tv_display": "lighting"}


class HelpDeclinedTests(unittest.TestCase):
    """Each agent asks the other one to switch its device whenever collaboration is allowed.
    A helper may only read, so both help requests fail for good."""

    def run_request(self):
        calls = []

        def scripted_model(instructions, **context):
            if context["role"] == "planner":
                return {"task_queue": deepcopy(TASKS), "rejected_requests": [], "response": ""}
            agent, task = context["role"], context["task"]
            calls.append({"agent": agent, "collaboration_allowed": context["collaboration_allowed"], **deepcopy(task)})
            own = {"actions": [{"skill_id": "turn_on", "arguments": {"device_id": OWN[agent]}}]}
            if task.get("parent") or not context["collaboration_allowed"]:
                return own  # a helper switches its own device, which helpers may not do
            return {"actions": [], "collaboration_request": {"target": OTHER[agent],
                                                             "request": f"Turn on {OWN[OTHER[agent]]}."}}

        home = deepcopy(HOME_DEFAULTS)
        for device in home["devices"].values():
            device.setdefault("type", device["agent_id"])  # as in the benchmark homes
        with patch.object(shl, "_ask", scripted_model):
            events = list(shl.run_request(REQUEST, home_config=home))
        return events[-1]["episode_result"], calls

    def test_both_tasks_complete_after_their_help_requests_fail(self):
        result, _ = self.run_request()
        status = {task_id: task["status"] for task_id, task in result["tasks"].items()}
        self.assertEqual(status, {"t1": "success", "t2": "success", "t1:help": "failed", "t2:help": "failed"})
        switched_on = {r["output"]["device_id"] for r in result["task_results"]
                       if r["skill_id"] == "turn_on" and r["status"] == "success"}
        self.assertEqual(switched_on, {"light_lr_ceiling", "tv_lr"})

    def test_requester_learns_why_and_cannot_ask_again(self):
        _, calls = self.run_request()
        planned = [c for c in calls if c["agent"] == "lighting" and c["task_id"] == "t1"]
        self.assertEqual(len(planned), 2)  # asks for help, then is planned again without it
        retry = planned[1]
        self.assertTrue(retry["help_done"])
        self.assertFalse(retry["collaboration_allowed"])
        self.assertIn("tv_display did not help", retry["help_declined"])
        self.assertIn("t2: Turn on the living room TV", retry["help_declined"])


if __name__ == "__main__":
    unittest.main()
