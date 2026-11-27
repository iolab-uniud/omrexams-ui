import json
import os
import sys

from omrexams.correct import Correct


def main():
    with os.fdopen(int(sys.argv[1]), "w", encoding="utf-8", buffering=1) as events:
        def send(**event):
            print(json.dumps(event), file=events)

        staging, sorted_dir, data_filename, produce_pdf = json.load(sys.stdin)
        os.chdir(staging)
        corrector = Correct(
            sorted=sorted_dir,
            corrected="correction.pdf" if produce_pdf else os.devnull,
            data_filename=data_filename,
            resolution=300,
            compression=50,
            progress_callback=lambda current, total, message: send(
                current=current, total=total, message=message
            ),
        )
        try:
            corrector.correct()
        except Exception as exc:
            send(error=str(exc))
            raise
        send(result={"manual_checks_needed": len({page for page, _ in corrector.watch_results})})


if __name__ == "__main__":
    main()
