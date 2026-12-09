"""The stand-in in `tests/stand-in` must take what manifest.json gives the real program and answer
where manifest.json tells Arrumo to look. These tests build the command from the manifest, so a
change to the manifest fails here until the stand-in follows it."""
import json
import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLI = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))["agentProvider"]["cli"]
STAND_IN = ROOT / "tests" / "stand-in" / CLI["executable"]


def run(args, prompt="", answers="answers"):
    environment = {**os.environ, "ARRUMO_STAND_IN_ANSWERS": str(ROOT / "tests" / answers)}
    return subprocess.run([str(STAND_IN), *args], input=prompt, capture_output=True, text=True, env=environment, check=False)


def filled(args, values):
    """The manifest's arguments with their placeholders filled; unset ones are left out, as Arrumo does."""
    return [values.get(arg, arg) for arg in args if not (arg.startswith("{") and arg not in values)]


def at(value, pointer):
    """The part of a JSON value a pointer such as `/message/content/0` names."""
    for step in pointer.strip("/").split("/"):
        value = value[int(step)] if isinstance(value, list) else value[step]
    return value


class StandIn(unittest.TestCase):
    def question(self, **environment):
        structured = CLI["structuredRun"]
        values = {"{schema}": json.dumps({"title": "the script", "type": "object"}), "{ephemeral}": structured["ephemeralArgs"][0]}
        return structured, run(filled(structured["args"], values), "Write the script.", **environment)

    def test_it_reports_a_sign_in(self):
        self.assertEqual(run(CLI["authStatusArgs"]).returncode, 0)

    def test_a_question_is_answered_where_the_manifest_reads_the_answer(self):
        structured, done = self.question()
        self.assertEqual(done.returncode, 0, done.stderr)
        result = structured["result"]
        self.assertEqual(result["source"], "stdoutLastLine")
        lines = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual(at(lines[-1], result["pointer"]), {"asked": "the script", "prompt": "Write the script."})
        self.assertIs(at(lines[-1], result["errorPointer"]), False)
        session = structured["resume"]["session"]
        self.assertEqual(session["stream"], "stdout")
        self.assertTrue(at(lines[0], session["pointer"]))

    def test_a_failure_to_answer_is_reported_as_the_manifest_reads_errors(self):
        structured, done = self.question(answers="no-answer")
        result = structured["result"]
        last = json.loads(done.stdout.splitlines()[-1])
        self.assertIs(at(last, result["errorPointer"]), True)
        self.assertEqual(at(last, result["errorMessagePointer"]), "The scenario has no answer for this question")

    def test_what_it_was_not_made_for_is_refused(self):
        self.assertNotEqual(run(["--unknown"]).returncode, 0)


if __name__ == "__main__":
    unittest.main()
