import json
import os
import sys

import click

from schemas.generate import GenerateRequest


class WorkerProgress:
    def __init__(self, output):
        self.output = output

    def send(self, **event):
        self.output.write(json.dumps(event, ensure_ascii=False) + "\n")
        self.output.flush()

    def update_task(self, task_id, current, total, message):
        self.send(type="progress", current=current, total=total, message=message)

    def add_warning(self, task_id, warning):
        self.send(type="warning", warning=warning)

    def complete_task(self, task_id):
        self.send(type="complete")

    def fail_task(self, task_id, error):
        self.send(type="error", error=error)


def main():
    click.prompt = lambda *args, **kwargs: kwargs.get("default", "y")
    click.confirm = lambda *args, **kwargs: True

    from api.generate import run_generate_task

    with os.fdopen(int(sys.argv[1]), "w", encoding="utf-8") as output:
        req = GenerateRequest.model_validate_json(sys.stdin.buffer.read())
        run_generate_task("worker", req, WorkerProgress(output))


if __name__ == "__main__":
    main()
